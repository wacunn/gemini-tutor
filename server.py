"""Gemini tutor server.  Run:  ./run.sh   then open http://localhost:8787"""

from __future__ import annotations

import asyncio
import html
import json
import re
import secrets
import time
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tutor.config import ROOT, VOICES, api_key, ensure_dirs, save_api_key
from tutor.live import TutorSession
from tutor.record import (
    list_activities,
    list_pieces,
    load_activity,
    load_learner,
    load_piece,
    now_iso,
    read_review,
    read_session,
    save_learner,
)
from tutor.review import review_session

ensure_dirs()
from tutor import arcade as _arcade_boot

_arcade_boot.start_background_watchdog()
STATIC = ROOT / "static"
app = FastAPI(title="Gemini Tutor")

_PARENT_COOKIE = "gt_parent_session"
_PARENT_SESSION_TTL = 2 * 3600.0
_PARENT_SESSIONS: dict[str, float] = {}


def _is_parent_session_valid(request: Request | None) -> bool:
    if request is None:
        return False
    tok = request.cookies.get(_PARENT_COOKIE) or ""
    if not tok:
        return False
    now = time.time()
    exp = _PARENT_SESSIONS.get(tok)
    if not exp or exp < now:
        _PARENT_SESSIONS.pop(tok, None)
        return False
    _PARENT_SESSIONS[tok] = now + _PARENT_SESSION_TTL
    return True


def _require_parent_access(request: Request | None, password: str | None = None) -> None:
    if _is_parent_session_valid(request):
        return
    from tutor import arcade

    try:
        arcade.require_parent_password(password)
    except arcade.ParentAuthError as e:
        raise HTTPException(403, str(e))


@app.middleware("http")
async def no_cache(request, call_next):
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    return resp


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/")
def index():
    return FileResponse(str(STATIC / "index.html"))


@app.get("/parent")
def parent_page():
    return FileResponse(str(STATIC / "parent.html"))


@app.get("/skill-arcade")
def skill_arcade_page():
    return FileResponse(str(STATIC / "skill_arcade.html"))


# ---------- setup / state ----------

class SetupIn(BaseModel):
    name: str
    grade: int = 3
    parent_title: str = "Dad"
    voice: str = "Umbriel"
    note: Optional[str] = None
    api_key: Optional[str] = None


@app.get("/api/state")
def state(sandbox: int = 0):
    from tutor import arcade, guardian
    from tutor.projects import list_projects

    is_sb = bool(sandbox)
    rec = load_learner()
    projs = [
        {
            "id": p["id"],
            "title": p.get("title", "Untitled"),
            "kind": p.get("kind", ""),
            "badge": p.get("badge", "Book"),
            "progress_label": p.get("progress_label", ""),
            "panel_count": p.get("panel_count", 0),
            "pdf_url": f"/api/project/{p['id']}/pdf",
        }
        for p in list_projects(sandbox=is_sb)[:20]
    ]
    acts = [
        {"id": a["id"], "title": a.get("title", "Mini-Game"), "summary": a.get("summary", "")}
        for a in list_activities(sandbox=is_sb)[:12]
    ]
    blk = guardian.get_bug_lock(sandbox=is_sb)
    return {
        "has_key": bool(api_key()),
        "sandbox": is_sb,
        "bug_locked": bool(blk),
        "bug_code": (blk or {}).get("code", "ERR-G42") if blk else None,
        "name": rec.get("name"),
        "grade": rec.get("grade"),
        "parent_title": rec.get("parent_title"),
        "voice": rec.get("voice"),
        "voices": VOICES,
        "sessions": len(rec.get("sessions", [])),
        "projects": projs,
        "activities": acts,
        "pieces": [{"id": p["id"], "title": p["title"], "audience": p.get("audience", "")} for p in list_pieces(sandbox=is_sb)[:12]],
        "arcade": arcade.client_status(rec, sandbox=is_sb),
    }


@app.get("/api/library")
def library(sandbox: int = 0):
    from tutor.projects import list_projects

    is_sb = bool(sandbox)
    return {
        "sandbox": is_sb,
        "projects": [
            {
                "id": p["id"],
                "title": p.get("title", "Untitled"),
                "kind": p.get("kind", ""),
                "badge": p.get("badge", "Book"),
                "progress_label": p.get("progress_label", ""),
                "panel_count": p.get("panel_count", 0),
                "pdf_url": f"/api/project/{p['id']}/pdf",
            }
            for p in list_projects(sandbox=is_sb)[:30]
        ],
        "activities": [
            {"id": a["id"], "title": a.get("title", "Mini-Game"), "summary": a.get("summary", "")}
            for a in list_activities(sandbox=is_sb)[:15]
        ],
        "pieces": [
            {"id": p["id"], "title": p["title"], "audience": p.get("audience", "")}
            for p in list_pieces(sandbox=is_sb)[:15]
        ],
    }


