"""Local Video Game Rewards engine (Fists of Doom + Windows / Chromebook / Mac Minecraft).

Active IF AND ONLY IF at least one supported game is installed locally on this computer:
  1. Fists of Doom: Toronto (`$HOME/FistsOfDoom` or `$FOD_DIR` — Windows PC, Mac, Chromebook)
  2. Minecraft:
     - Windows 11/10: Native Prism Launcher (`prismlauncher.exe`), Official Mojang/Xbox Launcher, or Minecraft Bedrock (`Minecraft.Windows.exe`)
     - Chromebook/Linux: Prism Launcher (`org.prismlauncher.PrismLauncher` `--user` Flatpak)
     - macOS: `/Applications/Prism Launcher.app`

How Writing Quality & Points Work
---------------------------------
* Never counts idle open-app time, fragments, gibberish, or avoidance:
  - Each writing turn's active window is bounded (`<= 75s`) so walking away earns `0s`.
  - Time spent drafting, revising grammar/verb endings, or sounding out spelling words buffers temporarily
    and ONLY commits to persistent credit when a verified Homework-Standard complete sentence (starting capital,
    end mark, complete clause, clean spelling/grammar) or Cover-Copy-Compare word retrieval succeeds.
* Progress persists across sessions in `learner.json` (`rec["arcade"]`):
  - Every `minutes_per_point` (default 15 min) of active solid writing earns **+1 Point** (so a 15-min session
    earns 1 Point and zero minutes are ever lost between sessions).
  - Reaching `points_to_unlock` points (default 2 Points = 30 min of solid writing) automatically converts into
    `reward_game_minutes` (default 15 min) of banked Video Game Time, configurable by parents on `/parent`.

How Game Time Enforcement Works
-------------------------------
* Fists of Doom: Runs embedded inside Gemini Tutor (`http://localhost:8788/?embedded=tutor`) with 5s heartbeats
  and auto-closes when banked time hits `0:00` (plus optional standalone app lock).
* Minecraft (Windows Native & Chromebook Crostini):
  - Windows: Monitored every 3s via windowless `tasklist` + verified `Win32_Process` Java `CommandLine` filtering
    (`javaw.exe`/`java.exe` + `Minecraft.Windows.exe`), fires native Windows 11 WinRT Toast notifications + chime
    with 1 minute remaining, gracefully closes & terminates Minecraft at `0:00`, and syncs a silent Windows
    `Startup` watchdog + gated Desktop shortcut (`bin/minecraft-gated-launch.py`).
  - Chromebook: Launched with `QT_QPA_PLATFORM=xcb` via `flatpak run org.prismlauncher.PrismLauncher`, monitored
    via `/proc`, warns via `notify-send`, and closes cleanly via `flatpak kill`.
"""

from __future__ import annotations

import copy
import csv
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from .config import ROOT
from .record import load_learner, now_iso, save_learner

FOD_PORT = int(os.environ.get("FOD_PORT", "8788"))
PRISM_APP_ID = "org.prismlauncher.PrismLauncher"
_WIN_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0

DEFAULT_ARCADE: dict[str, Any] = {
    "enabled": True,
    "minutes_per_point": 15,       # 15 min of active solid writing earns 1 point (saved across sessions)
    "points_to_unlock": 1,         # ADHD-friendly default: 1 point (15 min solid writing) unlocks gaming
    "reward_game_minutes": 30,     # ADHD-friendly 1:2 ratio: 1 min solid work = 2 min gaming (15m -> 30m)
    "rules_customized": False,     # Set True once parent saves custom numbers on /parent
    "lock_standalone": False,      # Optional parent setting: lock standalone Fists of Doom when bank is 0
    "gate_minecraft": True,        # Gate Minecraft Java edition & launcher when bank is 0
    "gate_bedrock": True,          # Gate Minecraft Bedrock (Minecraft for Windows) when bank is 0
    "parent_override_until": 0.0,  # Persistent parent override: 0 = off, -1 = until turned off, >now = epoch
    "parent_pin_hash": "",         # Salted PBKDF2-SHA256 hash of parent override password (empty = not set yet)
    "parent_pin_salt": "",         # Random hex salt for parent_pin_hash
    "minecraft_instance": "",      # Optional specific Prism instance ID ("" = auto / SelectedInstance)
    "committed_work_seconds": 0.0, # Active verified seconds toward next point (persisted across sessions)
    "points_towards_unlock": 0,    # Whole points earned toward next game unlock (persisted across sessions)
    "lifetime_work_seconds": 0.0,
    "lifetime_points_earned": 0,
    "lifetime_sentences_verified": 0,
    "game_seconds_available": 0.0,
    "lifetime_game_seconds_played": 0.0,
    "load_grace_minutes": 3,         # Free loading grace for Minecraft (0–5 min; Fists of Doom uses 15s)
    "max_session_minutes": 90,       # Max play time per session/day before refresh (default 90m = 1.5h; 0 = unlimited)
    "session_refresh_mode": "daily", # "daily" | "cooldown_2h" | "cooldown_4h" | "cooldown_6h"
    "session_seconds_used": 0.0,     # Active gameplay seconds consumed in current play window
    "session_window_key": "",        # Logical play-day key (YYYY-MM-DD anchored at lockout_end)
    "session_last_play_ts": 0.0,     # Epoch timestamp of last active gameplay second (for cooldown refresh)
    "lockout_enabled": True,         # Bedtime / quiet-hours lockout (default 8:00 PM – 7:00 AM)
    "lockout_start": "20:00",        # 24h HH:MM local time
    "lockout_end": "07:00",          # 24h HH:MM local time
    "history": [],
}

# Isolated ephemeral state for `/?sandbox=1` so Parent Try-It never mutates the child's points or game bank.
_SANDBOX_ARCADE: dict[str, Any] = copy.deepcopy(DEFAULT_ARCADE)

MAX_TURN_ACTIVE_SECONDS = 75.0
MAX_PENDING_EFFORT_SECONDS = 120.0
MAX_ORAL_BUFFER_SECONDS = 150.0
_MC_GRACE_COOLDOWN_SEC = 600.0  # Require 10m gap between launches for a fresh full loading grace (prevents restart farming)

_STATE_LOCK = threading.Lock()
_WATCHDOG_STARTED = False
_MC_LAUNCHED_AT = 0.0
_MC_GRACE_UNTIL = 0.0          # Epoch until which Minecraft loading grace is active (0 credits deducted)
_MC_LAST_SESSION_END_AT = 0.0
_MC_WARNED_ONE_MIN = False
_PARENT_SETUP_UNTIL = 0.0      # Unlocked parent maintenance window for Microsoft login / instance setup
_APPPKG_BEDROCK_CACHE: tuple[float, bool] = (0.0, False)


# ------------------------------------------------------------------ Local Game Discovery


