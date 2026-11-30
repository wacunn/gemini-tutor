# Changelog

## 1.9.8
- **⚡ True Windows D3D11 Hardware GPU Acceleration & Accurate Auto-Tune Benchmark (`launch.py`, `static/app.js`, `static/skill_arcade.js`, `static/index.html`, `static/skill_arcade.html`):**
  - **Dedicated Windows Browser Profile (`--user-data-dir`) + Full D3D11 GPU Flags**: Fixed a Chromium/Windows bug where passing GPU flags (`--ignore-gpu-blocklist`, `--enable-gpu-rasterization`, `--start-fullscreen`) was silently ignored whenever Chrome/Edge already had a background process running. `launch.py` now launches a dedicated app profile (`data/browser_profile`) with `--use-angle=d3d11`, `--enable-accelerated-2d-canvas`, `--enable-zero-copy`, `--enable-gpu-rasterization`, and `--ignore-gpu-blocklist`.
  - **Fixed False `Lite` Benchmark Score + Real GPU Renderer Detection**: Removed the `ctx.getImageData(0,0,1,1)` GPU→CPU pipeline stall and 2,560-pass synchronous `shadowBlur` torture loop that falsely downgraded fast Lenovo Yoga iGPUs to `Lite`. Auto-Tune now measures `requestAnimationFrame`-paced Canvas2D frames matching real Starblade workload AND displays the actual detected GPU (`WEBGL_debug_renderer_info`, warning explicitly if stuck on `SwiftShader`).

## 1.9.7
- **🔧 Fixed Parent Page Login Gate Staying Visible After Unlock (`static/parent.html`):**
  - Fixed inline `style="display:grid"` on `#parentGate` overriding the HTML `hidden` attribute after entering the password (which caused `#parentContent` to render below the screen while `#parentGate` stayed visible). Added `[hidden] { display: none !important; }`, moved `.parent-gate` into CSS, and added clear loading/error handling in `doGateLogin()`.

## 1.9.6
- **🌱 Competence-First Coaching & Zero Handwriting Line-Police (`tutor/media.py`, `tutor/coach.py`, `tutor/blackboard.py`, `tutor/controller.py`, `tutor/prompt.py`):**
  - **Killed Hair-Trigger Handwriting Line-Police**: Removed the blocking `HANDWRITING_LETTER_FIX` trap in `controller.py` and updated `media.py` so readable stylus handwriting is NEVER rejected over Sky/Fence/Grass/Worm line alignment or floating descender tails (`p`/`g`/`y`). The 4-line paper is now purely a helpful visual guide, not a scolding tripwire.
  - **Warm-Up First-Win Runway & 95%-Correct Rule**: New sessions now start in `accept_flow` (instead of `ask_one`). On the first 2 real writing turns of every session—and on 90–95% complete drafts while warming up—the coach accepts immediately so comic art draws right away while silently logging minor slips to `deferred` for `/parent` and future Starblade Arcade practice.
  - **Hard 1-Fix Ceiling + 2:1 Win-to-Nudge Rhythm**: Lowered `MAX_CONSECUTIVE_FIXES` from `6` to `1`, enforced at least 2 joyful accepted draws after any suggestion before nudging again, stopped `INLINE_WORD_HELP` and retry escalation from stacking extra fixes on the same sentence, and guarded legacy `controller.py` escalation gates so they never override an adaptive Coach accept.
  - **Collaborative Co-Author Tone**: Replaced blunt drill-sergeant fix imperatives with warm, optional co-author invitations (*"Want to pop a capital on that first letter before I draw it?"*).

## 1.9.5
- **⏱ Loading Grace, Max Play Session Cap & Bedtime Lockout for Minecraft + Fists of Doom (`tutor/arcade.py`, `server.py`, `bin/minecraft-gated-launch.py`, `static/app.js`, `static/parent.html`):**
  - **Free Loading Grace (`load_grace_minutes`, default `3 min` for Minecraft, `15s` for Fists of Doom)**: Timer no longer deducts credits while the Minecraft launcher, Mojang splash screen, or world is loading (and Java launcher-only time never burns credits); includes a 10-minute anti-restart-farming cooldown so relaunching immediately only gets a 15s reconnect buffer.
  - **Max Play Cap with Automatic Refresh (`max_session_minutes`, default `90 min` = 1.5 hrs)**: Kids can save credits across weeks without burning 10 hours in one sitting — reaching the play cap cleanly pauses gameplay with a 1-minute warning while keeping all extra banked credits 100% safe. Configurable refresh (`Every morning`, `2h`, `4h`, or `6h` break) plus a 1-click **`↻ Refresh Cap Now`** button on `/parent`.
  - **Quiet-Hours / Bedtime Lockout (default `8:00 PM – 7:00 AM`)**: Blocks launching Minecraft & Fists of Doom (both in Studio and via Desktop shortcuts) during quiet hours even when credits are banked, fires a 1-minute warning at `7:59 PM`, and preserves remaining credits cleanly — bypassed anytime by **Parent Override**.

## 1.9.4
- **🔐 Password-Gated `/parent` Page & Clean Kid Studio (`server.py`, `tutor/arcade.py`, `static/parent.html`, `static/index.html`, `static/app.js`):**
  - **Parent Password Is Now the Front Door to `/parent`**: Opening `/parent` shows a clean password sign-in screen (default `password` until changed) backed by an `HttpOnly` server-side session cookie (`POST /api/parent/login`, `POST /api/parent/logout`), locking `/api/parent`, `/api/live`, `/api/parent-note`, `/api/settings`, `/api/clear-history`, `/api/guardian/clear`, `/api/arcade/settings`, and `/api/arcade/minecraft-parent-setup` until authenticated.
  - **Zero Override Clutter on Kid's Studio Screen**: Removed the kid-visible `🔐` override button/modal from Studio so the child never sees password or override prompts while working.
  - **Top-of-Page Minecraft Credit Time Adjuster (`+` / `−`)**: Moved **⛏️ Minecraft Credit Time & Video Game Rewards** to the top of `/parent` with **`+15m` / `+30m` / `+60m` / `−15m`** and custom **`+ Add` / `− Remove`** controls (plus optional note, `🔧 Check Install` launch, Free Play override, and **`🔒 Lock Parent Page`** in the header).

## 1.9.3
- **🔑 Default Parent Password (`password`) & Mandatory Current-Password Reset (`tutor/arcade.py`, `static/index.html`, `static/app.js`, `static/parent.html`):**
  - Parent Override is now locked out of the box using the default password `password` until changed (parents can keep `password` as-is or change it anytime).
  - Changing/resetting the password always requires the current password (`password` initially, or the custom password once updated) so a child cannot hijack or reset it.
  - Added an inline **Change password…** control inside the unlocked Studio `🔐` modal (without displaying the default password on the child-facing screen; `/parent` reminds parents when the default password is still active).

## 1.9.2
- **🔐 Password-Protected Parent Override, Custom Bonus Time & Check-Install Launch (`tutor/arcade.py`, `server.py`, `static/index.html`, `static/style.css`, `static/app.js`, `static/parent.html`):**
  - **Salted PBKDF2-SHA256 Parent Password**: Added secure server-side Parent Password storage (`POST /api/arcade/parent-password`, `POST /api/arcade/parent-password/verify`) that locks all Minecraft bonus time, Free Play overrides, conversion rule edits, and `Check Install` launches behind HTTP 403 server-side verification (hash/salt stripped from `/api/parent` responses; password never persisted in browser `localStorage`).
  - **Quick `🔐` Parent Override Modal Right Inside Studio**: Added a **`🔐`** button in the Studio top bar and sidebar so parents can type their password in place to add **`+15m` / `+30m` / `+60m` / custom minutes** (with optional notes like *"Reading"* or *"Chores"*), toggle Free Play, or click **`🔧 Open Bedrock / Java (Check Install)`** to test Minecraft even when banked time is `0:00` — automatically locking again when closed.
  - **Locked `/parent` Controls + Custom Bonus Time**: Added an inline Parent Password lock/unlock/change bar (`🔒 Lock Now`) and custom bonus-time + note controls on `/parent`.