@app.post("/api/setup")
def setup(body: SetupIn):
    if not body.name.strip():
        raise HTTPException(400, "Name is required")
    rec = load_learner()
    rec["name"] = body.name.strip()
    rec["grade"] = max(1, min(12, body.grade))
    rec["parent_title"] = body.parent_title.strip() or "Dad"
    rec["voice"] = body.voice or "Umbriel"
    if body.note and body.note.strip():
        rec.setdefault("parent_notes", []).append({"date": now_iso(), "note": body.note.strip()})
    save_learner(rec)
    if body.api_key and body.api_key.strip():
        save_api_key(body.api_key)
    return {"ok": True}


class KeyIn(BaseModel):
    api_key: str


@app.post("/api/key")
def set_key(body: KeyIn):
    try:
        save_api_key(body.api_key)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


class NoteIn(BaseModel):
    note: str


class ParentLoginIn(BaseModel):
    password: str = ""


@app.get("/api/parent/auth")
def parent_auth_status(request: Request):
    return {"authenticated": _is_parent_session_valid(request)}


@app.post("/api/parent/login")
def parent_login(body: ParentLoginIn):
    from tutor import arcade

    try:
        arcade.require_parent_password(body.password)
    except arcade.ParentAuthError as e:
        raise HTTPException(403, str(e))
    now = time.time()
    for k in [k for k, v in _PARENT_SESSIONS.items() if v < now]:
        _PARENT_SESSIONS.pop(k, None)
    tok = secrets.token_urlsafe(32)
    _PARENT_SESSIONS[tok] = now + _PARENT_SESSION_TTL
    resp = JSONResponse({"ok": True})
    resp.set_cookie(_PARENT_COOKIE, tok, httponly=True, samesite="lax", path="/")
    return resp


@app.post("/api/parent/logout")
def parent_logout(request: Request):
    tok = request.cookies.get(_PARENT_COOKIE) or ""
    if tok:
        _PARENT_SESSIONS.pop(tok, None)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(_PARENT_COOKIE, path="/")
    return resp


@app.post("/api/parent-note")
def parent_note(body: NoteIn, request: Request):
    _require_parent_access(request)
    rec = load_learner()
    rec.setdefault("parent_notes", []).append({"date": now_iso(), "note": body.note.strip()})
    save_learner(rec)
    return {"ok": True}


class SettingsIn(BaseModel):
    voice: Optional[str] = None
    name: Optional[str] = None
    parent_title: Optional[str] = None
    grade: Optional[int] = None
    cursive_ready: Optional[bool] = None


@app.post("/api/settings")
def settings(body: SettingsIn, request: Request):
    _require_parent_access(request)
    rec = load_learner()
    for k in ("voice", "name", "parent_title"):
        v = getattr(body, k)
        if v:
            rec[k] = v.strip()
    if body.grade is not None:
        rec["grade"] = max(1, min(12, body.grade))
    if body.cursive_ready is not None:
        rec["cursive_ready"] = bool(body.cursive_ready)
    save_learner(rec)
    return {"ok": True}


# ---------- parent view ----------

@app.get("/api/parent")
def parent_data(request: Request):
    _require_parent_access(request)
    from tutor import arcade, guardian, skill_games
    from tutor.blackboard import QUOTA
    from tutor.curriculum_tracker import ensure_report_card, format_report_for_ui
    from tutor.projects import list_projects
    from tutor.spelling_srs import deck_summary

    rec = load_learner()
    rc = ensure_report_card(rec)
    sessions = []
    for s in reversed(rec.get("sessions", [])):
        sessions.append({**s, "review": read_review(s["id"])})
    safe_learner = dict(rec)
    if isinstance(safe_learner.get("arcade"), dict):
        safe_arc = dict(safe_learner["arcade"])
        safe_arc.pop("parent_pin_hash", None)
        safe_arc.pop("parent_pin_salt", None)
        safe_learner["arcade"] = safe_arc
    return {
        "learner": safe_learner,
        "guardian": guardian.parent_report(),
        "quota": QUOTA.status_dict(),
        "report_card": format_report_for_ui(rc, enrolled_grade=rec.get("grade", 3), rec=rec),
        "spelling_deck": deck_summary(rec),
        "skill_arcade": skill_games.parent_summary(rec),
        "projects": list_projects(),
        "sessions": sessions,
        "activities": list_activities(),
        "pieces": list_pieces(),
        "arcade": arcade.client_status(rec),
    }


_prewarm_running = False


def _prewarm_job():
    global _prewarm_running
    try:
        from tutor.thinking import invent
        import json as _json, time as _time

        rec = load_learner()
        plan = (rec.get("model") or {}).get("plan_next_session") or ""
        situation = (
            "A session is about to start. Generate strong opening activities he can start within seconds, "
            "using what we already know about him (don't ask him what he likes). "
            + (f"Suggested plan from the last review: {plan}" if plan else "This is the first session.")
        )
        out = invent(situation, "complete sentences", rec, [a.get("title", "") for a in list_activities()[:8]])
        from tutor.config import DATA

        (DATA / "opening_ideas.json").write_text(
            _json.dumps({"made": _time.time(), "sessions": len(rec.get("sessions", [])), "ideas": out.get("ideas", [])}, indent=2)
        )
    except Exception as e:
        print("prewarm failed:", e)
    finally:
        _prewarm_running = False