def fod_install_dir() -> Path:
    override = (os.environ.get("FOD_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / "FistsOfDoom").resolve()


def is_fod_installed() -> bool:
    """True IF AND ONLY IF Fists of Doom is installed locally on this machine."""
    d = fod_install_dir()
    return d.is_dir() and (d / "server_multiplayer.py").is_file() and (d / "index.html").is_file()


def _is_win() -> bool:
    return os.name == "nt"


def _win_prism_exe() -> Path | None:
    """Locates native Windows `prismlauncher.exe` across standard Winget, installer, and Scoop paths."""
    if not _is_win():
        return None
    override = (os.environ.get("PRISM_EXE") or "").strip()
    if override and Path(override).is_file():
        return Path(override)
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    prog = Path(os.environ.get("ProgramFiles") or r"C:\Program Files")
    prog_x86 = Path(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)")
    candidates = [
        local_app / "Programs" / "PrismLauncher" / "prismlauncher.exe",
        prog / "PrismLauncher" / "prismlauncher.exe",
        prog_x86 / "PrismLauncher" / "prismlauncher.exe",
        home / "scoop" / "apps" / "prismlauncher" / "current" / "prismlauncher.exe",
    ]
    which_p = shutil.which("prismlauncher.exe") or shutil.which("prismlauncher")
    if which_p:
        candidates.append(Path(which_p))
    for p in candidates:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def _win_bedrock_info() -> dict[str, Any]:
    """Detects Minecraft Bedrock Edition (`Minecraft for Windows`) via Store/Xbox paths or AppxPackage."""
    global _APPPKG_BEDROCK_CACHE
    if (os.environ.get("BEDROCK_FORCE_INSTALLED") or "").strip() == "1":
        return {
            "installed": True,
            "exe": None,
            "aumid": r"Microsoft.MinecraftUWP_8wekyb3d8bbwe!App",
        }
    if not _is_win():
        return {"installed": False, "exe": None, "aumid": r"Microsoft.MinecraftUWP_8wekyb3d8bbwe!App"}

    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    sys_drive = os.environ.get("SystemDrive") or "C:\\"
    if len(sys_drive) == 2 and sys_drive[1] == ":":
        sys_drive = sys_drive + "\\"

    found_exe: str | None = None
    for drv in (Path(sys_drive), Path("D:\\")):
        cand = drv / "XboxGames" / "Minecraft for Windows" / "Content" / "Minecraft.Windows.exe"
        try:
            if cand.is_file():
                found_exe = str(cand)
                break
        except OSError:
            continue

    has_pkg_dir = False
    aumid = r"Microsoft.MinecraftUWP_8wekyb3d8bbwe!App"
    pkgs_dir = local_app / "Packages"
    try:
        if pkgs_dir.is_dir():
            for child in pkgs_dir.iterdir():
                nm = child.name
                if nm.startswith("Microsoft.MinecraftUWP_"):
                    has_pkg_dir = True
                    aumid = f"{nm}!App"
                    break
                if nm.startswith("Microsoft.MinecraftWindowsBeta_"):
                    has_pkg_dir = True
                    aumid = f"{nm}!App"
    except OSError:
        pass

    if found_exe or has_pkg_dir:
        return {"installed": True, "exe": found_exe, "aumid": aumid}

    now = time.time()
    cached_ts, cached_val = _APPPKG_BEDROCK_CACHE
    if now - cached_ts < 30.0:
        return {"installed": cached_val, "exe": None, "aumid": aumid}

    ps = shutil.which("powershell.exe") or None
    appx_found = False
    if ps:
        try:
            out = subprocess.check_output(
                [
                    ps,
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "(Get-AppxPackage -Name 'Microsoft.MinecraftUWP*' -ErrorAction SilentlyContinue | Select-Object -First 1).PackageFamilyName",
                ],
                text=True,
                timeout=2.5,
                creationflags=_WIN_NO_WINDOW,
            ).strip()
            if out:
                appx_found = True
                aumid = f"{out}!App"
        except Exception:
            pass
    _APPPKG_BEDROCK_CACHE = (now, appx_found)
    return {"installed": appx_found, "exe": None, "aumid": aumid}


def _win_official_minecraft_info() -> dict[str, Any]:
    """Detects Official Mojang / Xbox App Minecraft Java Launcher on Windows."""
    if not _is_win():
        return {"installed": False, "exe": None, "has_store_launcher": False, "has_bedrock": False}
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    prog = Path(os.environ.get("ProgramFiles") or r"C:\Program Files")
    prog_x86 = Path(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)")
    sys_drive = os.environ.get("SystemDrive") or "C:\\"
    if len(sys_drive) == 2 and sys_drive[1] == ":":
        sys_drive = sys_drive + "\\"

    exe_candidates = [
        Path(sys_drive) / "XboxGames" / "Minecraft Launcher" / "Content" / "Minecraft.exe",
        prog_x86 / "Minecraft Launcher" / "MinecraftLauncher.exe",
        prog / "Minecraft Launcher" / "MinecraftLauncher.exe",
    ]
    found_exe: str | None = None
    for p in exe_candidates:
        try:
            if p.is_file():
                found_exe = str(p)
                break
        except OSError:
            continue

    pkgs_dir = local_app / "Packages"
    has_store_launcher = False
    try:
        if pkgs_dir.is_dir():
            for child in pkgs_dir.iterdir():
                if child.name.startswith("Microsoft.4297127D64EC6_"):
                    has_store_launcher = True
                    break
    except OSError:
        pass

    dot_mc = appdata / ".minecraft"
    has_dot_mc = False
    try:
        has_dot_mc = dot_mc.is_dir() and (
            (dot_mc / "launcher_profiles.json").is_file() or (dot_mc / "versions").is_dir()
        )
    except OSError:
        pass

    has_bedrock = _win_bedrock_info()["installed"]
    java_launcher_installed = bool(found_exe or has_store_launcher or has_dot_mc)
    return {
        "installed": java_launcher_installed or has_bedrock,
        "java_installed": java_launcher_installed,
        "exe": found_exe,
        "has_store_launcher": has_store_launcher,
        "has_bedrock": has_bedrock,
    }


def prism_data_dir() -> Path:
    override = (os.environ.get("PRISM_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    home = Path.home()
    if _is_win():
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "PrismLauncher"
        return home / "AppData" / "Roaming" / "PrismLauncher"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "PrismLauncher"
    flatpak_data = home / ".var" / "app" / PRISM_APP_ID / "data" / "PrismLauncher"
    if flatpak_data.exists() or (home / ".local" / "share" / "flatpak" / "app" / PRISM_APP_ID).exists():
        return flatpak_data
    native_linux = home / ".local" / "share" / "PrismLauncher"
    if native_linux.exists():
        return native_linux
    return flatpak_data


def is_minecraft_bedrock_installed() -> bool:
    """True IF AND ONLY IF Minecraft Bedrock Edition (`Minecraft for Windows`) is installed locally."""
    return bool(_win_bedrock_info()["installed"])


def minecraft_java_flavor() -> str:
    """Returns `'prism'`, `'official'`, or `''` for Minecraft Java Edition specifically."""
    if (os.environ.get("PRISM_FORCE_INSTALLED") or "").strip() == "1":
        return "prism"
    home = Path.home()
    if _is_win():
        if _win_prism_exe() is not None:
            return "prism"
        pdir = prism_data_dir()
        if (pdir / "prismlauncher.cfg").is_file() or (pdir / "instances").is_dir():
            return "prism"
        if _win_official_minecraft_info()["java_installed"]:
            return "official"
        return ""
    if sys.platform == "darwin":
        if Path("/Applications/Prism Launcher.app").exists() or (home / "Applications/Prism Launcher.app").exists():
            return "prism"
        if Path("/Applications/Minecraft.app").exists() or (home / "Applications/Minecraft.app").exists():
            return "official"
        return ""
    # Chromebook (Crostini) & Desktop Linux
    if (
        (home / ".local" / "share" / "flatpak" / "app" / PRISM_APP_ID).exists()
        or Path(f"/var/lib/flatpak/app/{PRISM_APP_ID}").exists()
        or (home / ".local" / "share" / "flatpak" / "exports" / "share" / "applications" / f"{PRISM_APP_ID}.desktop").exists()
        or shutil.which("prismlauncher") is not None
    ):
        return "prism"
    if shutil.which("minecraft-launcher") is not None or (home / ".minecraft" / "versions").is_dir():
        return "official"
    return ""


def is_minecraft_java_installed() -> bool:
    """True IF AND ONLY IF Minecraft Java Edition (Prism or Official Launcher) is installed locally."""
    return bool(minecraft_java_flavor())


def minecraft_flavor() -> str:
    """Returns `'prism'`, `'official'`, `'bedrock'`, or `''` if no Minecraft edition is installed."""
    jf = minecraft_java_flavor()
    if jf:
        return jf
    if is_minecraft_bedrock_installed():
        return "bedrock"
    return ""


def is_minecraft_installed() -> bool:
    """True IF AND ONLY IF Minecraft Java Edition and/or Bedrock Edition is installed locally."""
    return is_minecraft_java_installed() or is_minecraft_bedrock_installed()


def is_any_game_installed() -> bool:
    return is_fod_installed() or is_minecraft_installed()


def _parse_kv_cfg(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("[") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def list_minecraft_instances() -> dict[str, Any]:
    """Discovers installed Prism Launcher instances and selected default instance."""
    pdir = prism_data_dir()
    cfg = _parse_kv_cfg(pdir / "prismlauncher.cfg")
    selected = cfg.get("SelectedInstance", "").strip()
    inst_root = pdir / "instances"
    instances: list[dict[str, str]] = []
    if inst_root.is_dir():
        for child in sorted(inst_root.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name.startswith("_") or child.name.startswith("."):
                continue
            icfg_path = child / "instance.cfg"
            if not icfg_path.is_file() and not (child / "mmc-pack.json").is_file():
                continue
            icfg = _parse_kv_cfg(icfg_path)
            label = icfg.get("name") or child.name
            instances.append({"id": child.name, "name": label})
    valid_ids = {i["id"] for i in instances}
    default_id = selected if selected in valid_ids else (instances[0]["id"] if len(instances) == 1 else "")
    return {"instances": instances, "selected": selected, "default_id": default_id}


# ------------------------------------------------------------------ Minecraft Process Control & Shelf Gating


_MC_JAVA_MARKERS = (
    "org.prismlauncher",
    "prismlauncher",
    "net.minecraft",
    ".minecraft",
    "cpw.mods",
    "net.fabricmc",
    "mojang",
)


def _is_minecraft_java_cmdline(cmdline: str) -> bool:
    low = (cmdline or "").lower()
    return any(tok in low for tok in _MC_JAVA_MARKERS)


def minecraft_process_state() -> dict[str, bool]:
    """Inspects running processes across Windows, Linux/Chromebook, and macOS without console flashes."""
    launcher = False
    java_running = False
    bedrock_running = False

    # 1. Native Windows 11/10 (`tasklist` + conditional `Win32_Process` Java CommandLine check)
    if _is_win():
        has_java_proc = False
        try:
            out = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True,
                timeout=2.0,
                creationflags=_WIN_NO_WINDOW,
            )
            for row in csv.reader(out.splitlines()):
                if not row:
                    continue
                img = row[0].strip().lower()
                if img in ("prismlauncher.exe", "minecraftlauncher.exe", "minecraft.exe"):
                    launcher = True
                elif img == "minecraft.windows.exe":
                    bedrock_running = True
                elif img in ("javaw.exe", "java.exe"):
                    has_java_proc = True
        except Exception:
            pass

        if has_java_proc:
            ps = shutil.which("powershell.exe") or "powershell"
            try:
                cmd_out = subprocess.check_output(
                    [
                        ps,
                        "-NoProfile",
                        "-NonInteractive",
                        "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='javaw.exe' OR Name='java.exe'\" | Select-Object -ExpandProperty CommandLine",
                    ],
                    text=True,
                    timeout=3.0,
                    creationflags=_WIN_NO_WINDOW,
                )
                for line in cmd_out.splitlines():
                    if _is_minecraft_java_cmdline(line):
                        java_running = True
                        break
            except Exception:
                pass

        game_jvm = java_running or bedrock_running
        return {
            "launcher": launcher,
            "java_running": java_running,
            "bedrock_running": bedrock_running,
            "game_jvm": game_jvm,
            "any": launcher or game_jvm,
        }

    # 2. Linux / Chromebook Crostini (`/proc`)
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw = (entry / "cmdline").read_bytes()
                if not raw:
                    continue
                parts = [p.decode("utf-8", errors="ignore") for p in raw.split(b"\x00") if p]
                if not parts:
                    continue
                joined = " ".join(parts)
                if "prism-gated-launch.sh" in joined or "minecraft-gated-launch.py" in joined:
                    continue
                exe_name = Path(parts[0]).name.lower()
                if "prismlauncher" in exe_name or "minecraft-launcher" in exe_name:
                    launcher = True
                elif exe_name.startswith("java") and _is_minecraft_java_cmdline(joined):
                    java_running = True
            except OSError:
                continue
        return {
            "launcher": launcher,
            "java_running": java_running,
            "bedrock_running": False,
            "game_jvm": java_running,
            "any": launcher or java_running,
        }

    # 3. macOS fallback
    if sys.platform == "darwin":
        try:
            out = subprocess.check_output(["ps", "-axo", "command"], text=True, timeout=1.5)
            for line in out.splitlines():
                if "minecraft-gated-launch.py" in line:
                    continue
                if "Prism Launcher.app" in line or "prismlauncher" in line.lower() or "Minecraft.app/Contents/MacOS" in line:
                    launcher = True
                if "java" in line and _is_minecraft_java_cmdline(line):
                    java_running = True
        except Exception:
            pass
    return {
        "launcher": launcher,
        "java_running": java_running,
        "bedrock_running": False,
        "game_jvm": java_running,
        "any": launcher or java_running,
    }


def _desktop_notify(title: str, body: str, urgent: bool = False) -> None:
    """Shows a native OS notification (Windows 11 WinRT Toast + chime, Linux `notify-send`, macOS `osascript`)."""
    if _is_win():
        ps = shutil.which("powershell.exe") or "powershell"
        env = dict(os.environ)
        env["GT_TOAST_TITLE"] = title
        env["GT_TOAST_BODY"] = body
        env["GT_TOAST_URGENT"] = "1" if urgent else "0"
        ps_script = (
            "if ($env:GT_TOAST_URGENT -eq '1') { try { [console]::beep(880,160); [console]::beep(1046,200) } catch {} }; "
            "try { "
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
            "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null; "
            "$t = [System.Security.SecurityElement]::Escape($env:GT_TOAST_TITLE); "
            "$b = [System.Security.SecurityElement]::Escape($env:GT_TOAST_BODY); "
            "$sc = if ($env:GT_TOAST_URGENT -eq '1') { ' scenario=\"reminder\"' } else { '' }; "
            "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
            "$xml.LoadXml(\"<toast$sc><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual></toast>\"); "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
            "$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'; "
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast) "
            "} catch {}"
        )
        try:
            subprocess.Popen(
                [ps, "-NoProfile", "-NonInteractive", "-Command", ps_script],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_WIN_NO_WINDOW,
            )
        except Exception:
            pass
        return

    if sys.platform == "darwin":
        osa = shutil.which("osascript")
        if osa:
            safe_t = title.replace('"', '\\"')
            safe_b = body.replace('"', '\\"')
            try:
                subprocess.Popen(
                    [osa, "-e", f'display notification "{safe_b}" with title "{safe_t}"'],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass
        return

    ns = shutil.which("notify-send")
    if not ns:
        return
    cmd = [ns]
    if urgent:
        cmd.extend(["-u", "critical"])
    cmd.extend([title, body])
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def stop_minecraft(*, close_bedrock: bool = True, close_java: bool = True) -> None:
    """Cleanly closes Minecraft & its launcher (Windows Bedrock & Java, Linux Flatpak, macOS)."""
    if _is_win():
        ps = shutil.which("powershell.exe") or "powershell"
        names: list[str] = []
        if close_bedrock:
            names.append("'Minecraft.Windows'")
        if close_java:
            names.extend(["'prismlauncher'", "'MinecraftLauncher'", "'Minecraft'"])
        names_expr = ",".join(names) if names else ""
        java_block = (
            "$mcJava = Get-CimInstance Win32_Process -Filter \"Name='javaw.exe' OR Name='java.exe'\" | "
            "Where-Object { $_.CommandLine -match 'prismlauncher|net\\.minecraft|\\.minecraft|cpw\\.mods|net\\.fabricmc|mojang' }; "
            if close_java
            else "$mcJava = @(); "
        )
        apps_block = (
            f"$mcApps = Get-Process -Name {names_expr} -ErrorAction SilentlyContinue; "
            if names_expr
            else "$mcApps = @(); "
        )
        stop_apps_block = (
            f"Stop-Process -Name {names_expr} -Force -ErrorAction SilentlyContinue; "
            if names_expr
            else ""
        )
        ps_kill = (
            java_block
            + apps_block
            + "foreach ($p in $mcApps) { try { $null = $p.CloseMainWindow() } catch {} }; "
            + "foreach ($j in $mcJava) { try { $gp = Get-Process -Id $j.ProcessId -ErrorAction SilentlyContinue; if ($gp) { $null = $gp.CloseMainWindow() } } catch {} }; "
            + "Start-Sleep -Milliseconds 1200; "
            + stop_apps_block
            + "foreach ($j in $mcJava) { Stop-Process -Id $j.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        try:
            subprocess.run(
                [ps, "-NoProfile", "-NonInteractive", "-Command", ps_kill],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8.0,
                check=False,
                creationflags=_WIN_NO_WINDOW,
            )
        except Exception:
            pass
        return

    if not close_java:
        return
    fp = shutil.which("flatpak")
    if fp:
        subprocess.run([fp, "kill", PRISM_APP_ID], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if sys.platform == "darwin":
        for pat in ("Prism Launcher", "Minecraft.app/Contents/MacOS", "net.minecraft.client.main.Main", "org.prismlauncher"):
            subprocess.run(["pkill", "-f", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        for pat in ("prismlauncher", "minecraft-launcher", "net.minecraft.client.main.Main", "org.prismlauncher"):
            subprocess.run(["pkill", "-f", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def launch_minecraft(
    *,
    edition: str = "auto",
    instance_override: str | None = None,
    parent_setup: bool = False,
) -> dict[str, Any]:
    """Launches Minecraft Bedrock (`edition='bedrock'`) or Java (`edition='java'`), or auto-selects."""
    global _MC_LAUNCHED_AT, _MC_WARNED_ONE_MIN, _PARENT_SETUP_UNTIL
    java_flav = minecraft_java_flavor()
    has_bedrock = is_minecraft_bedrock_installed()
    if not java_flav and not has_bedrock:
        raise RuntimeError("Minecraft is not installed on this computer.")

    req_ed = (edition or "auto").strip().lower()
    if req_ed == "bedrock":
        if not has_bedrock:
            raise RuntimeError("Minecraft Bedrock Edition is not installed on this computer.")
        target_ed = "bedrock"
    elif req_ed == "java":
        if not java_flav:
            raise RuntimeError("Minecraft Java Edition is not installed on this computer.")
        target_ed = "java"
    else:
        target_ed = "java" if java_flav else "bedrock"

    if parent_setup:
        _PARENT_SETUP_UNTIL = time.time() + 1800.0
    else:
        now_l = time.time()
        _MC_LAUNCHED_AT = now_l
        _MC_WARNED_ONE_MIN = False
        _arm_minecraft_load_grace(now_l)

    # Launch Minecraft Bedrock Edition (`Minecraft for Windows`) directly
    if target_ed == "bedrock":
        bed = _win_bedrock_info()
        aumid = bed.get("aumid") or r"Microsoft.MinecraftUWP_8wekyb3d8bbwe!App"
        subprocess.Popen(
            ["explorer.exe", f"shell:AppsFolder\\{aumid}"],
            creationflags=_WIN_NO_WINDOW,
        )
        return {"ok": True, "edition": "bedrock", "instance": None, "parent_setup": parent_setup, "flavor": "bedrock"}

    # Launch Minecraft Java Edition (Prism Launcher or Official Launcher)
    chosen = ""
    if java_flav == "prism":
        inst_info = list_minecraft_instances()
        valid_ids = {i["id"] for i in inst_info["instances"]}
        if not parent_setup:
            req = (instance_override or "").strip()
            if req and req in valid_ids:
                chosen = req
            elif inst_info["default_id"]:
                chosen = inst_info["default_id"]

    # 1. Native Windows 11/10 (Java)
    if _is_win():
        prism_exe = _win_prism_exe()
        if prism_exe is not None:
            cmd = [str(prism_exe)]
            if chosen:
                cmd.extend(["--launch", chosen])
            subprocess.Popen(cmd, cwd=str(prism_exe.parent))
            return {"ok": True, "edition": "java", "instance": chosen or None, "parent_setup": parent_setup, "flavor": "prism"}

        off = _win_official_minecraft_info()
        if off["exe"]:
            subprocess.Popen([off["exe"]])
            return {"ok": True, "edition": "java", "instance": None, "parent_setup": parent_setup, "flavor": "official"}
        if off["has_store_launcher"]:
            subprocess.Popen(
                ["explorer.exe", r"shell:AppsFolder\Microsoft.4297127D64EC6_8wekyb3d8bbwe!Minecraft"],
                creationflags=_WIN_NO_WINDOW,
            )
            return {"ok": True, "edition": "java", "instance": None, "parent_setup": parent_setup, "flavor": "official"}
        raise RuntimeError("Could not locate Prism Launcher or Minecraft Java Launcher executable on Windows.")

    # 2. macOS
    if sys.platform == "darwin":
        for app_p in (Path("/Applications/Prism Launcher.app"), Path.home() / "Applications/Prism Launcher.app"):
            if app_p.exists():
                cmd = ["open", "-a", str(app_p)]
                if chosen:
                    cmd.extend(["--args", "--launch", chosen])
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"ok": True, "instance": chosen or None, "parent_setup": parent_setup, "flavor": "prism"}
        for mc_app in (Path("/Applications/Minecraft.app"), Path.home() / "Applications/Minecraft.app"):
            if mc_app.exists():
                subprocess.Popen(["open", "-a", str(mc_app)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return {"ok": True, "instance": None, "parent_setup": parent_setup, "flavor": "official"}
        raise RuntimeError("Could not locate Prism Launcher.app or Minecraft.app on macOS.")

    # 3. Chromebook (Crostini) & Desktop Linux
    env = dict(os.environ)
    is_crostini = Path("/dev/.cros_milestone").exists()
    if is_crostini:
        env["QT_QPA_PLATFORM"] = "xcb"

    fp = shutil.which("flatpak")
    has_flatpak_prism = fp and (
        (Path.home() / ".local" / "share" / "flatpak" / "app" / PRISM_APP_ID).exists()
        or Path(f"/var/lib/flatpak/app/{PRISM_APP_ID}").exists()
    )
    if has_flatpak_prism:
        if is_crostini:
            subprocess.run(
                [fp, "--user", "override", "--env=QT_QPA_PLATFORM=xcb", PRISM_APP_ID],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        cmd = [fp, "run", PRISM_APP_ID]
        if chosen:
            cmd.extend(["--launch", chosen])
        subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return {"ok": True, "instance": chosen or None, "parent_setup": parent_setup, "flavor": "prism"}

    native_prism = shutil.which("prismlauncher")
    if native_prism:
        cmd = [native_prism]
        if chosen:
            cmd.extend(["--launch", chosen])
        subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "instance": chosen or None, "parent_setup": parent_setup, "flavor": "prism"}

    native_mc = shutil.which("minecraft-launcher")
    if native_mc:
        subprocess.Popen([native_mc], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True, "instance": None, "parent_setup": parent_setup, "flavor": "official"}

    raise RuntimeError("Could not find Prism Launcher or Minecraft Launcher binary on this system.")


def sync_minecraft_desktop_gate(gate_enabled: bool, gate_bedrock: bool = True) -> None:
    """Syncs OS-level Minecraft gating across Windows (Java + Bedrock), macOS, ChromeOS, and Linux."""
    any_gate = bool(gate_enabled or gate_bedrock)
    if _is_win():
        ps = shutil.which("powershell.exe") or "powershell"
        pyw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
        if not pyw.is_file():
            cand = Path(sys.executable).with_name("pythonw.exe")
            pyw = cand if cand.is_file() else Path(sys.executable)
        launch_py = ROOT / "launch.py"
        gated_py = ROOT / "bin" / "minecraft-gated-launch.py"
        prism_exe = _win_prism_exe()
        bed_info = _win_bedrock_info()
        tutor_ico = ROOT / "static" / "icon.ico"

        env = dict(os.environ)
        env["GT_ANY_GATE"] = "1" if any_gate else "0"
        env["GT_GATE_JAVA"] = "1" if gate_enabled else "0"
        env["GT_GATE_BEDROCK"] = "1" if (gate_bedrock and bed_info["installed"]) else "0"
        env["GT_PYW"] = str(pyw)
        env["GT_ROOT"] = str(ROOT)
        env["GT_LAUNCH"] = str(launch_py)
        env["GT_GATED_PY"] = str(gated_py)
        env["GT_PRISM_EXE"] = str(prism_exe) if prism_exe else ""
        env["GT_BEDROCK_EXE"] = str(bed_info.get("exe") or "")
        env["GT_TUTOR_ICO"] = str(tutor_ico) if tutor_ico.is_file() else ""

        ps_sync = (
            "$wsh = New-Object -ComObject WScript.Shell; "
            "$startup = [Environment]::GetFolderPath('Startup'); "
            "$desktop = [Environment]::GetFolderPath('Desktop'); "
            "$wdLnk = Join-Path $startup 'Gemini Tutor Watchdog.lnk'; "
            "if ($env:GT_ANY_GATE -eq '1') { "
            "  if ($startup -and (Test-Path $startup)) { "
            "    $s = $wsh.CreateShortcut($wdLnk); "
            "    $s.TargetPath = $env:GT_PYW; "
            "    $s.Arguments = '\"' + $env:GT_LAUNCH + '\" --no-open'; "
            "    $s.WorkingDirectory = $env:GT_ROOT; "
            "    $s.Description = 'Gemini Tutor Background Minecraft Time-Gating Watchdog'; "
            "    $s.Save(); "
            "  } "
            "} else { "
            "  if (Test-Path $wdLnk) { Remove-Item $wdLnk -Force -ErrorAction SilentlyContinue } "
            "}; "
            "if ($desktop -and (Test-Path $desktop) -and (Test-Path $env:GT_GATED_PY)) { "
            "  $prismLnk = Join-Path $desktop 'Prism Launcher.lnk'; "
            "  if ($env:GT_GATE_JAVA -eq '1') { "
            "    if ((Test-Path $prismLnk) -or $env:GT_PRISM_EXE) { "
            "      $m = $wsh.CreateShortcut($prismLnk); "
            "      $m.TargetPath = $env:GT_PYW; "
            "      $m.Arguments = '\"' + $env:GT_GATED_PY + '\" --edition java'; "
            "      $m.WorkingDirectory = $env:GT_ROOT; "
            "      $m.Description = 'Minecraft Java (Earned Time via Gemini Tutor)'; "
            "      if ($env:GT_PRISM_EXE -and (Test-Path $env:GT_PRISM_EXE)) { $m.IconLocation = $env:GT_PRISM_EXE + ',0' }; "
            "      $m.Save(); "
            "    } "
            "  } elseif ((Test-Path $prismLnk) -and $env:GT_PRISM_EXE -and (Test-Path $env:GT_PRISM_EXE)) { "
            "    $m = $wsh.CreateShortcut($prismLnk); "
            "    if ($m.Arguments -like '*minecraft-gated-launch.py*') { "
            "      $m.TargetPath = $env:GT_PRISM_EXE; $m.Arguments = ''; $m.WorkingDirectory = Split-Path $env:GT_PRISM_EXE; "
            "      $m.IconLocation = $env:GT_PRISM_EXE + ',0'; $m.Save(); "
            "    } "
            "  }; "
            "  $bedLnk = Join-Path $desktop 'Minecraft Bedrock.lnk'; "
            "  if ($env:GT_GATE_BEDROCK -eq '1') { "
            "    $b = $wsh.CreateShortcut($bedLnk); "
            "    $b.TargetPath = $env:GT_PYW; "
            "    $b.Arguments = '\"' + $env:GT_GATED_PY + '\" --edition bedrock'; "
            "    $b.WorkingDirectory = $env:GT_ROOT; "
            "    $b.Description = 'Minecraft Bedrock (Earned Time via Gemini Tutor)'; "
            "    if ($env:GT_BEDROCK_EXE -and (Test-Path $env:GT_BEDROCK_EXE)) { $b.IconLocation = $env:GT_BEDROCK_EXE + ',0' } "
            "    elseif ($env:GT_TUTOR_ICO) { $b.IconLocation = $env:GT_TUTOR_ICO }; "
            "    $b.Save(); "
            "  } elseif (Test-Path $bedLnk) { "
            "    $b = $wsh.CreateShortcut($bedLnk); "
            "    if ($b.Arguments -like '*minecraft-gated-launch.py*') { Remove-Item $bedLnk -Force -ErrorAction SilentlyContinue } "
            "  } "
            "}"
        )
        try:
            subprocess.run(
                [ps, "-NoProfile", "-NonInteractive", "-Command", ps_sync],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=6.0,
                check=False,
                creationflags=_WIN_NO_WINDOW,
            )
        except Exception:
            pass
        return

    if sys.platform == "darwin":
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_path = plist_dir / "com.geminitutor.watchdog.plist"
        py_bin = ROOT / ".venv" / "bin" / "python"
        if not py_bin.is_file():
            py_bin = Path(sys.executable)
        try:
            if gate_enabled:
                plist_dir.mkdir(parents=True, exist_ok=True)
                plist_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.geminitutor.watchdog</string>
  <key>ProgramArguments</key>
  <array>
    <string>{py_bin}</string>
    <string>{ROOT / "launch.py"}</string>
    <string>--no-open</string>
  </array>
  <key>WorkingDirectory</key><string>{ROOT}</string>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
"""
                plist_path.write_text(plist_xml, encoding="utf-8")
            elif plist_path.is_file():
                plist_path.unlink()
        except OSError:
            pass
        return

    home = Path.home()
    # Desktop Linux XDG autostart watchdog
    autostart_dir = home / ".config" / "autostart"
    autostart_file = autostart_dir / "gemini-tutor-watchdog.desktop"
    py_linux = ROOT / ".venv" / "bin" / "python"
    if not py_linux.is_file():
        py_linux = Path(sys.executable)
    try:
        if gate_enabled:
            autostart_dir.mkdir(parents=True, exist_ok=True)
            autostart_file.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Gemini Tutor Minecraft Watchdog\n"
                f'Exec="{py_linux}" "{ROOT / "launch.py"}" --no-open\n'
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        elif autostart_file.is_file():
            autostart_file.unlink()
    except OSError:
        pass

    export_desktop = home / ".local" / "share" / "flatpak" / "exports" / "share" / "applications" / f"{PRISM_APP_ID}.desktop"
    local_desktop = home / ".local" / "share" / "applications" / f"{PRISM_APP_ID}.desktop"
    wrapper = ROOT / "bin" / "prism-gated-launch.sh"
    if not export_desktop.is_file() or not wrapper.is_file():
        return
    try:
        wrapper.chmod(0o755)
    except OSError:
        pass

    try:
        src_txt = export_desktop.read_text(encoding="utf-8", errors="ignore")
        local_desktop.parent.mkdir(parents=True, exist_ok=True)
        if gate_enabled:
            gated_txt = re.sub(
                r"^Exec=.*$",
                f'Exec="{wrapper}" %U',
                src_txt,
                flags=re.MULTILINE,
            )
            local_desktop.write_text(gated_txt, encoding="utf-8")
        else:
            if local_desktop.is_file():
                cur = local_desktop.read_text(encoding="utf-8", errors="ignore")
                if "prism-gated-launch.sh" in cur:
                    local_desktop.unlink()
    except OSError:
        pass


# ------------------------------------------------------------------ Persistent Record Helpers


_REFRESH_COOLDOWN_SEC: dict[str, float] = {
    "cooldown_2h": 2 * 3600.0,
    "cooldown_4h": 4 * 3600.0,
    "cooldown_6h": 6 * 3600.0,
}


def _parse_hhmm(raw: str | None, fallback: tuple[int, int]) -> tuple[int, int]:
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(raw or ""))
    if not m:
        return fallback
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh, mm
    return fallback


def _fmt_hhmm(hh: int, mm: int) -> str:
    return f"{hh:02d}:{mm:02d}"


def _fmt_12h(hh: int, mm: int) -> str:
    ampm = "AM" if hh < 12 else "PM"
    h12 = hh % 12 or 12
    return f"{h12}:{mm:02d} {ampm}"


def _arm_minecraft_load_grace(now_ts: float, arc: dict[str, Any] | None = None) -> None:
    """Starts loading grace so Mojang splash & world load don't burn credits (anti-restart-farming)."""
    global _MC_GRACE_UNTIL
    try:
        if arc is None:
            arc = ensure_arcade(load_learner())
        grace_min = float(arc.get("load_grace_minutes", 3))
    except Exception:
        grace_min = 3.0
    grace_sec = max(0.0, min(300.0, grace_min * 60.0))
    if grace_sec <= 0.0:
        _MC_GRACE_UNTIL = 0.0
        return
    # Full loading grace on a fresh play session; quick 15s reconnect buffer if closed & reopened within 10m
    if _MC_LAST_SESSION_END_AT > 0.0 and (now_ts - _MC_LAST_SESSION_END_AT) < _MC_GRACE_COOLDOWN_SEC:
        _MC_GRACE_UNTIL = max(_MC_GRACE_UNTIL, now_ts + min(15.0, grace_sec))
    else:
        _MC_GRACE_UNTIL = max(_MC_GRACE_UNTIL, now_ts + grace_sec)


def lockout_status(arc: dict[str, Any], now_dt: datetime.datetime | None = None) -> dict[str, Any]:
    """Evaluates quiet-hours / bedtime lockout (default 20:00–07:00 local time)."""
    dt = now_dt or datetime.datetime.now()
    enabled = bool(arc.get("lockout_enabled", True))
    sh, sm = _parse_hhmm(arc.get("lockout_start"), (20, 0))
    eh, em = _parse_hhmm(arc.get("lockout_end"), (7, 0))
    start_s = _fmt_hhmm(sh, sm)
    end_s = _fmt_hhmm(eh, em)
    start_lbl = _fmt_12h(sh, sm)
    end_lbl = _fmt_12h(eh, em)

    start_sec = sh * 3600 + sm * 60
    end_sec = eh * 3600 + em * 60
    now_sec = dt.hour * 3600 + dt.minute * 60 + dt.second

    if not enabled or start_sec == end_sec:
        return {
            "enabled": enabled,
            "active": False,
            "start": start_s,
            "end": end_s,
            "start_label": start_lbl,
            "end_label": end_lbl,
            "seconds_until_lockout": None,
            "seconds_until_unlock": 0.0,
        }

    if start_sec > end_sec:
        # Overnight window (e.g. 20:00 -> 07:00)
        active = now_sec >= start_sec or now_sec < end_sec
        if active:
            until_unlock = float((end_sec - now_sec) % 86400)
            until_lockout = None
        else:
            until_unlock = 0.0
            until_lockout = float(start_sec - now_sec)
    else:
        # Daytime window (e.g. 12:00 -> 14:00)
        active = start_sec <= now_sec < end_sec
        if active:
            until_unlock = float(end_sec - now_sec)
            until_lockout = None
        else:
            until_unlock = 0.0
            until_lockout = float((start_sec - now_sec) % 86400)

    return {
        "enabled": True,
        "active": active,
        "start": start_s,
        "end": end_s,
        "start_label": start_lbl,
        "end_label": end_lbl,
        "seconds_until_lockout": round(until_lockout, 1) if until_lockout is not None else None,
        "seconds_until_unlock": round(until_unlock, 1),
    }


def refresh_session_window(
    arc: dict[str, Any],
    now_ts: float | None = None,
    now_dt: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Refreshes the per-session / daily max-play cap window when due and returns cap telemetry."""
    t_now = time.time() if now_ts is None else now_ts
    dt = now_dt or datetime.datetime.fromtimestamp(t_now)
    max_m = max(0, min(360, int(arc.get("max_session_minutes") if arc.get("max_session_minutes") is not None else 90)))
    mode = str(arc.get("session_refresh_mode") or "daily").strip().lower()
    if mode not in ("daily", "cooldown_2h", "cooldown_4h", "cooldown_6h"):
        mode = "daily"
    arc["max_session_minutes"] = max_m
    arc["session_refresh_mode"] = mode

    # Anchor "daily" reset to morning lockout_end (default 07:00) so late-night/early-AM stay in the same cycle
    eh, em = _parse_hhmm(arc.get("lockout_end"), (7, 0))
    shifted_dt = dt - datetime.timedelta(hours=eh, minutes=em)
    day_key = shifted_dt.strftime("%Y-%m-%d")
    last_play_ts = float(arc.get("session_last_play_ts") or 0.0)
    used = max(0.0, float(arc.get("session_seconds_used") or 0.0))

    if mode == "daily":
        if str(arc.get("session_window_key") or "") != day_key:
            used = 0.0
            arc["session_seconds_used"] = 0.0
            arc["session_window_key"] = day_key
    else:
        cd_sec = _REFRESH_COOLDOWN_SEC[mode]
        if last_play_ts > 0.0 and (t_now - last_play_ts) >= cd_sec:
            used = 0.0
            arc["session_seconds_used"] = 0.0
            arc["session_last_play_ts"] = 0.0
            last_play_ts = 0.0

    max_sec = float(max_m * 60)
    if max_m <= 0:
        return {
            "max_session_minutes": 0,
            "max_session_seconds": 0.0,
            "session_seconds_used": round(used, 1),
            "session_seconds_remaining": None,
            "session_cap_reached": False,
            "session_refresh_mode": mode,
            "seconds_until_refresh": 0.0,
        }

    rem_sec = max(0.0, max_sec - used)
    cap_reached = rem_sec < 1.0
    until_refresh = 0.0
    if cap_reached:
        if mode == "daily":
            next_reset = (shifted_dt + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) + datetime.timedelta(hours=eh, minutes=em)
            until_refresh = max(0.0, (next_reset - dt).total_seconds())
        elif last_play_ts > 0.0:
            until_refresh = max(0.0, _REFRESH_COOLDOWN_SEC[mode] - (t_now - last_play_ts))

    return {
        "max_session_minutes": max_m,
        "max_session_seconds": max_sec,
        "session_seconds_used": round(used, 1),
        "session_seconds_remaining": round(rem_sec, 1),
        "session_cap_reached": cap_reached,
        "session_refresh_mode": mode,
        "seconds_until_refresh": round(until_refresh, 1),
    }


def compute_play_limits(
    arc: dict[str, Any],
    *,
    now_ts: float | None = None,
    now_dt: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Single source of truth for playable time, bedtime lockout, and max-session cap."""
    t_now = time.time() if now_ts is None else now_ts
    dt = now_dt or datetime.datetime.fromtimestamp(t_now)
    enabled = bool(arc.get("enabled", True))
    avail = max(0.0, float(arc.get("game_seconds_available") or 0.0))
    override_active = is_parent_override_active(arc, t_now)
    lk = lockout_status(arc, dt)
    sess = refresh_session_window(arc, t_now, dt)

    if not enabled:
        return {
            "can_play": False,
            "effective_playable_seconds": 0.0,
            "play_block_reason": "disabled",
            "play_block_message": "Video game rewards are turned off on the Parent page.",
            "limiting_factor": "disabled",
            "lockout": lk,
            "session": sess,
        }

    if override_active:
        return {
            "can_play": True,
            "effective_playable_seconds": round(avail, 1),
            "play_block_reason": "",
            "play_block_message": "",
            "limiting_factor": "override",
            "lockout": lk,
            "session": sess,
        }

    bank_min = int(round(avail // 60))
    if lk["active"]:
        return {
            "can_play": False,
            "effective_playable_seconds": 0.0,
            "play_block_reason": "bedtime_lockout",
            "play_block_message": (
                f"🌙 Quiet hours lockout ({lk['start_label']}–{lk['end_label']}). "
                f"Your {bank_min}m of earned game time stays safely saved for tomorrow!"
            ),
            "limiting_factor": "bedtime_lockout",
            "lockout": lk,
            "session": sess,
        }

    if sess["session_cap_reached"]:
        ref_txt = (
            f"refreshes at {lk['end_label']}"
            if sess["session_refresh_mode"] == "daily"
            else f"refreshes in {max(1, int(round(sess['seconds_until_refresh'] / 60)))}m"
        )
        return {
            "can_play": False,
            "effective_playable_seconds": 0.0,
            "play_block_reason": "session_cap",
            "play_block_message": (
                f"⏱ Max play cap ({sess['max_session_minutes']}m) reached — "
                f"your remaining {bank_min}m stays safely saved ({ref_txt})!"
            ),
            "limiting_factor": "session_cap",
            "lockout": lk,
            "session": sess,
        }

    if avail < 1.0:
        return {
            "can_play": False,
            "effective_playable_seconds": 0.0,
            "play_block_reason": "no_credits",
            "play_block_message": "",
            "limiting_factor": "no_credits",
            "lockout": lk,
            "session": sess,
        }

    eff = avail
    limiting = "credits"
    if sess["session_seconds_remaining"] is not None and sess["session_seconds_remaining"] < eff:
        eff = sess["session_seconds_remaining"]
        limiting = "session_cap"
    if lk["seconds_until_lockout"] is not None and lk["seconds_until_lockout"] < eff:
        eff = lk["seconds_until_lockout"]
        limiting = "bedtime_lockout"

    return {
        "can_play": eff >= 1.0,
        "effective_playable_seconds": round(max(0.0, eff), 1),
        "play_block_reason": "" if eff >= 1.0 else limiting,
        "play_block_message": "",
        "limiting_factor": limiting,
        "lockout": lk,
        "session": sess,
    }


def is_parent_override_active(arc: dict[str, Any], now: float | None = None) -> bool:
    """True when parent free-play override or Parent Setup window is active."""
    t_now = time.time() if now is None else now
    if t_now < _PARENT_SETUP_UNTIL:
        return True
    ov = float(arc.get("parent_override_until") or 0.0)
    return ov < 0 or ov > t_now


def ensure_arcade(rec: dict[str, Any]) -> dict[str, Any]:
    arc = rec.get("arcade")
    if not isinstance(arc, dict):
        arc = copy.deepcopy(DEFAULT_ARCADE)
        rec["arcade"] = arc
    else:
        # Migrate untouched v1.7.0 defaults (15m * 2 pts -> 15m) to the ADHD-friendly 1:2 default (15m * 1 pt -> 30m)
        if (
            not arc.get("rules_customized", False)
            and arc.get("minutes_per_point") == 15
            and arc.get("points_to_unlock") == 2
            and arc.get("reward_game_minutes") == 15
        ):
            arc["points_to_unlock"] = 1
            arc["reward_game_minutes"] = 30
        for k, v in DEFAULT_ARCADE.items():
            if k not in arc:
                arc[k] = copy.deepcopy(v)
    arc["minutes_per_point"] = max(5, min(60, int(arc.get("minutes_per_point") or 15)))
    arc["points_to_unlock"] = max(1, min(10, int(arc.get("points_to_unlock") or 1)))
    arc["reward_game_minutes"] = max(5, min(180, int(arc.get("reward_game_minutes") or 30)))
    arc["committed_work_seconds"] = max(0.0, float(arc.get("committed_work_seconds") or 0.0))
    arc["points_towards_unlock"] = max(0, int(arc.get("points_towards_unlock") or 0))
    arc["game_seconds_available"] = max(0.0, float(arc.get("game_seconds_available") or 0.0))
    arc["load_grace_minutes"] = max(0, min(5, int(arc.get("load_grace_minutes") if arc.get("load_grace_minutes") is not None else 3)))
    arc["max_session_minutes"] = max(0, min(360, int(arc.get("max_session_minutes") if arc.get("max_session_minutes") is not None else 90)))
    if str(arc.get("session_refresh_mode") or "daily") not in ("daily", "cooldown_2h", "cooldown_4h", "cooldown_6h"):
        arc["session_refresh_mode"] = "daily"
    arc["session_seconds_used"] = max(0.0, float(arc.get("session_seconds_used") or 0.0))
    arc["lockout_enabled"] = bool(arc.get("lockout_enabled", True))
    sh, sm = _parse_hhmm(arc.get("lockout_start"), (20, 0))
    eh, em = _parse_hhmm(arc.get("lockout_end"), (7, 0))
    arc["lockout_start"] = _fmt_hhmm(sh, sm)
    arc["lockout_end"] = _fmt_hhmm(eh, em)
    ov = float(arc.get("parent_override_until") or 0.0)
    if 0.0 < ov <= time.time():
        arc["parent_override_until"] = 0.0
    refresh_session_window(arc)
    _apply_thresholds(arc)
    return arc


def _active_record_and_arc(sandbox: bool = False) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if sandbox:
        return None, ensure_arcade({"arcade": _SANDBOX_ARCADE})
    rec = load_learner()
    return rec, ensure_arcade(rec)


def _persist(rec: dict[str, Any] | None, arc: dict[str, Any], sandbox: bool = False) -> None:
    if sandbox or rec is None:
        snap = copy.deepcopy(arc)
        _SANDBOX_ARCADE.clear()
        _SANDBOX_ARCADE.update(snap)
        return
    rec["arcade"] = arc
    save_learner(rec)


def _apply_thresholds(arc: dict[str, Any]) -> dict[str, Any]:
    """Converts accumulated `committed_work_seconds` -> Points -> Game Time."""
    sec_per_point = float(arc["minutes_per_point"] * 60)
    pts_needed = int(arc["points_to_unlock"])
    reward_min = int(arc["reward_game_minutes"])

    points_gained = 0
    while arc["committed_work_seconds"] + 1e-6 >= sec_per_point:
        arc["committed_work_seconds"] = max(0.0, arc["committed_work_seconds"] - sec_per_point)
        arc["points_towards_unlock"] += 1
        arc["lifetime_points_earned"] = int(arc.get("lifetime_points_earned") or 0) + 1
        points_gained += 1

    unlocked_minutes = 0
    while arc["points_towards_unlock"] >= pts_needed:
        arc["points_towards_unlock"] -= pts_needed
        arc["game_seconds_available"] += reward_min * 60.0
        unlocked_minutes += reward_min
        arc.setdefault("history", []).append(
            {
                "date": now_iso(),
                "kind": "earned",
                "minutes": reward_min,
                "writing_minutes": pts_needed * int(arc["minutes_per_point"]),
            }
        )
        arc["history"] = arc["history"][-40:]

    return {"points_gained": points_gained, "unlocked_minutes": unlocked_minutes}


def client_status(rec: dict[str, Any] | None = None, *, sandbox: bool = False, pending_seconds: float = 0.0) -> dict[str, Any]:
    fod_ok = is_fod_installed()
    java_flavor = minecraft_java_flavor()
    java_ok = bool(java_flavor)
    bedrock_ok = is_minecraft_bedrock_installed()
    mc_ok = java_ok or bedrock_ok
    mc_flavor = java_flavor or ("bedrock" if bedrock_ok else "")
    plat = "windows" if _is_win() else ("mac" if sys.platform == "darwin" else "chromebook")
    installed = fod_ok or mc_ok
    if not installed:
        arc_min = ensure_arcade(rec if rec is not None else load_learner())
        return {
            "installed": False,
            "platform": plat,
            "fod_installed": False,
            "minecraft_installed": False,
            "minecraft_java_installed": False,
            "minecraft_bedrock_installed": False,
            "minecraft_flavor": "",
            "enabled": False,
            "visible": False,
            "has_parent_password": True,
            "using_default_parent_password": not has_custom_parent_password(arc_min),
        }

    if sandbox:
        arc = ensure_arcade({"arcade": _SANDBOX_ARCADE})
    else:
        if rec is None:
            rec = load_learner()
        arc = ensure_arcade(rec)

    now = time.time()
    enabled = bool(arc.get("enabled", True))
    mpp = int(arc["minutes_per_point"])
    ptu = int(arc["points_to_unlock"])
    rgm = int(arc["reward_game_minutes"])
    chunk_sec = mpp * 60
    committed = round(float(arc["committed_work_seconds"]), 1)
    avail_sec = round(float(arc["game_seconds_available"]), 1)
    pts = int(arc["points_towards_unlock"])
    total_target_min = mpp * ptu
    total_done_sec = pts * chunk_sec + committed
    ratio = rgm / max(1, total_target_min)
    bucket_sec = rgm * 60
    earned_towards_bucket_sec = round(min(float(bucket_sec), total_done_sec * ratio), 1)
    total_earned_game_sec = round(avail_sec + earned_towards_bucket_sec, 1)
    buckets_ready = int(avail_sec // bucket_sec) if bucket_sec > 0 else 0
    sec_to_next_bucket = round(max(0.0, float(bucket_sec) - earned_towards_bucket_sec), 1)

    ov_raw = float(arc.get("parent_override_until") or 0.0)
    override_active = is_parent_override_active(arc, now)
    if ov_raw < 0:
        ov_rem_sec: float = -1.0
    elif ov_raw > now:
        ov_rem_sec = round(ov_raw - now, 1)
    elif now < _PARENT_SETUP_UNTIL:
        ov_rem_sec = round(_PARENT_SETUP_UNTIL - now, 1)
    else:
        ov_rem_sec = 0.0

    mc_proc = (
        minecraft_process_state()
        if mc_ok
        else {"launcher": False, "java_running": False, "bedrock_running": False, "game_jvm": False, "any": False}
    )
    mc_inst = list_minecraft_instances() if java_flavor == "prism" else {"instances": [], "selected": "", "default_id": ""}
    limits = compute_play_limits(arc, now_ts=now)
    lk = limits["lockout"]
    sess = limits["session"]
    mc_grace_rem = round(max(0.0, _MC_GRACE_UNTIL - now), 1) if mc_proc["any"] else 0.0
    java_label = "Prism Launcher" if java_flavor == "prism" else ("Minecraft Launcher" if java_flavor == "official" else "Minecraft Java")
    if java_ok and bedrock_ok:
        mc_label = f"Bedrock & Java ({java_label})"
    elif bedrock_ok:
        mc_label = "Minecraft Bedrock"
    else:
        mc_label = java_label

    return {
        "installed": True,
        "platform": plat,
        "fod_installed": fod_ok,
        "minecraft_installed": mc_ok,
        "minecraft_java_installed": java_ok,
        "minecraft_bedrock_installed": bedrock_ok,
        "minecraft_flavor": mc_flavor,
        "minecraft_java_flavor": java_flavor,
        "minecraft_label": mc_label,
        "minecraft_java_label": java_label,
        "enabled": enabled,
        "visible": enabled,
        "fod_port": FOD_PORT,
        "fod_dir": str(fod_install_dir()) if fod_ok else "",
        "minutes_per_point": mpp,
        "points_to_unlock": ptu,
        "total_work_minutes_needed": total_target_min,
        "reward_game_minutes": rgm,
        "bucket_minutes": rgm,
        "bucket_seconds": bucket_sec,
        "earned_towards_bucket_seconds": earned_towards_bucket_sec,
        "total_earned_game_seconds": total_earned_game_sec,
        "buckets_ready": buckets_ready,
        "seconds_to_next_bucket": sec_to_next_bucket,
        "work_to_game_ratio": round(ratio, 2),
        "lock_standalone": bool(arc.get("lock_standalone", False)),
        "gate_minecraft": bool(arc.get("gate_minecraft", True)),
        "gate_bedrock": bool(arc.get("gate_bedrock", True)),
        "parent_override_active": override_active,
        "parent_override_until": ov_raw,
        "parent_override_remaining_seconds": ov_rem_sec,
        "has_parent_password": True,
        "using_default_parent_password": not has_custom_parent_password(arc),
        "minecraft_instance": str(arc.get("minecraft_instance") or ""),
        "minecraft_instances": mc_inst["instances"],
        "minecraft_default_instance": mc_inst["default_id"],
        "minecraft_running": mc_proc["any"],
        "minecraft_java_running": mc_proc.get("java_running", False) or mc_proc.get("launcher", False),
        "minecraft_bedrock_running": mc_proc.get("bedrock_running", False),
        "minecraft_jvm_running": mc_proc["game_jvm"],
        "parent_setup_active": now < _PARENT_SETUP_UNTIL,
        "points": pts,
        "committed_work_seconds": committed,
        "pending_effort_seconds": round(max(0.0, pending_seconds), 1),
        "chunk_target_seconds": chunk_sec,
        "total_progress_seconds": round(total_done_sec, 1),
        "total_target_seconds": total_target_min * 60,
        "game_seconds_available": avail_sec,
        "effective_playable_seconds": limits["effective_playable_seconds"],
        "can_play": limits["can_play"],
        "play_block_reason": limits["play_block_reason"],
        "play_block_message": limits["play_block_message"],
        "limiting_factor": limits["limiting_factor"],
        "load_grace_minutes": int(arc.get("load_grace_minutes", 3)),
        "loading_grace_remaining_seconds": mc_grace_rem,
        "max_session_minutes": sess["max_session_minutes"],
        "session_refresh_mode": sess["session_refresh_mode"],
        "session_seconds_used": sess["session_seconds_used"],
        "session_seconds_remaining": sess["session_seconds_remaining"],
        "session_cap_reached": sess["session_cap_reached"],
        "seconds_until_refresh": sess["seconds_until_refresh"],
        "lockout_enabled": lk["enabled"],
        "lockout_active": lk["active"],
        "lockout_start": lk["start"],
        "lockout_end": lk["end"],
        "lockout_start_label": lk["start_label"],
        "lockout_end_label": lk["end_label"],
        "seconds_until_lockout": lk["seconds_until_lockout"],
        "seconds_until_unlock": lk["seconds_until_unlock"],
        "lifetime_work_minutes": round(float(arc.get("lifetime_work_seconds") or 0.0) / 60.0, 1),
        "lifetime_points_earned": int(arc.get("lifetime_points_earned") or 0),
        "lifetime_sentences_verified": int(arc.get("lifetime_sentences_verified") or 0),
        "lifetime_game_minutes_played": round(float(arc.get("lifetime_game_seconds_played") or 0.0) / 60.0, 1),
        "history": list(reversed((arc.get("history") or [])[-15:])),
    }


DEFAULT_PARENT_PASSWORD = "password"


class ParentAuthError(PermissionError):
    """Raised when a privileged parent override/time action is missing or fails password verification."""


def _hash_parent_password(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        120_000,
    ).hex()


def has_custom_parent_password(arc: dict[str, Any] | None) -> bool:
    if not isinstance(arc, dict):
        return False
    return bool(str(arc.get("parent_pin_hash") or "").strip() and str(arc.get("parent_pin_salt") or "").strip())


def has_parent_password(arc: dict[str, Any] | None) -> bool:
    # Always protected: defaults to "password" until changed by the parent.
    return True


def verify_parent_password(arc: dict[str, Any] | None, password: str | None) -> bool:
    pw = (password or "").strip()
    if not pw:
        return False
    if not has_custom_parent_password(arc):
        return hmac.compare_digest(pw, DEFAULT_PARENT_PASSWORD)
    try:
        expected = str(arc["parent_pin_hash"])
        computed = _hash_parent_password(pw, str(arc["parent_pin_salt"]))
        return hmac.compare_digest(expected, computed)
    except Exception:
        return False


def require_parent_password(password: str | None, *, rec: dict[str, Any] | None = None) -> None:
    r = rec if rec is not None else load_learner()
    arc = ensure_arcade(r)
    if not (password or "").strip():
        raise ParentAuthError("Parent password required.")
    if not verify_parent_password(arc, password):
        raise ParentAuthError("Incorrect parent password.")


def set_parent_password(new_password: str, current_password: str = "") -> dict[str, Any]:
    """Updates the salted parent override password (always requires current password; default is 'password')."""
    pw_new = (new_password or "").strip()
    if len(pw_new) < 4:
        raise ValueError("Parent password must be at least 4 characters.")
    with _STATE_LOCK:
        rec = load_learner()
        arc = ensure_arcade(rec)
        if not verify_parent_password(arc, current_password):
            raise ParentAuthError("Current parent password is incorrect.")
        salt_hex = secrets.token_hex(16)
        arc["parent_pin_salt"] = salt_hex
        arc["parent_pin_hash"] = _hash_parent_password(pw_new, salt_hex)
        arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_password_updated", "minutes": 0})
        arc["history"] = arc["history"][-40:]
        save_learner(rec)
        return {
            "ok": True,
            "has_parent_password": True,
            "using_default_parent_password": False,
            "arcade": client_status(rec),
        }


def update_parent_settings(
    *,
    enabled: bool | None = None,
    minutes_per_point: int | None = None,
    points_to_unlock: int | None = None,
    reward_game_minutes: int | None = None,
    lock_standalone: bool | None = None,
    gate_minecraft: bool | None = None,
    gate_bedrock: bool | None = None,
    override_mode: str | None = None,
    minecraft_instance: str | None = None,
    grant_minutes: float | None = None,
    grant_reason: str | None = None,
    reset_bank: bool = False,
    load_grace_minutes: int | None = None,
    max_session_minutes: int | None = None,
    session_refresh_mode: str | None = None,
    refresh_session_now: bool = False,
    lockout_enabled: bool | None = None,
    lockout_start: str | None = None,
    lockout_end: str | None = None,
    parent_password: str | None = None,
    parent_authenticated: bool = False,
) -> dict[str, Any]:
    global _PARENT_SETUP_UNTIL
    with _STATE_LOCK:
        rec = load_learner()
        arc = ensure_arcade(rec)
        if not parent_authenticated:
            require_parent_password(parent_password, rec=rec)
        if enabled is not None:
            arc["enabled"] = bool(enabled)
        if load_grace_minutes is not None:
            arc["load_grace_minutes"] = max(0, min(5, int(load_grace_minutes)))
        if max_session_minutes is not None:
            arc["max_session_minutes"] = max(0, min(360, int(max_session_minutes)))
        if session_refresh_mode is not None:
            m_clean = str(session_refresh_mode).strip().lower()
            if m_clean in ("daily", "cooldown_2h", "cooldown_4h", "cooldown_6h"):
                arc["session_refresh_mode"] = m_clean
        if refresh_session_now:
            arc["session_seconds_used"] = 0.0
            arc["session_last_play_ts"] = 0.0
            arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_refresh_cap", "minutes": 0})
        if lockout_enabled is not None:
            arc["lockout_enabled"] = bool(lockout_enabled)
        if lockout_start is not None:
            sh, sm = _parse_hhmm(lockout_start, (20, 0))
            arc["lockout_start"] = _fmt_hhmm(sh, sm)
        if lockout_end is not None:
            eh, em = _parse_hhmm(lockout_end, (7, 0))
            arc["lockout_end"] = _fmt_hhmm(eh, em)
        if minutes_per_point is not None:
            arc["minutes_per_point"] = max(5, min(60, int(minutes_per_point)))
            arc["rules_customized"] = True
        if points_to_unlock is not None:
            arc["points_to_unlock"] = max(1, min(10, int(points_to_unlock)))
            arc["rules_customized"] = True
        if reward_game_minutes is not None:
            arc["reward_game_minutes"] = max(5, min(180, int(reward_game_minutes)))
            arc["rules_customized"] = True
        if lock_standalone is not None:
            arc["lock_standalone"] = bool(lock_standalone)
        sync_needed = False
        if gate_minecraft is not None:
            arc["gate_minecraft"] = bool(gate_minecraft)
            sync_needed = True
        if gate_bedrock is not None:
            arc["gate_bedrock"] = bool(gate_bedrock)
            sync_needed = True
        if sync_needed:
            sync_minecraft_desktop_gate(bool(arc.get("gate_minecraft", True)), bool(arc.get("gate_bedrock", True)))
        if minecraft_instance is not None:
            arc["minecraft_instance"] = minecraft_instance.strip()

        if override_mode is not None:
            mode = override_mode.strip().lower()
            now = time.time()
            if mode in ("off", "none", "0"):
                arc["parent_override_until"] = 0.0
                _PARENT_SETUP_UNTIL = 0.0
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override_off", "minutes": 0})
                if float(arc.get("game_seconds_available") or 0.0) <= 0.5 and is_minecraft_installed():
                    stop_minecraft(
                        close_bedrock=bool(arc.get("gate_bedrock", True)),
                        close_java=bool(arc.get("gate_minecraft", True)),
                    )
            elif mode == "30m":
                arc["parent_override_until"] = now + 1800.0
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override", "minutes": 30})
            elif mode == "60m":
                arc["parent_override_until"] = now + 3600.0
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override", "minutes": 60})
            elif mode == "120m":
                arc["parent_override_until"] = now + 7200.0
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override", "minutes": 120})
            elif mode == "tonight":
                eod = datetime.datetime.now().replace(hour=23, minute=59, second=59, microsecond=0).timestamp()
                arc["parent_override_until"] = max(now + 3600.0, eod)
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override", "minutes": round((arc["parent_override_until"] - now) / 60)})
            elif mode == "indefinite":
                arc["parent_override_until"] = -1.0
                arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_override_indefinite", "minutes": 0})

        if grant_minutes is not None and abs(float(grant_minutes)) >= 0.1:
            delta_m = max(-240.0, min(240.0, float(grant_minutes)))
            arc["game_seconds_available"] = max(0.0, float(arc.get("game_seconds_available") or 0.0) + delta_m * 60.0)
            entry: dict[str, Any] = {
                "date": now_iso(),
                "kind": "parent_bonus" if delta_m > 0 else "parent_deduct",
                "minutes": round(abs(delta_m), 1),
            }
            reason_clean = (grant_reason or "").strip()[:80]
            if reason_clean:
                entry["reason"] = reason_clean
            arc.setdefault("history", []).append(entry)
            if arc["game_seconds_available"] <= 0.5 and is_minecraft_installed() and not is_parent_override_active(arc):
                stop_minecraft(
                    close_bedrock=bool(arc.get("gate_bedrock", True)),
                    close_java=bool(arc.get("gate_minecraft", True)),
                )
        if reset_bank:
            arc["game_seconds_available"] = 0.0
            arc.setdefault("history", []).append({"date": now_iso(), "kind": "parent_reset", "minutes": 0})
            if is_minecraft_installed() and not is_parent_override_active(arc):
                stop_minecraft(
                    close_bedrock=bool(arc.get("gate_bedrock", True)),
                    close_java=bool(arc.get("gate_minecraft", True)),
                )
        arc["history"] = (arc.get("history") or [])[-40:]
        _apply_thresholds(arc)
        save_learner(rec)
        return client_status(rec)


def consume_game_seconds(
    elapsed_seconds: float,
    *,
    sandbox: bool = False,
    source: str = "fod",
    now_ts: float | None = None,
    now_dt: datetime.datetime | None = None,
) -> dict[str, Any]:
    """Deducts active gameplay time and enforces credits, max-session cap, and bedtime lockout."""
    use_s = max(0.0, min(12.0, float(elapsed_seconds)))
    t_now = time.time() if now_ts is None else now_ts
    dt = now_dt or datetime.datetime.fromtimestamp(t_now)
    with _STATE_LOCK:
        rec, arc = _active_record_and_arc(sandbox=sandbox)
        if is_parent_override_active(arc, t_now):
            st = client_status(rec, sandbox=sandbox)
            st["expired"] = False
            st["stop_reason"] = ""
            return st

        limits_before = compute_play_limits(arc, now_ts=t_now, now_dt=dt)
        if not limits_before["can_play"]:
            st = client_status(rec, sandbox=sandbox)
            st["expired"] = True
            st["stop_reason"] = limits_before["play_block_reason"] or "no_credits"
            return st

        before_bank = float(arc["game_seconds_available"])
        eff_before = float(limits_before["effective_playable_seconds"])
        actual = min(before_bank, eff_before, use_s)
        arc["game_seconds_available"] = max(0.0, before_bank - actual)
        arc["lifetime_game_seconds_played"] = float(arc.get("lifetime_game_seconds_played") or 0.0) + actual
        arc["session_seconds_used"] = float(arc.get("session_seconds_used") or 0.0) + actual
        arc["session_last_play_ts"] = t_now

        limits_after = compute_play_limits(arc, now_ts=t_now, now_dt=dt)
        stop_reason = ""
        if not limits_after["can_play"] or limits_after["effective_playable_seconds"] < 1.0:
            stop_reason = limits_after["play_block_reason"] or limits_after["limiting_factor"] or "no_credits"
            hist_kind = (
                f"bedtime_{source}"
                if stop_reason == "bedtime_lockout"
                else (f"cap_{source}" if stop_reason == "session_cap" else f"finished_{source}")
            )
            arc.setdefault("history", []).append({"date": now_iso(), "kind": hist_kind, "minutes": 0})
            arc["history"] = arc["history"][-40:]

        _persist(rec, arc, sandbox=sandbox)
        st = client_status(rec, sandbox=sandbox)
        st["expired"] = bool(stop_reason)
        st["stop_reason"] = stop_reason
        return st


# ------------------------------------------------------------------ Background Minecraft Watchdog


def _minecraft_watchdog_loop() -> None:
    global _MC_WARNED_ONE_MIN, _PARENT_SETUP_UNTIL, _MC_GRACE_UNTIL, _MC_LAST_SESSION_END_AT
    last_tick = time.time()
    was_running = False
    was_game_window = False

    while True:
        time.sleep(3.0)
        now = time.time()
        dt = min(6.0, max(0.0, now - last_tick))
        last_tick = now

        if not is_minecraft_installed():
            continue

        proc = minecraft_process_state()
        if not proc["any"]:
            if was_running:
                if now < _PARENT_SETUP_UNTIL:
                    # Parent closed launcher/game after setup — re-arm normal gating immediately!
                    _PARENT_SETUP_UNTIL = 0.0
                if was_game_window:
                    _MC_LAST_SESSION_END_AT = now
            was_running = False
            was_game_window = False
            _MC_GRACE_UNTIL = 0.0
            _MC_WARNED_ONE_MIN = False
            continue

        with _STATE_LOCK:
            rec = load_learner()
            arc = ensure_arcade(rec)
            if is_parent_override_active(arc, now):
                was_running = True
                continue

            gate_java = bool(arc.get("gate_minecraft", True))
            gate_bed = bool(arc.get("gate_bedrock", True))
            bed_active = bool(proc.get("bedrock_running")) and gate_bed
            java_game_active = bool(proc.get("java_running")) and gate_java
            java_any_active = bool(proc.get("java_running") or proc.get("launcher")) and gate_java

            if not bed_active and not java_any_active:
                continue

            active_game_window = bed_active or java_game_active
            if active_game_window and not was_game_window:
                # Game window just opened (via Tutor or Desktop shortcut) -> arm full 2–3 min loading grace!
                _arm_minecraft_load_grace(now, arc)
            was_running = True
            was_game_window = was_game_window or active_game_window

            limits = compute_play_limits(arc, now_ts=now)
            if not limits["can_play"]:
                reason = limits["play_block_reason"]
                if reason == "bedtime_lockout":
                    _desktop_notify(
                        "🌙 Quiet Hours Lockout!",
                        limits["play_block_message"],
                        urgent=True,
                    )
                elif reason == "session_cap":
                    _desktop_notify(
                        "⏱ Max Play Cap Reached!",
                        limits["play_block_message"],
                        urgent=True,
                    )
                elif reason != "disabled":
                    _desktop_notify(
                        "Minecraft Time Finished!",
                        "Open Gemini Tutor and do some solid writing to earn your next Minecraft session.",
                        urgent=True,
                    )
                stop_minecraft(close_bedrock=bed_active, close_java=java_any_active)
                continue

            # Never deduct credits while only the Java launcher is downloading/open OR during the loading grace!
            if not active_game_window:
                continue
            if now < _MC_GRACE_UNTIL:
                continue

            avail = float(arc.get("game_seconds_available") or 0.0)
            eff = float(limits["effective_playable_seconds"])
            actual = min(avail, eff, dt)
            avail = max(0.0, avail - actual)
            arc["game_seconds_available"] = avail
            arc["lifetime_game_seconds_played"] = float(arc.get("lifetime_game_seconds_played") or 0.0) + actual
            arc["session_seconds_used"] = float(arc.get("session_seconds_used") or 0.0) + actual
            arc["session_last_play_ts"] = now

            limits_after = compute_play_limits(arc, now_ts=now)
            eff_after = float(limits_after["effective_playable_seconds"])
            lim_factor = limits_after["limiting_factor"]

            if 0.5 < eff_after <= 60.0 and not _MC_WARNED_ONE_MIN:
                _MC_WARNED_ONE_MIN = True
                if lim_factor == "bedtime_lockout":
                    _desktop_notify(
                        f"🌙 1 Minute Until {limits_after['lockout']['start_label']} Bedtime Lockout!",
                        "Press Esc → Save & Quit now — your remaining Minecraft credits stay safely banked!",
                        urgent=True,
                    )
                elif lim_factor == "session_cap":
                    _desktop_notify(
                        "⏱ 1 Minute Left in Play Session Cap!",
                        "Press Esc → Save & Quit now — your extra banked credits stay safely saved!",
                        urgent=True,
                    )
                else:
                    _desktop_notify(
                        "⏱ 1 Minute of Minecraft Left!",
                        "Press Esc → Save & Quit now so your world is safely saved!",
                        urgent=True,
                    )

            if not limits_after["can_play"] or eff_after <= 0.5:
                stop_why = limits_after["play_block_reason"] or lim_factor
                kind_base = "minecraft_bedrock" if bed_active and not java_any_active else "minecraft"
                if stop_why == "bedtime_lockout":
                    hist_k = f"bedtime_{kind_base}"
                    title = "🌙 Bedtime Lockout Started!"
                    body = limits_after["play_block_message"] or "Quiet hours started — your remaining credits stay safely banked!"
                elif stop_why == "session_cap":
                    hist_k = f"cap_{kind_base}"
                    title = "⏱ Play Session Cap Reached!"
                    body = limits_after["play_block_message"] or "Great playing! Your extra credits stay safely banked until refresh."
                else:
                    arc["game_seconds_available"] = 0.0
                    hist_k = f"finished_{kind_base}"
                    title = "⛏️ Minecraft Time Is Up!"
                    body = "Great playing! Head back to Gemini Tutor to earn more gaming time."
                arc.setdefault("history", []).append({"date": now_iso(), "kind": hist_k, "minutes": 0})
                arc["history"] = arc["history"][-40:]
                save_learner(rec)
                _desktop_notify(title, body, urgent=True)
                stop_minecraft(close_bedrock=bed_active, close_java=java_any_active)
                continue

            save_learner(rec)


def start_background_watchdog() -> None:
    """Starts the singleton daemon watchdog for Minecraft (Bedrock & Java) time-enforcement."""
    global _WATCHDOG_STARTED
    if _WATCHDOG_STARTED:
        return
    _WATCHDOG_STARTED = True
    try:
        if is_minecraft_installed():
            rec = load_learner()
            arc = ensure_arcade(rec)
            sync_minecraft_desktop_gate(bool(arc.get("gate_minecraft", True)), bool(arc.get("gate_bedrock", True)))
    except Exception:
        pass
    t = threading.Thread(target=_minecraft_watchdog_loop, name="minecraft-watchdog", daemon=True)
    t.start()


# ------------------------------------------------------------------ Local Fists of Doom Server Supervisor


def _is_fod_server_up() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{FOD_PORT}/api/version", timeout=1.0) as r:
            if r.status != 200:
                return False
            d = json.loads(r.read().decode("utf-8"))
            return d.get("app") == "fists-of-doom"
    except Exception:
        return False


def ensure_fod_running() -> bool:
    """Ensures the local Fists of Doom server is listening on FOD_PORT without opening a separate window."""
    if not is_fod_installed():
        return False
    if _is_fod_server_up():
        return True

    d = fod_install_dir()
    if os.name == "nt":
        candidates = [
            d / ".venv" / "Scripts" / "pythonw.exe",
            d / ".venv" / "Scripts" / "python.exe",
            Path(sys.executable),
        ]
    else:
        candidates = [
            d / ".venv" / "bin" / "python",
            Path(sys.executable),
        ]
    py = next((str(p) for p in candidates if p.exists()), sys.executable)
    env = dict(os.environ)
    env["PORT"] = str(FOD_PORT)

    launch_script = d / "launch.py"
    cmd = [py, str(launch_script), "--supervise"] if launch_script.is_file() else [py, str(d / "server_multiplayer.py")]

    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(cmd, cwd=str(d), env=env, creationflags=flags)
    else:
        subprocess.Popen(
            cmd,
            cwd=str(d),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    for _ in range(40):
        if _is_fod_server_up():
            return True
        time.sleep(0.25)
    return _is_fod_server_up()


# ------------------------------------------------------------------ Per-Session Quality Gate


def _norm_sentence(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", (text or "").lower())).strip()


class SessionArcadeTracker:
    """Tracks bounded, quality-verified active writing time within one TutorSession."""

    def __init__(self, *, sandbox: bool = False):
        self.sandbox = sandbox
        self.prompt_ts = time.time()
        self.pending_effort_seconds = 0.0
        self.oral_buffer_seconds = 0.0
        self.seen_sentences: set[str] = set()
        self.last_studied_count = 0
        self.last_intake_score = 0

    def reset_prompt_clock(self) -> None:
        self.prompt_ts = time.time()

    def _consume_turn_window(self, cap: float = MAX_TURN_ACTIVE_SECONDS) -> float:
        now = time.time()
        dt = max(0.0, now - self.prompt_ts)
        self.prompt_ts = now
        if dt < 1.2:
            return 1.2
        return min(dt, cap)

    def _reward_game_names(self) -> str:
        games = []
        if is_fod_installed():
            games.append("Fists of Doom")
        if is_minecraft_installed():
            games.append("Minecraft")
        return " or ".join(games) if games else "video game"

    def record_turn(
        self,
        *,
        how: str,
        raw_text: str,
        plan: dict[str, Any],
        ctrl: Any,
    ) -> dict[str, Any] | None:
        """Evaluates one student turn. Commits active seconds ONLY on verified high-quality work."""
        if not is_any_game_installed():
            self.reset_prompt_clock()
            return None

        with _STATE_LOCK:
            rec, arc = _active_record_and_arc(sandbox=self.sandbox)
            if not arc.get("enabled", True):
                self.reset_prompt_clock()
                return None

        turn_sec = self._consume_turn_window()
        kind = str(plan.get("kind") or "")
        words = re.findall(r"[A-Za-z']+", raw_text or "")
        word_count = len(words)

        # 1. Disengagement / pushback / off-task / avoidance -> 0 credit!
        if kind in ("DISENGAGED", "PUSHBACK", "OFF_TASK", "META_CHAT") or getattr(ctrl, "avoidance_streak", 0) >= 2:
            if getattr(ctrl, "avoidance_streak", 0) >= 2:
                self.pending_effort_seconds = max(0.0, self.pending_effort_seconds * 0.5)
            return None

        # 2. Check if a Cover-Copy-Compare spelling word retrieval just succeeded
        studied_now = len(getattr(ctrl, "studied_words_today", []) or [])
        word_retrieved = studied_now > self.last_studied_count
        self.last_studied_count = studied_now

        # 3. Check if a verified complete sentence / Story Spine beat / Codex inference locked in!
        verified_text = ""
        if kind == "COMPLETE_SENTENCE":
            verified_text = str(plan.get("full_paragraph") or plan.get("repaired_text") or raw_text or "").strip()
        elif plan.get("spine_draw"):
            verified_text = str((plan["spine_draw"] or {}).get("text") or raw_text or "").strip()
        elif plan.get("codex_sketch"):
            verified_text = str(raw_text or "").strip()

        is_verified_sentence = False
        if verified_text:
            norm = _norm_sentence(verified_text)
            v_words = re.findall(r"[A-Za-z']+", verified_text)
            if len(v_words) >= 3 and norm and norm not in self.seen_sentences:
                self.seen_sentences.add(norm)
                is_verified_sentence = True

        if is_verified_sentence or word_retrieved:
            commit_sec = turn_sec + self.pending_effort_seconds + self.oral_buffer_seconds
            self.pending_effort_seconds = 0.0
            self.oral_buffer_seconds = 0.0
            return self._commit_seconds(commit_sec, verified_sentence=is_verified_sentence)

        # 4. Productive oral story logic construction (`ORAL_STORY_INTAKE`) — buffered ONLY until Panel 1 is written!
        proj = getattr(ctrl, "project", None) or {}
        if proj.get("stage") in ("oral_intake", "verbal_jam"):
            intake = proj.get("oral_intake") or {}
            pillars = [bool(intake.get(k)) for k in ("who_problem", "why_worse", "big_obstacle", "earned_ending")]
            score_now = sum(1 for x in pillars if x)
            if score_now > self.last_intake_score and word_count >= 4:
                self.oral_buffer_seconds = min(MAX_ORAL_BUFFER_SECONDS, self.oral_buffer_seconds + min(turn_sec, 45.0))
            self.last_intake_score = score_now
            return None

        # 5. Genuine drafting / spelling-fix / grammar-revision / handwriting effort toward a real sentence:
        is_productive_revision = (
            (how in ("typed", "handwritten") and word_count >= 3)
            or (how == "tap" and getattr(ctrl, "pending_sentence", ""))
            or (how == "voice_clip" and getattr(ctrl, "pending_sentence", ""))
        )
        if is_productive_revision:
            self.pending_effort_seconds = min(MAX_PENDING_EFFORT_SECONDS, self.pending_effort_seconds + turn_sec)
            return {
                "milestone": "progress",
                "arcade": client_status(sandbox=self.sandbox, pending_seconds=self.pending_effort_seconds),
            }

        return None

    def record_verified_lettering(self, text: str) -> dict[str, Any] | None:
        """Credits verified multi-word comic dialogue/caption lettering (>= 4 words, non-duplicate)."""
        if not is_any_game_installed():
            return None
        with _STATE_LOCK:
            _, arc = _active_record_and_arc(sandbox=self.sandbox)
            if not arc.get("enabled", True):
                return None
        words = re.findall(r"[A-Za-z']+", text or "")
        norm = _norm_sentence(text)
        if len(words) < 4 or not norm or norm in self.seen_sentences:
            return None
        self.seen_sentences.add(norm)
        turn_sec = self._consume_turn_window(cap=35.0)
        return self._commit_seconds(turn_sec, verified_sentence=True)

    def record_art_approved(self) -> None:
        self.reset_prompt_clock()

    def _commit_seconds(self, seconds: float, *, verified_sentence: bool) -> dict[str, Any]:
        game_label = self._reward_game_names()
        with _STATE_LOCK:
            rec, arc = _active_record_and_arc(sandbox=self.sandbox)
            add_s = max(0.0, float(seconds))
            arc["committed_work_seconds"] = float(arc.get("committed_work_seconds") or 0.0) + add_s
            arc["lifetime_work_seconds"] = float(arc.get("lifetime_work_seconds") or 0.0) + add_s
            if verified_sentence:
                arc["lifetime_sentences_verified"] = int(arc.get("lifetime_sentences_verified") or 0) + 1

            res = _apply_thresholds(arc)
            _persist(rec, arc, sandbox=self.sandbox)
            status = client_status(rec, sandbox=self.sandbox, pending_seconds=self.pending_effort_seconds)

        if res["unlocked_minutes"] > 0:
            mins = res["unlocked_minutes"]
            return {
                "milestone": "unlocked",
                "unlocked_minutes": mins,
                "points_gained": res["points_gained"],
                "message": f"⛏️ {mins}-MIN BUCKET UNLOCKED! +{mins} min of {game_label} ready to play!",
                "tutor_note": (
                    f" [GAME REWARD UNLOCKED: He just completed {status['total_work_minutes_needed']} minutes of solid, "
                    f"high-quality writing and unlocked a full {mins}-minute {game_label} bucket! Briefly acknowledge it in "
                    f"1 short clause and let him know he can click Play {game_label} at the top whenever he's ready or keep writing.]"
                ),
                "arcade": status,
            }
        earned_now = float(status.get("earned_towards_bucket_seconds") or 0.0)
        bucket_m = int(status.get("bucket_minutes") or status.get("reward_game_minutes") or 30)
        e_min, e_sec = divmod(int(round(earned_now)), 60)
        if res["points_gained"] > 0:
            return {
                "milestone": "point",
                "unlocked_minutes": 0,
                "points_gained": res["points_gained"],
                "message": (
                    f"⛏️ {e_min}:{e_sec:02d} / {bucket_m}m earned toward {game_label}! "
                    f"(Unlocks in {bucket_m}-min buckets)"
                ),
                "tutor_note": "",
                "arcade": status,
            }
        return {
            "milestone": "progress",
            "unlocked_minutes": 0,
            "points_gained": 0,
            "message": "",
            "tutor_note": "",
            "arcade": status,
        }


def record_skill_game_credit(
    *,
    active_seconds: float,
    accuracy: int,
    items_completed: int,
    production_passed: bool = False,
    game_title: str = "Skill Arcade",
    sandbox: bool = False,
) -> dict[str, Any]:
    """Credits bounded, accuracy-gated Skill Arcade effort into the student's 1:2 game-time bank."""
    if not is_any_game_installed():
        return {"credited_seconds": 0.0, "unlocked_minutes": 0, "points_gained": 0, "visible": False, "message": ""}

    with _STATE_LOCK:
        rec, arc = _active_record_and_arc(sandbox=sandbox)
        if not arc.get("enabled", True):
            return {"credited_seconds": 0.0, "unlocked_minutes": 0, "points_gained": 0, "visible": False, "message": ""}

        # Anti-spam / anti-guessing gate: require real engagement & >= 65% accuracy
        if accuracy < 65 or items_completed < 2 or active_seconds < 12.0:
            return {
                "credited_seconds": 0.0,
                "unlocked_minutes": 0,
                "points_gained": 0,
                "visible": True,
                "message": "Aim for 65%+ accuracy to bank time toward your game reward!",
            }

        bounded = min(180.0, max(12.0, float(active_seconds)))
        mult = 1.0 if (accuracy >= 85 or (production_passed and accuracy >= 75)) else 0.75
        credit_s = round(bounded * mult, 1)

        arc["committed_work_seconds"] = float(arc.get("committed_work_seconds") or 0.0) + credit_s
        arc["lifetime_work_seconds"] = float(arc.get("lifetime_work_seconds") or 0.0) + credit_s
        if production_passed:
            arc["lifetime_sentences_verified"] = int(arc.get("lifetime_sentences_verified") or 0) + 1

        res = _apply_thresholds(arc)
        _persist(rec, arc, sandbox=sandbox)
        status = client_status(rec, sandbox=sandbox)

    games = []
    if is_minecraft_installed():
        games.append("Minecraft")
    if is_fod_installed():
        games.append("Fists of Doom")
    game_label = " / ".join(games) if games else "video games"

    ratio = float(status.get("work_to_game_ratio") or 2.0)
    earned_game_s = round(credit_s * ratio, 1)
    earned_game_m = round(earned_game_s / 60.0, 1)
    bucket_m = int(status.get("bucket_minutes") or status.get("reward_game_minutes") or 30)
    bucket_now_s = int(round(float(status.get("earned_towards_bucket_seconds") or 0.0)))
    b_min, b_sec = divmod(bucket_now_s, 60)

    if res["unlocked_minutes"] > 0:
        msg = (
            f"⛏️ {res['unlocked_minutes']}-MIN BUCKET UNLOCKED! "
            f"+{earned_game_m}m earned from {game_title} — ready to play {game_label}!"
        )
    else:
        msg = (
            f"⛏️ +{earned_game_m}m earned toward {game_label}! "
            f"({b_min}:{b_sec:02d} / {bucket_m}m — plays in {bucket_m}m buckets)"
        )

    return {
        "credited_seconds": credit_s,
        "earned_game_seconds": earned_game_s,
        "unlocked_minutes": int(res["unlocked_minutes"]),
        "points_gained": int(res["points_gained"]),
        "visible": True,
        "message": msg,
        "arcade": status,
    }