## 1.9.1
- **✍️ Compact 1-Line Bottom Pen Dock (`static/index.html`, `static/style.css`, `static/app.js`):**
  - Replaced the giant dark 50%-screen pen modal with a **sleek non-blocking 1-line bottom dock** (~16% of screen height) so the comic panels, art, and prompt stay 100% bright and visible above while writing with the stylus.
  - Added a 1-tap **`＋ 2 Lines` / `－ 1 Line`** toggle right on the pen toolbar (preserving existing strokes seamlessly if a longer sentence needs a second line) and tightened stylus ink thickness (`1.7–4.5px`) for crisp smaller handwriting.
- **🖥️ Borderless Fullscreen / Hidden Windows Taskbar (`launch.py`, `static/index.html`, `static/app.js`, `static/skill_arcade.html`, `static/skill_arcade.js`):**
  - Added `--start-fullscreen` to Windows Chrome/Edge launch in `launch.py` so the Windows taskbar and window chrome disappear automatically on launch (`F11` exits anytime).
  - Added a 1-tap **`⛶`** Fullscreen toggle button to both the **Studio** and **Starblade Arcade** top bars, and auto-entered fullscreen when clicking **🕹️ Starblade Arcade** so the taskbar stays out of the way while playing.

## 1.9.0
- **🍁 Full Ontario Grade 2 Language (2023) Curriculum & Adaptive Grade-Minus-One Placement Engine (`curriculum/ontario_language_g2.md`, `curriculum/targets.md`, `tutor/curriculum_tracker.py`, `tutor/spelling_srs.py`, `tutor/skill_games.py`, `tutor/prompt.py`, `tutor/review.py`, `server.py`, `static/skill_arcade.js`, `static/parent.html`):**
  - **Complete Ontario Grade 2 Language (2023) Requirements**: Added full Grade 2 Strands B1–B3, C1–C3, and D1–D3 documentation, 6 tracked Grade 2 Foundation Prerequisite expectations (`G2_B2.1_2_phonics`, `G2_B2.3_inflections`, `G2_B3.1_sentence_types`, `G2_B3.2_core_grammar`, `G2_B3.3_caps_lists`, `G2_C1_3_sequence_infer`), 14 curated Grade 2 B2.1–B2.3 spelling units in `spelling_srs.py`, and Grade 2 bridge items across Starblade Arcade banks.
  - **Grade-Minus-One Calibration, Fast Switch-Up & Zero-Frustration Prerequisite Repair**: New/uncalibrated arenas start at `max(1, enrolled_grade - 1)` (Grade 2 for a Grade 3 learner), fast-track straight to enrolled grade level on clean performance (mid-round after 2 clean Tier-1 hits and post-run `+0.85` ZPD jump), and gently hold escalation (`ZPD <= 1.35`) whenever a prior-grade gap is detected so missed foundations get repaired briskly before pushing harder structures.
  - **Adaptive Placement Radar on `/parent`**: Added an **Adaptive Grade-Minus-One Placement** card showing enrolled grade, diagnostic start grade, active working grade, and amber pills for any prior-grade skills currently being bridged.
- **⛏️ Live Raw-Minute Minecraft Countup + 30-Minute Playable Buckets (`tutor/arcade.py`, `static/app.js`, `static/skill_arcade.js`, `static/parent.html`, `server.py`, `bin/minecraft-gated-launch.py`):**
  - Replaced the frustrating `0/1 pts` / `0:00` stall with a **live raw-minute countup** (`⛏️ 4:00 / 30m`) that ticks up visibly on every verified sentence and Starblade Arcade round (including a live progress bar in the sidebar, home-screen pill, Starblade Arcade top bar, and Desktop shortcut notification), while unlocking playable time in **30-minute buckets** (`reward_game_minutes`).
  - Also fixed a sandbox persistence bug in `tutor/arcade.py` where `_SANDBOX_ARCADE.clear()` cleared the aliased dict before deep-copying.

## 1.8.4
- **⚡ 1-Click Hardware Auto-Tune Graphics Benchmark (`static/index.html`, `static/app.js`, `static/style.css`, `static/skill_arcade.html`, `static/skill_arcade.js`, `static/skill_arcade.css`):**
  - Added a compact **`⚡`** Graphics Auto-Tune button & popover in both the **Gemini Tutor Studio** and **Starblade Arcade** top bars (zero vertical layout shift) with a 1-click **`⚡ Auto-Tune Optimal`** Canvas2D benchmark, manual **`Ultra 2×` / `Laptop` / `Lite`** overrides, and **`↺ Reset Auto`** — persisted across Studio and Arcade via `localStorage` and applied live with zero page reload.

## 1.8.3
- **🪟 Windows Laptop / Lenovo Yoga GPU, Canvas & Trackpad Optimization (`launch.py`, `static/app.js`, `static/style.css`, `static/skill_arcade.js`, `static/skill_arcade.css`, `static/index.html`, `static/skill_arcade.html`):**
  - **Hardware GPU Acceleration Flags on Windows**: `launch.py` now launches Chrome/Edge with `--ignore-gpu-blocklist`, `--enable-gpu-rasterization`, and `--disable-features=OverscrollHistoryNavigation` so Lenovo OEM integrated GPU drivers never silently fall back to CPU software rendering and 2-finger trackpad swipes never trigger accidental Back navigation.
  - **2.6× Lighter OLED HiDPI Canvas2D Fill-Rate on Windows**: `skill_arcade.js` caps 2D canvas DPR to `1.25×` on Windows laptops (`SA_MAX_DPR`) while keeping `2×` Retina on Apple Silicon Macs, cutting per-frame fill-rate by ~60% on 2.8K Lenovo Yoga panels with crisp visuals.
  - **Zero Windows DWM Blur Readback Stalls**: Applies `html.win-perf` on Windows to bypass per-frame `backdrop-filter: blur(...)` compositing stalls over animated Skill Arcade canvases, plus `overscroll-behavior: none` and `touch-action: manipulation` for instant touchscreen taps without double-tap zoom delay.