@app.post("/api/prewarm")
def prewarm():
    """Called when the start screen loads: get opening ideas ready before he types anything."""
    global _prewarm_running
    import json as _json, threading, time as _time
    from tutor.blackboard import QUOTA
    from tutor.config import DATA

    if not api_key() or not load_learner().get("name") or not QUOTA.allow_background():
        return {"ok": False}
    f = DATA / "opening_ideas.json"
    if f.exists():
        try:
            d = _json.loads(f.read_text())
            if _time.time() - d.get("made", 0) < 6 * 3600 and d.get("sessions") == len(load_learner().get("sessions", [])):
                return {"ok": True, "cached": True}
        except Exception:
            pass
    if not _prewarm_running:
        _prewarm_running = True
        threading.Thread(target=_prewarm_job, daemon=True).start()
    return {"ok": True, "cached": False}


@app.get("/api/version")
def version_info():
    from tutor import updater

    return {"version": updater.local_version(), "repo": updater.REPO}


@app.get("/api/health")
async def health_check():
    """Verifies REST + Live v1alpha WebSocket connectivity with the configured API key."""
    from tutor.blackboard import QUOTA
    from tutor.config import FAST_MODEL, LIVE_FALLBACK_MODELS, api_key, genai_client

    if not api_key():
        return {"ok": False, "error": "No Gemini API key configured yet."}
    try:
        def _rest():
            c = genai_client(timeout_ms=4500)
            r = c.models.generate_content(model=FAST_MODEL, contents="OK")
            return bool(r.text)

        await asyncio.to_thread(_rest)
    except Exception as e:
        QUOTA.note_error("health", e)
        return {"ok": False, "stage": "rest", "error": str(e)[:240], "quota": QUOTA.status_dict()}

    c_live = genai_client(live=True)
    last_err = ""
    for m in LIVE_FALLBACK_MODELS:
        try:
            async with c_live.aio.live.connect(model=m, config={"response_modalities": ["AUDIO"]}):
                return {"ok": True, "live_model": m, "rest_model": FAST_MODEL, "quota": QUOTA.status_dict()}
        except Exception as e:
            last_err = str(e)[:240]
            continue
    return {"ok": False, "stage": "live_websocket", "error": last_err, "quota": QUOTA.status_dict()}


@app.get("/api/update/check")
async def update_check():
    from tutor import updater

    return await asyncio.to_thread(updater.check)


@app.post("/api/update/apply")
async def update_apply():
    from tutor import updater

    try:
        res = await asyncio.to_thread(updater.apply)
    except Exception as e:
        raise HTTPException(500, f"Update failed: {e}")
    updater.restart_soon()
    return res


@app.post("/api/guardian/clear")
def guardian_clear(request: Request):
    _require_parent_access(request)
    from tutor import guardian

    guardian.clear_bug_lock(sandbox=None)
    return {"ok": True}


# ---------- Fists of Doom local arcade rewards ----------


class ArcadeSettingsIn(BaseModel):
    enabled: Optional[bool] = None
    minutes_per_point: Optional[int] = None
    points_to_unlock: Optional[int] = None
    reward_game_minutes: Optional[int] = None
    lock_standalone: Optional[bool] = None
    gate_minecraft: Optional[bool] = None
    gate_bedrock: Optional[bool] = None
    override_mode: Optional[str] = None
    minecraft_instance: Optional[str] = None
    grant_minutes: Optional[float] = None
    grant_reason: Optional[str] = None
    reset_bank: bool = False
    load_grace_minutes: Optional[int] = None
    max_session_minutes: Optional[int] = None
    session_refresh_mode: Optional[str] = None
    refresh_session_now: bool = False
    lockout_enabled: Optional[bool] = None
    lockout_start: Optional[str] = None
    lockout_end: Optional[str] = None
    parent_password: Optional[str] = None


class ArcadeStartIn(BaseModel):
    game: str = "fod"
    sandbox: int = 0


class MinecraftParentSetupIn(BaseModel):
    edition: str = "auto"
    parent_password: Optional[str] = None


class ParentPasswordSetIn(BaseModel):
    new_password: str
    current_password: str = ""


class ParentPasswordVerifyIn(BaseModel):
    password: str = ""


class ArcadeHeartbeatIn(BaseModel):
    elapsed_seconds: float = 5.0
    sandbox: int = 0
    source: str = "fod"


@app.get("/api/arcade/status")
def arcade_status(sandbox: int = 0):
    from tutor import arcade

    return arcade.client_status(sandbox=bool(sandbox))


@app.post("/api/arcade/parent-password")
def arcade_set_parent_password(body: ParentPasswordSetIn):
    from tutor import arcade

    try:
        return arcade.set_parent_password(body.new_password, current_password=body.current_password)
    except arcade.ParentAuthError as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/arcade/parent-password/verify")
def arcade_verify_parent_password(body: ParentPasswordVerifyIn):
    from tutor import arcade

    try:
        arcade.require_parent_password(body.password)
        return {"ok": True}
    except arcade.ParentAuthError as e:
        raise HTTPException(403, str(e))


@app.post("/api/arcade/settings")
def arcade_settings(body: ArcadeSettingsIn, request: Request = None):
    from tutor import arcade

    authed = _is_parent_session_valid(request)
    try:
        return arcade.update_parent_settings(
            enabled=body.enabled,
            minutes_per_point=body.minutes_per_point,
            points_to_unlock=body.points_to_unlock,
            reward_game_minutes=body.reward_game_minutes,
            lock_standalone=body.lock_standalone,
            gate_minecraft=body.gate_minecraft,
            gate_bedrock=body.gate_bedrock,
            override_mode=body.override_mode,
            minecraft_instance=body.minecraft_instance,
            grant_minutes=body.grant_minutes,
            grant_reason=body.grant_reason,
            reset_bank=body.reset_bank,
            load_grace_minutes=body.load_grace_minutes,
            max_session_minutes=body.max_session_minutes,
            session_refresh_mode=body.session_refresh_mode,
            refresh_session_now=body.refresh_session_now,
            lockout_enabled=body.lockout_enabled,
            lockout_start=body.lockout_start,
            lockout_end=body.lockout_end,
            parent_password=body.parent_password,
            parent_authenticated=authed,
        )
    except arcade.ParentAuthError as e:
        raise HTTPException(403, str(e))


@app.post("/api/arcade/start")
async def arcade_start(body: Optional[ArcadeStartIn] = None, sandbox: int = 0):
    from tutor import arcade

    req_game = (body.game if body else "fod").strip().lower()
    is_sb = bool(body.sandbox if body else sandbox)
    st = arcade.client_status(sandbox=is_sb)
    if not st.get("enabled"):
        raise HTTPException(403, "Video game rewards are turned off on the Parent page.")
    if not st.get("can_play"):
        if st.get("play_block_message"):
            raise HTTPException(403, st["play_block_message"])
        earned_s = int(round(float(st.get("earned_towards_bucket_seconds") or 0.0)))
        bucket_m = int(st.get("bucket_minutes") or st.get("reward_game_minutes") or 30)
        e_m, e_s = divmod(earned_s, 60)
        raise HTTPException(
            403,
            f"You've earned {e_m}:{e_s:02d} / {bucket_m}:00 so far — game time unlocks to play in {bucket_m}-minute buckets!",
        )

    if req_game in ("minecraft", "minecraft_java", "minecraft_bedrock"):
        if not arcade.is_minecraft_installed():
            raise HTTPException(404, "Minecraft is not installed locally on this computer.")
        ed = "bedrock" if req_game == "minecraft_bedrock" else ("java" if req_game == "minecraft_java" else "auto")
        try:
            res = await asyncio.to_thread(
                arcade.launch_minecraft,
                edition=ed,
                instance_override=st.get("minecraft_instance") or None,
                parent_setup=False,
            )
        except Exception as e:
            raise HTTPException(502, str(e))
        return {"ok": True, "game": req_game, **res, "arcade": arcade.client_status(sandbox=is_sb)}

    if not arcade.is_fod_installed():
        raise HTTPException(404, "Fists of Doom is not installed locally on this computer.")
    ok = await asyncio.to_thread(arcade.ensure_fod_running)
    if not ok:
        raise HTTPException(502, "Couldn't start the local Fists of Doom server.")
    return {"ok": True, "game": "fod", "port": arcade.FOD_PORT, "arcade": st}


@app.post("/api/arcade/stop")
async def arcade_stop(sandbox: int = 0):
    from tutor import arcade

    await asyncio.to_thread(arcade.stop_minecraft)
    return {"ok": True, "arcade": arcade.client_status(sandbox=bool(sandbox))}


@app.post("/api/arcade/minecraft-parent-setup")
async def arcade_minecraft_parent_setup(body: Optional[MinecraftParentSetupIn] = None, request: Request = None):
    from tutor import arcade

    if not arcade.is_minecraft_installed():
        raise HTTPException(404, "Minecraft is not installed yet on this computer.")
    _require_parent_access(request, body.parent_password if body else None)
    ed = (body.edition if body else "auto").strip().lower()
    res = await asyncio.to_thread(arcade.launch_minecraft, edition=ed, parent_setup=True)
    return {"ok": True, **res, "arcade": arcade.client_status()}


@app.post("/api/arcade/heartbeat")
def arcade_heartbeat(body: ArcadeHeartbeatIn):
    from tutor import arcade

    return arcade.consume_game_seconds(body.elapsed_seconds, sandbox=bool(body.sandbox), source=body.source)


# ---------- Skill Arcade (Ontario Grade 3-4 Curriculum Games) ----------


class SkillPackIn(BaseModel):
    game_id: str
    use_ai: bool = False
    sandbox: int = 0


class SkillSentenceIn(BaseModel):
    text: str
    required_word: str = ""
    require_because: bool = False
    context_prompt: str = ""