## 1.8.2
- **🕹️ Starblade Arcade v2.2 — "School Without School Smell" Stealth Re-Skin & Closed-Loop ZPD Adaptive Engine (`tutor/skill_games.py`, `tutor/live.py`, `server.py`, `static/skill_arcade.html`, `static/skill_arcade.css`, `static/skill_arcade.js`, `static/index.html`, `static/app.js`, `static/parent.html`):**
  - **Zero "School Smell" Kid Surfaces + Full Parent Transparency**: Stripped 100% of curriculum codes, grade badges, rubric labels, and grammar-worksheet terminology (`ONTARIO GRADE 3–4`, `Gr.3 B3.1`, `Morphology`, `Homophones`, `Clauses`, `Report Card`, `Leitner`, `1-1-1`, `past participle`, `Point of View`, etc.) from every kid-facing Hub card, HUD pill, in-game prompt, feedback banner, and win modal while keeping full Ontario Grade 3–4 pedagogical rigor under the hood and full curriculum/diagnostic visibility on `/parent`.
  - **Sleek Indie-Game Lore & Above-the-Fold 14" OLED Hub**: Re-skinned the 6 arenas into **🕹️ Starblade Arcade** (**⚔️ Cyber Blade**, **🔥 Obsidian Forge**, **☄️ Starshield Turret**, **⚡ Reactor Overdrive**, **🏎️ Neon Drift: Toronto**, and **🔎 Shadow Detective**) with tight 1-line hooks, arcade rank progression (`Cadet → Star Pilot → Vanguard → Starblade Ace`), and zero vertical scrolling at `1280×820`.
  - **16-Microskill Closed-Loop Adaptive Engine & Live Mid-Round ZPD Director**:
    - **Studio → Stealth Arcade Feedback Loop**: `tutor/live.py` silently feeds real comic/story writing slips (run-ons, fragments, missing dialogue quotes, confusable homophone/verb `grammar_fixes`) into `skill_games.ingest_studio_session_signals()` so Starblade Arcade automatically prioritizes matching `⚡ Power-Up Missions` and exact trouble words, clearing flags (`Sealed ✓`) once mastered.
    - **Per-Arena ZPD Rating (`1.0–3.0`) & Continuous Mid-Round Escalation/Scaffolding**: `createZpdDirector()` promotes difficulty tier (`1 → 2 → 3`, `⚡ OVERCLOCK`) on 2-hit streaks, steps down gently on 2-miss stumbles, swaps upcoming reserve items across both curated and `🌌 My Worlds` AI packs, and reconciles `played_ids` into `seen_ids` so swapped-in reserves never repeat on the next round.
    - **Adaptive Mechanics**: Starshield meteor velocity scales with live ZPD tier; Neon Drift's 3 rival cruisers pace dynamically around the player's rolling `target_wpm` with gentle rubber-banding, mistyped characters feed `key_errors` (with automatic decay on 0-error runs), and `🌌 My Worlds` auto-enables once custom story worlds exist while still blending due Spelling Vault runes into Obsidian Forge.