class SkillCompleteIn(BaseModel):
    game_id: str
    score: int = 0
    correct: int = 0
    total: int = 1
    active_seconds: float = 0.0
    wpm: int = 0
    cpm: int = 0
    production_passed: bool = False
    production_sentence: str = ""
    word_results: list[dict] = []
    skill_hits: dict = {}
    subskill_hits: dict = {}
    char_errors: dict = {}
    word_outcomes: list[dict] = []
    played_ids: list[str] = []
    prereq_outcomes: list[dict] = []
    peak_tier: int = 1
    sandbox: int = 0


@app.get("/api/skill-games/hub")
def skill_games_hub(sandbox: int = 0):
    from tutor import skill_games

    return skill_games.get_arcade_hub_state(sandbox=bool(sandbox))


@app.post("/api/skill-games/pack")
async def skill_games_pack(body: SkillPackIn):
    from tutor import skill_games

    try:
        return await asyncio.to_thread(
            skill_games.generate_game_pack,
            body.game_id,
            use_ai=bool(body.use_ai),
            sandbox=bool(body.sandbox),
        )
    except ValueError as e:
        raise HTTPException(404, str(e))


class SkillHandwritingIn(BaseModel):
    image_b64: str
    expected_word: str = ""


@app.post("/api/skill-games/check-sentence")
async def skill_games_check_sentence(body: SkillSentenceIn):
    from tutor import skill_games

    return await asyncio.to_thread(
        skill_games.verify_production_sentence,
        body.text,
        required_word=body.required_word,
        require_because=bool(body.require_because),
        context_prompt=body.context_prompt,
    )


@app.post("/api/skill-games/read-handwriting")
async def skill_games_read_handwriting(body: SkillHandwritingIn):
    from tutor import skill_games

    return await asyncio.to_thread(
        skill_games.read_forge_handwriting,
        body.image_b64,
        expected_word=body.expected_word,
    )


@app.post("/api/skill-games/complete")
def skill_games_complete(body: SkillCompleteIn):
    from tutor import skill_games

    try:
        return skill_games.record_game_completion(body.model_dump(), sandbox=bool(body.sandbox))
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.post("/api/quit")
def quit_app():
    from tutor import updater

    updater.quit_soon()
    return {"ok": True}


@app.post("/api/clear-history")
def clear_history(request: Request):
    _require_parent_access(request)
    """Clears test/past session history and learned model while keeping child setup, parent notes, and API key."""
    import shutil
    from tutor.config import ACTIVITIES, DATA, PIECES, PROJECTS, SESSIONS
    from tutor.curriculum_tracker import default_report_card
    from tutor.record import DEFAULT_LEARNER
    from tutor.skill_games import _default_skill_arcade

    rec = load_learner()
    rec["sessions"] = []
    rec["model"] = json.loads(json.dumps(DEFAULT_LEARNER["model"]))
    rec["report_card"] = default_report_card()
    rec["spelling_deck"] = {"cards": {}, "curriculum_index": 0}
    rec["skill_arcade"] = _default_skill_arcade()
    save_learner(rec)
    for folder in (SESSIONS, PIECES, ACTIVITIES, PROJECTS):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, exist_ok=True)
    oi = DATA / "opening_ideas.json"
    if oi.exists():
        oi.unlink()
    return {"ok": True}


@app.get("/api/live")
def live_state(request: Request):
    _require_parent_access(request)
    """Latest critic/tracker/stats for the most recent session (parent's live view)."""
    from tutor.live import LIVE

    if not LIVE:
        return {"active": False}
    sid = list(LIVE.keys())[-1]
    return {"active": not LIVE[sid].get("ended"), "session_id": sid, **LIVE[sid]}


@app.get("/api/session/{sid}")
def session_events(sid: str, request: Request):
    _require_parent_access(request)
    return {"events": read_session(sid), "review": read_review(sid)}


@app.post("/api/review/{sid}")
async def run_review(sid: str):
    try:
        return await asyncio.to_thread(review_session, sid)
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/activity/{aid}", response_class=HTMLResponse)
def activity_page(aid: str):
    act = load_activity(aid)
    if not act:
        raise HTTPException(404)
    return HTMLResponse(act["html"])


@app.get("/media/{mid}.jpg")
def media_file(mid: str):
    from tutor.media import media_path

    p = media_path(mid)
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(str(p), media_type="image/jpeg")


class RenameIn(BaseModel):
    title: str


@app.post("/api/project/{pid}/rename")
def rename_proj(pid: str, body: RenameIn):
    from tutor.projects import rename_project

    p = rename_project(pid, body.title)
    if not p:
        raise HTTPException(404, "Project not found")
    return {"ok": True, "title": p["title"]}


@app.delete("/api/project/{pid}")
def delete_proj(pid: str, sandbox: int = 0):
    from tutor.projects import delete_project

    delete_project(pid, sandbox=bool(sandbox))
    return {"ok": True}


@app.delete("/api/activity/{aid}")
def delete_act(aid: str, sandbox: int = 0):
    from tutor.record import delete_activity

    delete_activity(aid, sandbox=bool(sandbox))
    return {"ok": True}


@app.delete("/api/piece/{pid}")
def delete_pc(pid: str, sandbox: int = 0):
    from tutor.record import delete_piece

    delete_piece(pid, sandbox=bool(sandbox))
    return {"ok": True}


@app.get("/api/project/{pid}/pdf")
async def project_pdf(pid: str):
    from tutor.pdf_book import build_project_pdf
    from tutor.projects import load_project

    proj = load_project(pid)
    if not proj:
        raise HTTPException(404, "Project not found")
    pdf_bytes = await asyncio.to_thread(build_project_pdf, proj)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", proj.get("title") or "Comic_Book").strip("_") or "Comic_Book"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'},
    )


@app.get("/project/{pid}", response_class=HTMLResponse)
def project_page(pid: str):
    from tutor.projects import load_project, middle_beats_list, total_panels

    from tutor.projects import project_ui_payload

    proj = load_project(pid)
    if not proj:
        raise HTTPException(404, "Project not found")
    ui_proj = project_ui_payload(proj)
    sp = ui_proj.get("spine") or {}
    mbs = sp.get("middle_beats") or []

    def _web_panel(badge_lbl: str, img_src: str | None, cap_txt: str, bubs_list: list) -> str:
        img = f"<img src='{html.escape(img_src)}'>" if img_src else "<div class='blank'>Rendering…</div>"
        bub_parts = []
        for b in bubs_list or []:
            spk_html = f"<strong>{html.escape(str(b.get('speaker')))}:</strong> " if b.get("speaker") else ""
            bkind = html.escape(str(b.get("kind", "speech")))
            bx, by = int(b.get("x", 12)), int(b.get("y", 10))
            bub_parts.append(f"<div class='bub {bkind}' style='left:{bx}%;top:{by}%'>{spk_html}{html.escape(str(b.get('text', '')))}</div>")
        bubs = "".join(bub_parts)
        cap_html = f"<figcaption>{html.escape(cap_txt)}</figcaption>" if (cap_txt or "").strip() else ""
        return f"<figure><div class='art-wrap'><span class='pno'>{html.escape(badge_lbl)}</span>{img}{bubs}</div>{cap_html}</figure>"

    if proj.get("kind") == "how_to_tutorial":
        step_items = []
        for ch in ui_proj.get("chapters") or []:
            for pp in ch.get("panels") or []:
                snum = int(pp.get("number") or len(step_items) + 1)
                stxt = html.escape(str(pp.get("caption") or pp.get("scene") or ""))
                step_items.append(f"<li class='howto-step'><span class='step-tag'>STEP {snum}</span><div class='step-body'>{stxt}</div></li>")
        steps_html = "".join(step_items) or "<li class='howto-empty'>No steps written yet.</li>"
        aud = f"<div class='for'>For {html.escape(proj['audience'])}</div>" if proj.get("audience") else ""
        back_js = "if(window.opener){window.close();return false;}if(history.length>1){history.back();return false;}"
        return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(proj.get('title','How-To Guide'))}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{font-family:'Google Sans Text',-apple-system,sans-serif;max-width:820px;margin:0 auto;padding:16px 24px 64px;color:#1d1d1f;background:#faf9f6;line-height:1.65}}
.nav-bar{{position:sticky;top:0;z-index:20;background:rgba(250,249,246,.95);backdrop-filter:blur(8px);padding:12px 0;margin-bottom:22px;border-bottom:1px solid #e5e2dc;display:flex;justify-content:space-between;align-items:center;gap:12px}}
.back-btn{{display:inline-flex;align-items:center;gap:6px;background:#fff;color:#1d1d1f;border:1.5px solid #ccc;text-decoration:none;padding:8px 16px;border-radius:999px;font-weight:600;font-size:15px}}
.btn{{display:inline-block;background:#1a56c4;color:#fff;text-decoration:none;padding:9px 18px;border-radius:999px;font-weight:600;font-size:15px}}
.sheet{{background:#fff;border:2px solid #22262e;border-radius:16px;padding:32px 36px;box-shadow:0 6px 24px rgba(0,0,0,.06)}}
.eyebrow{{color:#1a56c4;font-weight:700;font-size:13px;letter-spacing:.08em;text-transform:uppercase;margin-bottom:6px}}
h1{{font-size:34px;margin:0 0 6px;line-height:1.2}}
.by{{color:#555;font-size:15px}} .for{{color:#777;font-style:italic;margin-bottom:20px}}
.howto-list{{list-style:none;padding:0;margin:24px 0 0;display:flex;flex-direction:column;gap:14px}}
.howto-step{{display:flex;align-items:flex-start;gap:16px;background:#fcfcfa;border:1.5px solid #e2e5ec;border-radius:12px;padding:16px 18px}}
.step-tag{{background:#e8f0fe;color:#1a44a8;border:1.5px solid #1a56c4;border-radius:8px;padding:3px 10px;font-weight:700;font-size:13px;white-space:nowrap;margin-top:2px}}
.step-body{{font-size:18px;color:#1d1d1f;flex:1}}
.howto-empty{{color:#777;font-style:italic}}
</style></head><body>
<div class="nav-bar">
  <a class="back-btn" href="/" onclick="{back_js}">← Back to Studio</a>
  <a class="btn" href="/api/project/{html.escape(proj['id'])}/pdf">Download Guide PDF</a>
</div>
<div class="sheet">
  <div class="eyebrow">How-To Guide · {total_panels(proj)} step(s)</div>
  <h1>{html.escape(proj.get('title','How-To Guide'))}</h1>
  <div class="by">Written by {html.escape(proj.get('author',''))}</div>{aud}
  <ol class="howto-list">{steps_html}</ol>
</div>
</body></html>""")

    spine_html = ""
    if sp.get("beginning") or mbs or sp.get("end"):
        rows = []
        if sp.get("beginning") or sp.get("beginning_src"):
            rows.append(_web_panel("KICKOFF", sp.get("beginning_src") or ui_proj.get("cover_src"), sp.get("beginning_caption", sp.get("beginning") or ""), sp.get("beginning_dialogue") or []))
        for idx_mb, mb in enumerate(mbs, 1):
            rows.append(_web_panel(f"TWIST #{idx_mb}", mb.get("src"), mb.get("caption", mb.get("text") or ""), mb.get("dialogue") or []))
        if sp.get("end") or sp.get("end_src"):
            rows.append(_web_panel("FINALE", sp.get("end_src"), sp.get("end_caption", sp.get("end") or ""), sp.get("end_dialogue") or []))
        spine_html = f"<h2>Story Arc Panels</h2><div class='comic'>{''.join(rows)}</div>"
    ch_blocks = ""
    for ch in ui_proj.get("chapters") or []:
        cells = ""
        for pp in ch.get("panels") or []:
            psrc = f"/media/{pp['image']}.jpg" if pp.get("image") else pp.get("src")
            cells += _web_panel(str(pp.get("number", "")), psrc, pp.get("caption") or "", pp.get("dialogue") or [])
        if cells:
            ch_blocks += f"<h2>{html.escape(ch.get('title', 'Chapter'))}</h2><div class='comic'>{cells}</div>"
    aud = f"<div class='for'>For {html.escape(proj['audience'])}</div>" if proj.get("audience") else ""
    back_js = "if(window.opener){window.close();return false;}if(history.length>1){history.back();return false;}"
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(proj.get('title','Book'))}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{font-family:'Google Sans Text',-apple-system,sans-serif;max-width:960px;margin:0 auto;padding:16px 24px 64px;color:#1d1d1f;background:#faf9f6;line-height:1.6}}
.nav-bar{{position:sticky;top:0;z-index:20;background:rgba(250,249,246,.95);backdrop-filter:blur(8px);padding:12px 0;margin-bottom:18px;border-bottom:1px solid #e5e2dc;display:flex;justify-content:space-between;align-items:center;gap:12px}}
.back-btn{{display:inline-flex;align-items:center;gap:6px;background:#fff;color:#1d1d1f;border:1.5px solid #ccc;text-decoration:none;padding:8px 16px;border-radius:999px;font-weight:600;font-size:15px}}
.back-btn:hover{{background:#f0efe9;border-color:#999}}
.top{{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}}
h1{{font-size:34px;margin:0 0 4px}} h2{{margin:28px 0 12px;font-size:22px}}
.by{{color:#555}} .for{{color:#777;font-style:italic;margin-bottom:20px}}
.btn{{display:inline-block;background:#1a56c4;color:#fff;text-decoration:none;padding:9px 18px;border-radius:999px;font-weight:600;font-size:15px}}
.comic{{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin:16px 0}}
.comic figure{{margin:0;border:4px solid #111;background:#fff;display:flex;flex-direction:column;box-shadow:4px 4px 0 rgba(0,0,0,.18)}}
.art-wrap{{position:relative;aspect-ratio:4/3;background:#eee;overflow:hidden;flex:1}}
.art-wrap img{{width:100%;height:100%;object-fit:cover;display:block}}
.pno{{position:absolute;top:0;left:0;background:#fff5c2;color:#111;border-right:2.5px solid #111;border-bottom:2.5px solid #111;padding:2px 9px;font-weight:800;font-size:12px;z-index:2}}
.bub{{position:absolute;z-index:3;max-width:78%;background:#fff;color:#111;border:2.5px solid #111;border-radius:16px;padding:6px 12px;font-family:'Comic Sans MS','Chalkboard SE','Comic Neue',sans-serif;font-weight:700;font-size:14px;line-height:1.25;box-shadow:3px 3px 0 #111}}
.bub::after{{content:'';position:absolute;left:18px;bottom:-10px;border-width:10px 8px 0 4px;border-style:solid;border-color:#111 transparent transparent transparent}}
.bub.shout{{background:#fffae0;border-radius:5px;border-width:3px;transform:rotate(-1deg)}}
.bub.thought{{border-radius:24px}}
.bub.thought::after{{width:8px;height:8px;border:2.5px solid #111;background:#fff;border-radius:50%;bottom:-11px}}
.blank{{display:grid;place-items:center;height:100%;color:#888}}
.comic figcaption{{padding:10px 14px;background:#fff5c2;font-family:'Comic Sans MS','Chalkboard SE','Comic Neue',sans-serif;font-weight:600;font-size:16px;border-top:3px solid #111}}
@media(max-width:700px){{.comic{{grid-template-columns:1fr}}}}
</style></head><body>
<div class="nav-bar">
  <a class="back-btn" href="/" onclick="{back_js}">← Back to Studio</a>
  <a class="btn" href="/api/project/{html.escape(proj['id'])}/pdf">Download PDF Book</a>
</div>
<div class="top"><div><h1>{html.escape(proj.get('title','Untitled'))}</h1>
<div class="by">Written &amp; Created by {html.escape(proj.get('author',''))} · {total_panels(proj)} chapter panel(s)</div>{aud}</div></div>
{spine_html}{ch_blocks or ""}
</body></html>""")


@app.get("/api/piece/{pid}/pdf")
async def piece_pdf(pid: str):
    from tutor.pdf_book import build_project_pdf

    p = load_piece(pid)
    if not p:
        raise HTTPException(404)
    comic = p.get("comic") or {}
    pseudo_proj = {
        "id": p["id"],
        "kind": "quick_strip",
        "title": p.get("title", "Comic"),
        "author": p.get("author", ""),
        "audience": p.get("audience", ""),
        "spine": {},
        "chapters": [{"number": 1, "title": p.get("title", "Part 1"), "panels": [
            {"number": idx + 1, "caption": cp.get("caption", ""), "dialogue": cp.get("dialogue") or [], "image": cp.get("image")}
            for idx, cp in enumerate(comic.get("panels") or [])
        ]}],
    }
    pdf_bytes = await asyncio.to_thread(build_project_pdf, pseudo_proj)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", p.get("title") or "Piece").strip("_") or "Piece"
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'})


@app.get("/piece/{pid}", response_class=HTMLResponse)
def piece_page(pid: str):
    p = load_piece(pid)
    if not p:
        raise HTTPException(404)
    paras = "".join(f"<p>{html.escape(seg['text'])}</p>" for seg in p.get("segments", []) if seg.get("text"))
    comic_html = ""
    comic = p.get("comic")
    if comic and any(pp.get("image") for pp in comic.get("panels", [])):
        cells = ""
        for pp in comic["panels"]:
            img = f"<img src='/media/{pp['image']}.jpg'>" if pp.get("image") else "<div class='blank'></div>"
            cells += f"<figure>{img}<figcaption>{html.escape(pp.get('caption') or '')}</figcaption></figure>"
        comic_html = f"<div class='comic'>{cells}</div>"
    aud = f"<div class='for'>For {html.escape(p['audience'])}</div>" if p.get("audience") else ""
    back_js = "if(window.opener){window.close();return false;}if(history.length>1){history.back();return false;}"
    return HTMLResponse(f"""<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(p['title'])}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{font-family:Charter,'Iowan Old Style',Georgia,serif;max-width:900px;margin:0 auto;padding:16px 24px 48px;color:#1d1d1f;line-height:1.65;font-size:20px}}
.nav-bar{{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.95);padding:12px 0;margin-bottom:20px;border-bottom:1px solid #e5e2dc;display:flex;justify-content:space-between;align-items:center}}
.back-btn{{font-family:-apple-system,sans-serif;display:inline-flex;align-items:center;gap:6px;background:#fff;color:#1d1d1f;border:1.5px solid #ccc;text-decoration:none;padding:8px 16px;border-radius:999px;font-weight:600;font-size:15px}}
h1{{font-size:36px;margin:0 0 4px}} .by{{color:#555}} .for{{color:#777;font-style:italic;margin-bottom:28px}}
.comic{{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin:24px 0}}
.comic figure{{margin:0;border:3px solid #111;background:#fff}} .comic img{{width:100%;display:block}}
.comic .blank{{aspect-ratio:4/3;background:#eee}}
.comic figcaption{{padding:8px 12px;font-family:'Comic Neue','Trebuchet MS',sans-serif;font-size:18px;border-top:3px solid #111}}
@media print{{.nav-bar{{display:none}} body{{margin:0}}}}
</style></head><body>
<div class="nav-bar"><a class="back-btn" href="/" onclick="{back_js}">← Back to Studio</a></div>
<h1>{html.escape(p['title'])}</h1><div class="by">by {html.escape(p.get('author',''))}</div>{aud}{comic_html}{paras}
</body></html>""")


# ---------- live session ----------

@app.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await ws.accept()
    test_mode = ws.query_params.get("test") == "1"
    session = TutorSession(ws, test_mode=test_mode)
    try:
        await session.run()
    finally:
        sid = session.id
        if not test_mode:
            # Review in the background so the learner model is ready for next time.
            async def _bg():
                try:
                    await asyncio.to_thread(review_session, sid)
                except Exception as e:
                    print("review failed:", e)

            asyncio.create_task(_bg())
        try:
            await ws.close()
        except Exception:
            pass