## 1.8.1
- **Skill Arcade v2.1 Overhaul — Critic-Audited 2x DPR OLED Graphics, Spoken Narration, Lenovo Yoga Stylus OCR & Anti-Gaming Hardening (`tutor/skill_games.py`, `server.py`, `static/skill_arcade.html`, `static/skill_arcade.css`, `static/skill_arcade.js`):**
  - **Expanded Deep Non-Repeating Curriculum Banks (174 Audited Ontario Grade 3–4 Items)**: 30 Sentence Surgery cases (per-mode `seen_ids` rotation across run-ons, fragments, and mechanics/dialogue), 42 Word Forge morphology words (with mathematically verified rules, blanked context sentences, zero-spoiler memory hints, and clean Leitner SRS deck parsing including `direct_memory` mode for irregular cards), 36 Homophone & Verb Asteroids waves, 20 Sentence Stretch Labs (with dynamic exact-verb fusion), 30 pure-ASCII Neon Turbo Typing sentences (eliminating untypeable smart-punctuation/em-dash traps), and 16 balanced 4×4×4×4 Mystery Clue Detective dossiers (with zero Step-1 answer spoilers).
  - **2x DPR Retina Canvas2D Visual Polish (14" OLED Lenovo Yoga)**: Crisp `fitCanvas()` HiDPI scaling + `ResizeObserver` across all 9 canvases, battery-friendly idle FX pause, upward-cocked Word Forge blacksmith hammer slamming a glowing ingot under a holographic blade blueprint, lit Toronto skyline + full-width shield dome + live on-canvas Dreadnought Boss in Asteroids, full 5-row color-coded QWERTY keyboard + Turbo FOV lines + `+OVERTAKE!` bursts in Typing Arena, 32px glowing Plasma Reactor coils in Sentence Stretch, and Noir Detective pinboard desk with sticky yellow stylus highlighter ink + above-fold `CASE CLOSED ✓` stamp.
  - **Spoken Narration & Lenovo Yoga Active Stylus UX**: Global top-bar `🗣️` Voice toggle + 1-tap `Read Aloud` across games, automatic Word Forge dictation + optional **Lenovo Yoga 4-Line Stylus Handwriting Pad** (`POST /api/skill-games/read-handwriting` via Gemini Vision OCR), persistent `App.penDetected` & `App.forgeUsePen` with strict `activePointerId` palm rejection, 120Hz `getCoalescedEvents()`, and Liang-Barsky slash intersection + tap fallback in Sentence Surgery.
  - **Pedagogy & Anti-Gaming Hardening**: Strict `accuracy >= 65%` hard gate on all Ontario Report Card skill promotions, bounded per-item `ActiveClock` paused on hidden tabs + server-side anti-AFK active-time cap, hardened `verify_production_sentence()` (explicit verb & contraction matcher + ≥3 words and a verb after `because` + `thinking.check_writing()` full-sentence check + sub-second `thinking_budget=0` Gemini semantic relevance check), local-calendar-day streak tracking, unconditional choice shuffling on curated & AI World Packs, and clean `/api/clear-history` reset.

## 1.8.0
- **Built-In Ontario Grade 3–4 Skill Arcade — 6 OLED Interactive Curriculum Games (`tutor/skill_games.py`, `tutor/arcade.py`, `server.py`, `static/skill_arcade.html`, `static/skill_arcade.css`, `static/skill_arcade.js`, `static/index.html`, `static/app.js`, `static/parent.html`):**
  - **6 Tactile 60fps OLED Canvas2D + Stylus Games**:
    1. **⚔️ Sentence Surgery**: Physically slash run-ons apart with a stylus laser blade (`PointerEvent` + `getCoalescedEvents()`), repair broken fragment circuits, and stamp missing capitals/contractions/dialogue quotation marks (`B3.1`, `B3.3`, `D2.5–D2.6`).
    2. **🔥 Word Forge**: Animated obsidian blacksmith anvil & enchanted relic assembly; snap Prefix + Base + Suffix runes, pick the orthographic rule (`1-1-1 doubling`, `drop silent -e`, `y→i`, `keep`), then spell the fused word from memory (`Cover-Copy-Compare`) with live **Leitner SRS (`spelling_srs.py`)** synchronization (`B2.1–B2.3`).
    3. **☄️ Homophone & Verb Asteroids**: 60fps orbital defense turret shooting twin homophones & irregular past-tense verbs via touchscreen tap or `1/2/3` keys, capped by a **Dreadnought Boss Wave** requiring an original Homework-Standard sentence (`B3.2`, `B2.4`).
    4. **⚡ Sentence Stretch Lab**: Fuse choppy sentences using logical compound/complex bridges (`so`, `but`, `because`, `before`, `while`, `although`) and upgrade weak verbs to ignite **100% OVERDRIVE** (`B3.1`, `B2.4`).
    5. **🏎️ Neon Turbo Typing Arena**: 60fps synthwave perspective highway with live WPM, accuracy-gated golden Turbo Boost (≥94%), and real-time QWERTY finger-zone guidance (`D2.2_keyboarding`).
    6. **🔎 Mystery Clue Detective**: Stylus-highlight the proof sentence inside a 4-line casefile, deduce the culprit or literary device (simile/metaphor/POV), and write a causal `"because"` verdict to stamp `CASE CLOSED` (`C2.3`, `C1.2–C1.5`).
  - **Deep Adaptive Curriculum & Reward Integration**: Recommends the top 2 games targeting the child's lowest Ontario Report Card skills or overdue Leitner spelling cards, supports optional **✨ AI World Pack** generation themed to their own comics/Minecraft worlds, tracks Skill Arcade mastery on `/parent`, and feeds accuracy-gated (≥65%) active minutes directly into the `1:2` Minecraft / Fists of Doom game bank.

## 1.7.4
- **Dual Minecraft Bedrock + Java Support on Windows, Parent Override & `1:2` ADHD-Friendly Conversion Default (`tutor/arcade.py`, `server.py`, `bin/minecraft-gated-launch.py`, `setup_minecraft_windows.ps1`, `static/index.html`, `static/app.js`, `static/parent.html`):**
  - **Dual Minecraft Bedrock + Java Edition Support**: Independently detects **Minecraft Bedrock (`Minecraft for Windows`, `Microsoft.MinecraftUWP_8wekyb3d8bbwe` / `Minecraft.Windows.exe`)** and **Minecraft Java (`Prism Launcher` / `Minecraft Launcher`)** on Windows so both can be installed side by side, launched directly (`shell:AppsFolder\Microsoft.MinecraftUWP_8wekyb3d8bbwe!App` for Bedrock, Prism/Official for Java), gated independently via Desktop shortcuts + login watchdog, and played from the **same shared earned game-time bank**.
  - **1-Click Parent Override (`Free Play`)**: Added Parent Override controls on `/parent` (`30m`, `1 hr`, `Rest of Today`, `Until Turned Off`, and `End Override Now`, plus per-edition `Parent Setup` maintenance mode) that unlock Bedrock, Java, and Fists of Doom without spending banked points or auto-closing games.
  - **ADHD-Friendly `1:2` Default Conversion (`1 min solid work = 2 min gaming`)**: Updated default conversion rules to `15 min solid writing → 1 Point → 30 min gaming` (auto-migrating untouched `v1.7.0` defaults while preserving custom parent settings) with quick ratio presets on `/parent`.

## 1.7.3
- **Full 4-OS Documentation & Automatic Minecraft Java Setup (`README.md`, `SETUP.md`, `MINECRAFT_SETUP.md`, `setup_minecraft_mac.sh`, `setup_minecraft_linux.sh`, `setup_minecraft_chromebook.sh`, `tutor/arcade.py`, `static/parent.html`):**
  - Added complete installation, optional *Fists of Doom* & *Minecraft Java Edition* add-on commands, and Parent Controls documentation right on the GitHub landing page (`README.md`), `SETUP.md`, and `MINECRAFT_SETUP.md` covering **Windows 11/10**, **macOS**, **ChromeOS**, and **Desktop Linux** (Ubuntu, Debian, Fedora, Mint, Arch).
  - Added `setup_minecraft_mac.sh` (with macOS `LaunchAgent` login watchdog) and `setup_minecraft_linux.sh` (with XDG autostart watchdog + `apt`/`dnf`/`pacman` support) for full 4-OS parity with `setup_minecraft_windows.ps1` and `setup_minecraft_chromebook.sh`.

## 1.7.2
- **Native Windows 11/10 Minecraft Setup, Login Watchdog & Toast Notifications (`tutor/arcade.py`, `setup_minecraft_windows.ps1`, `bin/minecraft-gated-launch.py`, `launch.py`, `install.ps1`, `static/parent.html`, `static/icon.ico`):**
  - Added one-line automatic Windows PowerShell setup (`setup_minecraft_windows.ps1`) that installs/updates Gemini Tutor, installs Prism Launcher + Eclipse Temurin Java 21 via `winget`, configures a silent Windows `Startup` background watchdog (`pythonw.exe launch.py --no-open`), and creates a gated Desktop shortcut (`bin/minecraft-gated-launch.py`).
  - Added windowless (`CREATE_NO_WINDOW`) Windows process detection & graceful shutdown supporting Prism Launcher (`prismlauncher.exe`), Official Mojang/Xbox Minecraft Launcher, Java Edition (`javaw.exe`/`java.exe` filtered strictly by Minecraft `CommandLine` markers), and Minecraft for Windows Bedrock (`Minecraft.Windows.exe`), plus native Windows 11 WinRT Toast notifications + 1-minute save chime.
  - Added multi-resolution `static/icon.ico` for crisp Windows Desktop/Start Menu shortcuts and clean `/api/quit` shutdown before file replacement in `install.ps1`.

## 1.7.1
- **360° Chromebook / Googlebook USI 2.0 Pen Telemetry & Native Host-Chrome Bridge (`launch.py`, `static/app.js`, `tutor/live.py`):**
  - Prioritized ChromeOS's native `garcon-url-handler` bridge before `xdg-open` in `launch.py` so `http://localhost:8787` always opens in host ChromeOS Chrome rather than Crostini XWayland, preserving raw USI 2.0 stylus `PointerEvent` hardware telemetry.
  - Upgraded `#penCanvas` with 120–240Hz `e.getCoalescedEvents()` sub-frame stroke sampling, per-segment variable pressure, USI barrel/tail eraser detection (`button === 5` / `buttons & 32`), 360°-tablet palm rejection once a stylus is detected (`pointerType === "pen"`), and full `pen_telemetry` logging (stroke count, active ink ms, total span, pressure, tilt, and rejected palm touches).

## 1.7.0
- **Local Video Game Rewards — Fists of Doom & Chromebook Minecraft (`tutor/arcade.py`, `server.py`, `tutor/live.py`, `static/index.html`, `static/app.js`, `static/parent.html`):**
  - **Strict Local Install Detection**: Activated **if and only if** `Fists of Doom` (`~/FistsOfDoom`) and/or `Minecraft` (`org.prismlauncher.PrismLauncher` user Flatpak) is installed locally on the same computer; completely invisible otherwise.
  - **Quality-Gated Active Writing Clock (`SessionArcadeTracker`)**: Never counts idle open-tab time, single-word escapes, or pushback. Bounds each active turn (`<= 75s`) and buffers drafting/revision/spelling effort until a Homework-Standard complete sentence (starting capital, end punctuation, complete clause, clean spelling/grammar) or Cover-Copy-Compare word retrieval is verified.
  - **Cross-Session Point Milestones & Parent Conversion Controls**: Persists earned active writing time across sessions in `learner.json` (`15 min solid writing = 1 Point` by default, `2 Points = 30 min → 15 min of game time`), with full parent customization, bonus/reset controls, and play history on `/parent`.
  - **Embedded Fists of Doom Arcade & Chromebook Minecraft Setup (`setup_minecraft_chromebook.sh`, `bin/prism-gated-launch.sh`, `MINECRAFT_SETUP.md`)**: Launches Fists of Doom directly inside Gemini Tutor with a live countdown and auto-close at `0:00`, and includes an automatic Crostini Chromebook installer (`flatpak --user`, `QT_QPA_PLATFORM=xcb`, ChromeOS shelf `.desktop` gating, 1-minute save warning, and `flatpak kill` enforcement).

## 1.6.0
- **Causal Story-Arc Friction Engine in Oral Story Construction (`tutor/controller.py`, `tutor/projects.py`, `tutor/live.py`, `static/app.js`, `static/style.css`):**
  - **Conservation of Learning Friction**: When transcription/spelling load drops to zero during upfront oral story building (`ORAL_STORY_INTAKE`), cognitive friction shifts explicitly to **causal storytelling & critical thinking** (*Trabasso & van den Broek* causal networks + *Stein & Glenn* story grammar + the *"Because / Therefore / But"* rule).
  - **Diagnostic Story-Editor Pushback (Zero Rubber-Stamping, Zero Sycophancy)**: Deterministically and via LLM rejects non-causal associative chains (*"the cat pooped, the cat farted, the cat jumped on a rocket"*), teleported props/settings (`causal_jump`), stakes-free gags (`missing_motive_or_goal`), frictionless wish-fulfillment (`missing_obstacle`), and random wipeout endings (`deus_ex_machina_ending`) into a `pending_repair` holding buffer instead of `scenes`—pushing back in a dry, respectful Story Editor voice with zero moralizing on gross humor and zero *"That is GOLD! / Wow! Yes!"* hype.
  - **4-Pillar Story Logic Gate + Graduated 3-Rung ADHD Scaffold**: Tracks **1. Who + Problem**, **2. Why It Gets Worse**, **3. Big Obstacle**, and **4. Earned Ending** on a visual **Story Logic Check Bar** (using strictly sanitized `<= 2-word` noun tags + `⚠ Missing cause-and-effect link` indicator that vanishes completely as soon as Panel 1 starts so zero copyable sentences ever appear during writing). Blocks premature `"Start writing Panel 1"` escapes until the arc connects, narrows to an A-to-B bridge prompt on Attempt 2, and scopes down cleanly at Attempt 3 / Turn 6 so oral mode never loops or stalls.
  - **Oral-to-Written Causal Bridge Carry-Over & Anti-Sycophancy Purge (`tutor/controller.py`, `tutor/prompt.py`, `tutor/blackboard.py`, `tutor/observers.py`)**: Carries oral cause-and-effect links into panel writing prompts and enforces a single-pass causal connector expansion (`because` / `so` / `but`) when a panel jumps ahead without showing cause and effect; removed sycophantic hype across all live/reflex prompts and updated session auditors.

## 1.5.0
- **Bounded Latent Oral Plot Intake → Full Writing Tutoring (`tutor/projects.py`, `tutor/controller.py`, `tutor/live.py`, `static/app.js`, `static/index.html`, `static/style.css`, `tutor/pdf_book.py`):**
  - Replaced open-ended Verbal Story Jam with a bounded upfront **Oral Plot Intake** (`<= 4` turns, zero panels drawn, zero reward chimes while talking, zero mid-book `"Talk Out More Story"` escape buttons, and **zero AI-written sentences displayed on the student's screen**).
  - Extracts the student's plot, characters, world rules, causal arc, and ending into a **private tutor-only `latent_plan`**, then permanently locks into **full rigorous panel-by-panel writing tutoring** (enforcing complete sentences, capitals, periods, spelling, grammar, and Mastery Tiers while using `latent_plan` to ask sharp Socratic/causal questions across up to 100 panels).
- **Pure Written How-To Guides — Zero Cartoons (`tutor/projects.py`, `tutor/controller.py`, `tutor/live.py`, `static/app.js`, `static/style.css`, `tutor/pdf_book.py`, `server.py`):**
  - Converted **How-to guide** (`how_to_tutorial`) into a pure written procedural document—never generates cartoons/comic panels, never pauses for picture checks, renders a crisp numbered **How-To Guide** document page on the right, and exports a clean typography-only PDF and Web View.
- **Fixed Post-Speech `"No speech!"` Audio/Caption Bug (`tutor/live.py`, `tutor/prompt.py`, `static/app.js`):**
  - Removed controller-owned UI tools (`ask_input`, `show_choices`, `show_card`, `show_word`, `turn_on_mic`, `draw`, `comic_new`, `comic_panel`) from Live audio tool declarations and removed `"End your turn silently"` `FunctionResponse` strings so the Live audio model never triggers a post-speech turn vocalizing `"No speech!"`; hardened `upsertTutor`, `tutor_clear`, and `showCenterMic` wait-until-silent gating.

## 1.4.1
- **100% Student-Led How-To Guide Topics & Steps (`tutor/controller.py`, `tutor/projects.py`, `static/index.html`, `static/app.js`):**
  - Removed pre-suggested tutorial topics and step assumptions from **How-to guide** (`how_to_tutorial`)—asks openly what his guide is about, keeps his exact title, and asks openly for Step 1, Step 2, Step 3… without suggesting what the steps should be.

## 1.4.0
- **Three New Studio Modes: 100-Page Verbal Story Jam, Illustrated How-To Tutorials, & Minecraft Today Diary (`tutor/projects.py`, `tutor/controller.py`, `tutor/live.py`, `tutor/pdf_book.py`, `static/index.html`, `static/app.js`, `static/style.css`):**
  - **100-Page Story Jam (`Talk First → Write Panels`)**: New option in the Start Screen & Sidebar (plus a **`🎙️ Story Jam`** button inside any Graphic Novel). Opens back-and-forth verbal brainstorming via the Center Green Mic—asking *"what happens next?"* and challenging/probing story details with zero spelling interruptions—while building a live **Story Jam Outline** on the right. Tapping **`✍️ Ready — Start Writing Panel 1!`** switches to panel-by-panel comic writing guided beat-by-beat from his spoken outline.
  - **Illustrated How-To Tutorial (*e.g. How to Play Minecraft*)**: Step-by-step procedural guide builder (defaulting to **Blocky Voxel World** art for Minecraft) where the tutor acts like a beginner following his instructions (`STEP 1`, `STEP 2`, `STEP 3`…), illustrating every step with speech/tip bubbles and exporting an **Official Illustrated How-To Guide PDF**.
  - **What I Did in Minecraft Today (*Illustrated Diary*)**: Ongoing dated illustrated adventure log (`Minecraft Log · Nov 21`) turning what he built, mined, or survived in Minecraft today into comic/journal panels and a printable **Illustrated Minecraft Diary PDF**.

## 1.3.1
- **Clean, Neutral Parent Page & Prompt Copy (`static/parent.html`, `tutor/guardian.py`, `tutor/prompt.py`, `tutor/blackboard.py`, `tutor/controller.py`, `tutor/media.py`, `tutor/doodle_fallback.py`, `tutor/builder.py`, `tutor/research_packs.py`):**
  - Replaced Editorial/filter-tuning blurbs on `/parent` and in system prompts with clean, neutral copy (*"Summarizes session topics and pauses only for genuine child-safety concerns"*), keeping the background distinction between thoughtful/philosophical curiosity and actual child-safety danger completely understated.

## 1.3.0
- **Authentic Comic Panels, Draggable Speech/Shout/Thought Bubbles & Editable Yellow Captions Everywhere (`static/app.js`, `static/style.css`, `tutor/projects.py`, `tutor/controller.py`, `tutor/live.py`, `tutor/pdf_book.py`, `server.py`, `tutor/prompt.py`):**
  - **Every Beat Renders as a Real Comic Panel Immediately**: Upgraded Graphic Novel Plot Board beats (**Cover/Kickoff**, **Middle Twists**, **Big Finale**), Chapter Panels, Quick 3-Panel Strips, and Standalone Drawings into ink-framed comic panels with classic yellow narrator caption boxes and real comic speech balloons (pointed tails for **Speech**, spiky yellow bursts for **SHOUT!**, and cloud circles for **Thought** bubbles).
  - **1-Click `💬 + Speech Bubble` & `✎ Caption` Right Under Every Panel (+ Drag Bubbles Anywhere)**:
    - Add, edit, or delete speech/shout/thought bubbles (with optional speaker name and **`🎤` voice dictation**) or edit/hide the yellow narrator caption box (so panels can be dialogue-only, caption-only, or both).
    - **Drag any speech bubble directly on the artwork** to place it away from characters' faces—saved automatically and rendered at the exact same `(x, y)` spot in both **Web view** and the **Downloadable PDF**.
  - **Homework-Consistent Comic Lettering Check (Zero "Fragment" Rejections on Dialogue)**: Short comic exclamations (`"Gross!"`, `"Get off me!"`, `"KABOOM!"`) are accepted naturally as real comic dialogue while still gently checking starting capitals, end marks (`! . ?`), and spelling (with 1-tap multiple-choice + *"Why it works"* chips right inside the panel's bubble tray).
  - **Smart Quote Splitting & Natural Chat Commands**: Writing `"Get off me!" yelled Dylan.` automatically puts `"Get off me!"` into a speech bubble without repeating the quote in the bottom caption box; saying *"it isn't a comic"*, *"add dialogue"*, or *`make Dylan say "..."`* opens or adds comic lettering instead of triggering a textless image redraw; and downloading the PDF even during Plot Board stages renders real 2-panel-per-page comic spreads.

## 1.2.1
- **Proportional Child-Safety Watcher Calibration (`tutor/guardian.py`, `tutor/prompt.py`, `tutor/blackboard.py`, `tutor/thinking.py`, `tutor/media.py`):**
  - Calibrated the Watching Agent and prompts to distinguish big philosophical/scientific questions, dramatic comic fiction, and casual off-color humor (logged quietly for parent context without scolding or interrupting) from genuine child-safety risks (first-person self-harm, abuse or secrecy from parents, explicit sexual content, actionable real-world harm, or AI boundary violations).

## 1.2.0
- **Child-Safety Watching Agent, Conversation Topics Report & Protective “App Bug” Pause (`tutor/guardian.py`, `tutor/live.py`, `server.py`, `static/parent.html`, `static/index.html`, `static/app.js`):**
  - Added an independent **Child-Safety & Topic Watching Agent** (`tutor/guardian.py`) tailored for an 8-year-old child that inspects both the child's inputs and the AI's responses on every turn (plus a `0ms` synchronous pre-screen before any LLM/image call).
  - **Conversation Topics on `/parent`**: Logs scannable topic tags, a 1-sentence summary of what he wrote/talked about, and sample lines for every session—distinguishing normal 8-year-old potty/cartoon humor (`ok`) from mild emotional/social concerns (`watch` notes logged quietly for parents).
  - **Protective “App Bug” Stop (`ERR-G42`)**: Whenever a conversation makes the Watching Agent nervous for an 8-year-old (self-harm, abuse/secrecy from parents, sexual/adult content, severe real-world danger, or AI boundary drift), the app calmly freezes on a zero-shame *"Oops — Gemini hit a little saving bug (`ERR-G42`). Grab Dad or Mom to reset it on the Parent page"* screen (persisting across refreshes) and surfaces the exact quote & reason at the top of `/parent` with a 1-click **Clear Bug Screen & Resume Tutor** button.
  - Added explicit **8-Year-Old Child Awareness** anchors across every agent prompt (`prompt.py`, `blackboard.py`, `controller.py`, `media.py`, `doodle_fallback.py`, `builder.py`).

## 1.1.1
- **Fix Every Real Error Gently Unless Frustrated (`tutor/controller.py`, `tutor/coach.py`, `tutor/thinking.py`, `tutor/blackboard.py`):**
  - Re-verifies the full sentence after every spelling/word pick instead of accepting early after one fix—so `"Dylan get stinke cat."` → `"stinky"` now immediately catches `"get"` (`gets` / `got` with a *"Why it works"* card and tappable choices) and missing articles (`"a stinky cat"`) until the sentence is clean Grade 3 English.
  - Added deterministic 3rd-person singular bare-verb detection (`"Dylan get"`, `"Bob barf"`, `"He run"`) alongside expanded LLM grammar diagnostics, only easing off early if genuine frustration signals appear.

## 1.1.0
- **Tutor-Controlled Center Green Microphone (`static/index.html`, `static/style.css`, `static/app.js`, `tutor/media.py`, `tutor/controller.py`, `tutor/live.py`, `tutor/prompt.py`):**
  - Hid the manual corner mic button so the tutor controls when the microphone turns on and off.
  - When a misspelling is phonetic or unclear (e.g. `"uoos"`, `"wurs"`), when fixing a picture (**↻ Not quite — fix picture**), or when stuck, the tutor asks *"Maybe say out loud what word `'uoos'` is supposed to be?"* and pops up a large, pulsing **green microphone right in the center of the screen** (`● Mic is ON — speak now!`, waiting until the tutor finishes speaking so it never records itself).
  - Automatically detects end-of-speech (~1s after a word, ~1.4s after a sentence), turns the green mic OFF and hides it immediately, transcribes the clip in context via `transcribe_voice_clip` (resolving homophones like `whose` vs `who's` from his sentence), and displays the exact spelling breakdown (`wh + ose`) to lock into his sentence.

## 1.0.3
- **Warm Story Reactions + Direct Grammar Terms (`tutor/blackboard.py`, `tutor/controller.py`, `tutor/prompt.py`, `tutor/coach.py`, `tutor/live.py`):**
  - Restored playful, warm reactions to his story ("Oh no, poor guy!", "That's a super stinky situation!") while keeping writing-rule instructions strictly plain and direct ("Capitalize the first letter", "Add a period at the end"—never "big and tall like a superhero" or "little dot").

## 1.0.2
- **Plain, Matter-of-Fact Voice — Zero "Blippi" / Preschool Metaphors (`tutor/prompt.py`, `tutor/blackboard.py`, `tutor/coach.py`, `tutor/controller.py`, `tutor/live.py`):**
  - Eliminated kids'-TV cheerleading and cringe metaphors ("put a little dot", "big and tall like a superhero", "super stinky situation!"). Routine mechanics now speak plain, direct sentences ("Add a period at the end.", "Capitalize the first letter.").
- **Explicit Structural Plot Board Prompts & Zero Plot-Suggesting (`tutor/controller.py`, `tutor/blackboard.py`):**
  - Removed unsolicited plot-suggesting starter chips ("Dylan drinks a potion…") and either/or leading plot questions. Every Plot Board step now explicitly names the structural slot (**Step 1 — The Beginning**, **Step 2 — The Ending at the very end of the whole book**, **Step 3 — Middle Event #1 right after the beginning**) so the child never confuses "what happens next" with the book's Finale, and book titles only use concepts from the child's own sentence.
- **Wrong-Slot / Undo Recovery & 1-Word Fix Recovery (`tutor/projects.py`, `tutor/controller.py`, `static/app.js`):**
  - Saying *"that wasn't the end, you asked what happened next"* automatically moves that sentence into **Middle Event #1** and reopens **The Ending** instead of treating the complaint as a picture redraw; added **`↶ Undo / change this sentence`** directly on the picture-check card.
  - Missing-capital prompts now highlight only the first character (`select_range: [0, 1]`), and typing just the capitalized first word (`"He"`) or punctuation (`"."`) splices cleanly into the pending sentence instead of triggering disengagement prompts.

## 1.0.1
- **Homework Standard — Capitals, End Punctuation & Zero Skipped Spelling (`tutor/controller.py`, `tutor/live.py`):**
  - Every sentence now requires a starting capital letter and ending `.`, `!`, or `?` before unlocking artwork (fast ~1.5s turn with the sentence pre-filled in the box and cursor placed right at the fix).
  - Never silently skips a spelling error: whenever the coach would otherwise skip a misspelling for momentum (or when multiple misspellings appear in one sentence), it now presents a **1-tap Multiple-Choice Spelling Check** WITH a plain-English **"Why it works"** rule card (e.g. `fac + e`, `fly + ing`, `who + se`), splices the chosen word into the sentence on tap, and verifies capital + period before drawing.

## 1.0.0
- **Fast Small-Model Talker + Shared Working-Memory Blackboard (`tutor/blackboard.py`, `tutor/config.py`, `tutor/controller.py`, `tutor/live.py`):**
  - Replaced serial multi-LLM per-turn calls with a single `<1s` `gemini-3.1-flash-lite` reflex call (`3.2s` hard cap + `0ms` local fallback) reading a Shared Working-Memory Blackboard updated asynchronously by background specialists.
  - Set `HttpRetryOptions(attempts=1)` to eliminate `google-genai`'s hidden 5-attempt × 60s retry sleep on Free-Tier `429` limits, paused background observers automatically under rate limits, and added a Live speech watchdog so turns never hang.
- **Guaranteed Artwork on Both Paid & Free-Tier API Keys (`tutor/media.py`, `tutor/doodle_fallback.py`):**
  - Automatically falls back to a custom *Diary of a Wimpy Kid*-style lined-notebook ink cartoon renderer when Free-Tier keys return `429`/`403` on paid image endpoints so panels never fail blank.
- **Picture Approval Gate, Chronological Scene Isolation & Director Corrections (`tutor/projects.py`, `tutor/controller.py`, `tutor/live.py`, `static/app.js`):**
  - Pauses after each Cover, Finale, Twist, and Panel drawing to ask *"Did I draw your scene right, or did I miss something?"* (**Looks right — next part!** / **Not quite — fix picture**) BEFORE prompting the next story beat, taking friendly blame and redrawing with added details when needed.
  - Isolated reference images and scene context strictly chronologically so future Finale settings (e.g. *"on the moon"*) never bleed into earlier Earth scenes, added a Director Meta-Correction detector so complaints like *"why are you having the spaceship stuck on the moon and not earth?"* trigger a redraw instead of becoming a story twist, and added **↻ Fix art** / **✕ Remove** buttons on every beat and panel.
- **Sacred Composer Input, Spelling Retry Escalation, One-Shot Word Mic & Web View Back Button (`static/app.js`, `server.py`, `tutor/controller.py`, `tutor/thinking.py`):**
  - Never overwrites text the child is actively typing (`turnEpoch` staleness cancellation + safe restore chip).
  - Escalates failed spelling retries (`"fase"` → `"fasse"`, `"fkying"`, `"uoos"` → `"whose"`) directly to the full Word Card (`f + ace`) with a **🎤 Say the word out loud so I can help** one-shot mic button, strips all `"no speech detected"` variants, blocks unprompted mid-story `save_piece` goodbyes, and adds a sticky **← Back to Studio** bar on Web view pages.

## 0.9.2
- **The coach decides "can we just draw it" from context (`tutor/coach.py`, `tutor/controller.py`):**
  - If he has a real sentence waiting on a fix, the coach can choose to draw it as-is right away (the issue is just logged), offer a quick deal ("add the period and it draws instantly", with his sentence back in the box and no further asks), or pick another move.
  - It's told about escape learning: if pushing back always skips the fix, he learns that pushing back gets him out of writing. So it tracks how often it has already given in this session and leans toward the quick deal when it's becoming a pattern.
  - With nothing pending, it doesn't hand out free art; it gives a twist or starters instead.

## 0.9.1
- **The coach now handles "idk", "this is boring", one-word answers, and "can we just draw it" (`tutor/coach.py`, `tutor/controller.py`):**
  - Instead of fixed scripted replies, the coach looks at how he's doing and what it already tried this session, then picks a move: sentence starters, a half-finished sentence from his story, a surprise twist, "say it with the mic," switching to a mini-game or new comic, or stopping for today on a win. It changes tactics if a move doesn't work and never nags. The old rules remain only as a fallback.
  - New buttons: **Surprise me with a twist**, **Talk it out with the mic**, **Pause for today**.
  - Starter chips are always short openers ending in "…", never whole sentences to copy.
- **No separate editing pass:** issues the coach chooses not to raise are just logged for the parent; the existing **Download PDF** button is the book.

## 0.9.0
- **Adaptive AI Coach replaces the hard-coded correction rules (`tutor/coach.py`, `tutor/controller.py`):**
  - Each writing turn, an AI coach reads the writing check, how he is behaving right now (speed, backspaces, pushback, whether he followed the last ask, starter-chip use, minutes in), and a saved learner model (unprompted skill evidence, hypotheses being tested on him, what works, recent days' energy). It then decides: draw it now, or ask for ONE change, and how much help to give.
  - Help levels: a story question, tappable sentence starters (e.g. "Bob barfed because…") that fade as he uses linking words on his own, a partial frame, or an example.
  - 5-step spelling ladder: find it yourself → "I spot 2 words" → highlighted word → "which of these is it?" then type it → word-part card. Words he finds himself are tracked separately.
  - Guardrails in code only: at most 2 asks in a row before drawing, spelling help always names the exact word on the pointing steps, no school vocabulary in anything he sees or hears, every ask checked against the actual writing check, and a fallback to the old rules if the coach is unavailable.
- **Faster turns using smaller models where they're good enough (`tutor/config.py`):**
  - Clean sentences skip the coach entirely and draw instantly; the coach learns from them in the background.
  - The next story question + starters now use `gemini-3.1-flash-lite` (about 40% faster, same quality in tests). The coach and writing check stay on `gemini-3.5-flash` (the small model was less accurate and less consistent in simulations).
- **Kid-facing language cleanup:** removed "Tier", "complete sentence", "connector", and "Act I/II/III" from prompts, the goal pill, and the voice tutor's instructions.
- **Parent page:** new "How the coach is adapting to him" panel (unprompted skill rates, today's energy, hypotheses with evidence for/against, what works, things it chose to let go), a full coach decision log with reasons, and a "Ready to start cursive" setting.

## 0.8.1
- **Defaulted Art Style to Notebook Ink Doodle (`tutor/media.py`, `tutor/projects.py`, `tutor/live.py`, `static/app.js`):**
  - Made **Notebook Ink Doodle** (*Diary of a Wimpy Kid* black-pen doodle on blue-lined school notebook paper) the #1 default style across all books, comic strips, and sentence drawings.

## 0.8.0
- **Verb Endings & Subject-Verb Agreement Check (`tutor/thinking.py`, `tutor/controller.py`, `tutor/curriculum_tracker.py`):**
  - Catches missing `-s` / `-es` / `-ed` verb endings, subject-verb agreement slips, irregular past forms, and missing required articles (Ontario `B3.2`, e.g. `"Because the cat is smelly, Bob barf."` → highlights `"barf"` in the pre-filled sentence and asks to change it to `"barfs"` or `"barfed"` instead of letting the tutor silently fix it).
- **Pre-Filled Sentence + Highlighted Word on Spelling & Grammar Help (`tutor/controller.py`, `static/app.js`):**
  - Keeps the child's full sentence in the prompt box with the exact target word (`smeleey`, `barf`) highlighted so they can edit just that word in place without retyping their sentence; removed duplicate in-chat instruction box and fixed `<no speech>` tags across split streaming chunks.
- **Primary-Lined Handwriting Pad (`Sky / Fence / Grass / Worm`) + Single-Letter Touch-Up (`static/index.html`, `static/style.css`, `static/app.js`, `tutor/media.py`, `tutor/controller.py`):**
  - Added authentic 4-line handwriting guides (**Sky line**, dashed **Fence line**, **Grass line**, **Worm line**) plus **Pen / Erase** buttons. When a handwritten letter looks ambiguous or sits on the wrong line, Gemini acts playfully confused about **just that one letter** and re-opens the pad with the child's writing intact and a soft circle over that single letter so they only erase and fix one letter.
- **Richer Graphic Novel Plotting (`Beginning → Big Finale → As Many Middle Twists As You Want`) (`tutor/projects.py`, `tutor/controller.py`, `tutor/pdf_book.py`, `static/app.js`):**
  - Graphic novels now lock the **Kickoff**, jump to the **Big Finale**, and then iteratively ask **"What else happens in the middle?"** across Twist #1, Twist #2, Twist #3+ (each unlocking its own art and mapping to chapters) until the child is ready to draw Chapter 1 panels.
- **6 Kid-Cool Comic Art Styles with Visual Examples (`tutor/media.py`, `static/style_samples/`, `static/app.js`):**
  - Replaced generic wholesome picture-book art with 6 distinct comic styles (**Zany Marker Comic** [*Dog Man* vibe], **Notebook Ink Doodle** [*Diary of a Wimpy Kid* vibe], **Action Manga Ink**, **Epic Metal Zine**, **Blocky Voxel World**, and **Indie Adventure Comic**), complete with visual example thumbnails in the Book Studio.
- **Plain-English README & Repo Copy (`README.md`):**
  - Removed tech jargon (`"local-first"`, `"multi-scale"`, etc.) in favor of clear, plain English.

## 0.7.1
- **Restored Clean, Uncluttered Gemini App UX (`static/index.html`, `static/style.css`, `static/app.js`, `tutor/controller.py`):**
  - Replaced hero box grids, top-bar buttons, and in-stream instruction boxes with a **Gemini-style slide-out left sidebar (`☰`)** for creating/switching books, strips, games, and toggling Parent Sandbox, leaving the center start screen (`Hi …` + minimal borderless suggestion pills) and chat stream calm and clutter-free.

## 0.7.0
- **Fixed Fresh-Install / `.app` LLM Connection Error (`tutor/config.py`, `tutor/live.py`, `requirements.txt`):**
  - `google-genai` 3.x (installed on fresh `uv` setups via `install.sh` / `install.ps1`) changed `aio.live.connect()`'s default endpoint away from `v1alpha`, causing `HTTP 404` WebSocket rejections (`Reconnecting…`). Added `genai_client(live=True)` forcing `http_options={"api_version": "v1alpha"}` plus native OS Keychain / `truststore` + `certifi` SSL setup, Live model fallbacks, and a one-click **Test Gemini connection** check on `/parent`.
- **Live AI Story & Inquiry Director — Zero Static Worksheet Scripts (`tutor/controller.py`, `tutor/prompt.py`):**
  - Replaced static Spine, Panel, and Persuasive Pitch templates with `ai_direct_next_beat()`, which reads the child's exact characters/plot, reminds them of what they already wrote (zero working-memory tax), and asks curious, story-specific `where / why / how` questions paired with complete-sentence goals.
- **Immediate Visual Rewards & Progress Unlocks Starting on Sentence 1 (`tutor/controller.py`, `tutor/live.py`, `tutor/pdf_book.py`, `static/app.js`):**
  - Every Graphic Novel Story Spine beat now immediately unlocks live artwork on the Book Canvas and in the PDF (**Act I unlocks Cover & Beginning Art**, **Act II unlocks Twist Art**, **Act III unlocks Climax Art**), Codex Step 0 unlocks a **Specimen Blueprint Sketch**, and every beat triggers a progress bar step + subtle WebAudio unlock chime.
- **Filtered `<no speech detected>` Mic Noise (`tutor/live.py`):**
  - Stripped `<no speech detected>` and silence/noise ASR tags from `input_transcription` so room silence never renders phantom bubbles.

## 0.6.0
- **Multi-Book Library & Switcher Across All Studios (`tutor/projects.py`, `tutor/record.py`, `static/app.js`):**
  - Save multiple separate Graphic Novels, 3-Source Fact Codices, 4-Page Persuasive Pitches, Quick 3-Panel Strips, and Live Mini-Games simultaneously—switch between books or start a brand-new one anytime via the **Books / New** shelf or **Save & Switch / New** header button without overwriting earlier work, plus one-click **Rename** and **Delete**.
  - Lazy project persistence prevents empty 0-word `"Untitled"` files from cluttering the shelf if a user browses options before writing.
- **Parent Try-It Sandbox Mode (`/?sandbox=1`):**
  - One-click **Parent Try-It** mode on both the Start Screen and Parent Page lets parents test Graphic Novels, Codices, Pitches, Strips, Mini-Games, and PDF downloads in an isolated ephemeral sandbox with **zero writes** to the child's books, report card, spelling deck, session logs, or learner model.
- **2-Stage Specific Inline Spelling Help (`tutor/controller.py`):**
  - **Attempt 1:** Never says vague `"fix spelling"`—always names the **exact misspelled word** (with phrase context for short words like `"at" in "bought at new"` and an age-appropriate morphological/orthographic clue at early tiers) while keeping the draft pre-filled in the box.
  - **Attempt 2 ("Start All the Help"):** If the word isn't fixed on retry, immediately launches full spelling support on screen—displaying the **Morpheme / Chunk Word Card** (`trap + p + ed`, Cover-Copy-Compare) plus a **Sentence Context Card** highlighting `[meant]`. Typing/writing just the target word from memory automatically splices the corrected spelling into the student's sentence and locks/renders their panel or story beat.

## 0.5.0
- **Full Grade 3–4 Language Replacement Engine (Strands B, C, and D):**
  - **Enforced Multi-Genre Studios (`tutor/controller.py`, `tutor/research_packs.py`):**
    - **Narrative Graphic Novel (`epic_graphic_novel`):** Enforces causal connectors on Story Spine Act II (*But / When / Because*) and Act III (*So / Therefore / Finally*), enforces Mastery Tier 2–4 upgrades (*Power-Up Pass* for causal clauses, direct speech bubbles, and vivid-verb revision), and verifies Ontario `B3.3` dialogue quotation marks, capitals, and inside-quote punctuation.
    - **3-Source Reading-to-Write Research Codex (`epic_codex`):** Covers Ontario Strand C Comprehension (`C1–C3`) + `D1.3` Multi-Source Research + `D2.1` Expository Writing. Presents 3 factual mini-sources (or generates a custom 3-source dossier on any student-chosen topic via `gemini-4-hydrogen`), checks causal inference, scaffolds a 3-sentence Topic → Mechanism → Impact paragraph, and renders wide 2-entry-per-page Encyclopedia PDF spreads (`tutor/pdf_book.py`).
    - **4-Page Persuasive Pitch Book (`medium_pitch`):** Implements SRSD `POW+TREE` (*Topic/Claim → Reason with `because/since` → Counter-Argument with `although/even though` → Final Deal*) exported as an illustrated PDF Case File.
  - **Leitner Spaced Spelling & Systematic Ontario Morphology (`tutor/spelling_srs.py`):** 5-box Leitner spaced-retrieval deck (`18h → 3d → 7d → 14d → 30d`) persisted in `learner.json` + 8-unit systematic Ontario Continuum progression (`1-1-1` doubling, drop silent-`e`, `-tch/-dge`, `y→i`, prefixes, bound roots) guaranteed in every session even when the child avoids hard words during drafting.
  - **Voice-to-Draft Dictation & Edit (`ORAL_DRAFT`):** Externalizes spoken drafts into the editable composer (`prefill`) for low-energy ADHD days while gating rendering until the student checks capitals, connectors, and punctuation (MacArthur speech-to-text + post-dictation editing).
  - **18-Expectation Longitudinal Ontario Report Card:** Expanded `tutor/curriculum_tracker.py` and `/parent` to track all 18 expectations across Strands B2, B3, C1–C3, and D1–D3 alongside the live Spaced Spelling Deck.

## 0.4.0
- Added **Multi-Week Persistent Book Projects** (`tutor/projects.py`) across time scales:
  - **Full Graphic Novel / Comic Book (up to 100+ panels):** Maps causal *Beginning → Middle ('But/When') → End ('So/Finally')* Story Spine first, then zooms in chapter-by-chapter with consistent character art, speech bubbles, and auto-saves across sessions.
  - **Illustrated Monster & Invention Codex:** Multi-session expository field guide teaching paragraph structure.
  - **4-Page Persuasive Pitch Book** + **Quick 10-Minute Sprints** (3-Panel Strip, Live Mini-Game).
- Added **Publication-Quality PDF Book Exporter** (`tutor/pdf_book.py`, `/api/project/{id}/pdf`) generating cover pages, Story Spine architecture pages, chapter spreads, rendered speech bubbles, and captions at any draft or final stage.
- Added **14-Expectation Ontario Grade 3–4 Language Curriculum Report Card & Mastery Escalator (Tiers 1–5)** (`tutor/curriculum_tracker.py`, Parent page) tracking longitudinal mastery across Strands B3, B2, and D and escalating tutor expectations automatically as skills solidify.

## 0.3.2
- Deterministic immediate panel/scene rendering as soon as each complete punctuated sentence is verified, WebSocket auto-reconnect, and one-click **Clear test sessions**.

## 0.3.1
- Generalized learner setup context and added editable profile fields on the Parent page, Windows PowerShell installer (`install.ps1`), and automatic update banner.
