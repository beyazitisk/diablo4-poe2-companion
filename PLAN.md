# Diablo IV Build Companion — Development Plan

> **Product Focus:** A lightweight, ToS-safe, beginner-friendly Diablo IV companion that tells you *what to keep*, *how to craft it safely*, *what to farm/gamble next*, and *where to find missing build items* — without becoming a heavy platform.

---

## Quick Reference: How Build Checking & Loading Works Today

### How an item is checked (`src/d4companion/builds/evaluator.py`)
1. **Non-gear check:** Gems immediately return `IGNORE`.
2. **Slot lookup:** Looks up the item's slot (`helm`, `chest`, `gloves`, `pants`, `boots`, `amulet`, `ring`, `one_handed_weapon`, `two_handed_weapon`, `offhand`) in the active YAML profile. Missing slot rules return `UNKNOWN` (never guesses).
3. **Target Unique check:** Fuzzy-matches Unique/Mythic names against `preferred_uniques` (plus optional `min_aspect_value`). Off-build Uniques return `SALVAGE`.
4. **Item Power & Rarity gate:** Checks `min_item_power` and `min_rarity` for that slot.
5. **Affix & Aspect matching:** Compares normalized affixes (`core` / `high` / `useful`) and `preferred_aspects`:
   - `>= min_matches_keep` → **`KEEP`**
   - Exactly 1 affix short + rerollable unwanted affix → **`ENCHANT`** (with explicit reroll hint)
   - Low affix match, but carries a desired Legendary Aspect → **`ASPECT`**
   - Otherwise → **`SALVAGE`**

### How to load or add builds
- Place any `.yaml` / `.yml` / `.json` build profile in `builds/` (template: `builds/barbarian_earthquake_berserker.yaml`).
- **Live overlay:** Right-click the `D4` system tray icon → **Active Build** → select a build (or **Reload Builds**).
- **Startup flag:** `.\.venv\Scripts\python.exe -m d4companion.overlay --build builds\your_build.yaml`
- **CLI:** `.\.venv\Scripts\python.exe -m d4companion.cli "screenshot.png" --build builds\your_build.yaml`

---

## Completed Foundation (Phases 0–5)
- [x] **Phase 0:** OCR benchmark (`WinRT` ~72 ms / 49 MB default + `RapidOCR D4 ONNX` 100% accuracy fallback; dropped PaddleOCR).
- [x] **Phase 1:** Full-screen & cropped tooltip detector (including negative rejection, Compare View support, cursor ROI).
- [x] **Phase 2:** Versioned `Item` schema (`v1.0`), affix catalog + `rapidfuzz` normalizer, layout/color-aware parser.
- [x] **Phase 3:** YAML/JSON build loader, transparent evaluator, 2 Barbarian build profiles, CLI.
- [x] **Phase 4:** Win32 click-through PySide6 overlay, `mss` capture, zero-CPU Win32 global hotkey (`F2`), system tray switcher.
- [x] **Initial Git Commit & Push:** Clean repository committed and pushed to `https://github.com/beyazitisk/diablo4-poe2-companion` (`main`).
- [x] **Task 1:** Per-slot build suggestions, curated Boss/Dungeon/Obol drop-source catalog (`drop_sources.yaml`), and safe-order Crafting Coach (`TEMPER → ENCHANT → IMPRINT → SOCKET → MASTERWORK`).
- [x] **Task 2:** Equipped Gear Ledger (`character_gear.json`) with automatic `EQUIPPED` recording, `UPGRADE / SIDEGRADE / DOWNGRADE` deltas, and duplicate single-element resistance warnings.
- [x] **Task 3:** Build Progression Stages (`Starter / Ancestral / Endgame`) with Greater Affix gates and 1-click tray switcher.
- [x] **Task 4:** Compare View dual-column overlay (`EQUIPPED` vs `NEW ITEM`) with head-to-head comparison banner.
- [x] **Task 5:** Build Importer (`import-build` CLI + tray `Import Build...` dialog) supporting URLs, pipe tables, and pasted plain-text/JSON guides.
- [x] **Task 6:** On-demand **Audit My Build** popup (and `audit` CLI) showing Best Obol Gambling Slot, Boss/Dungeon farm list for missing Uniques & Aspects, and unfinished crafting steps.
- [x] **Task 7:** Opt-in **Fast Town Triage Mode** (hover-idle scan + frame-hash dedup + compact pill + audio chime on Keep/Enchant/Aspect) and portable Windows PyInstaller spec (`d4companion.spec`).

---

## Completed Task Details (Reference)

### Task 1 — Per-Slot Build Suggestions, Drop-Source Guide & Crafting Coach
**Goal:** Help beginners immediately understand *what the build wants in that slot*, *where to farm it*, and *what crafting step to do next without bricking the item*.

- **Drop-source catalog (`src/d4companion/data/drop_sources.yaml`):**
  - Curated lightweight lookup for Diablo IV **Target Uniques & Mythics** (which Lair Boss drops them — e.g. Grigoire, Varshan, Beast in the Ice, Lord Zir, Duriel, Andariel, Harbinger/Urivar — plus summoning materials/activity) and **Aspects** (exact Dungeon + Region if Codex-unlockable, or World Drop + best Obol gambling slot like Gloves/Offhand/Rings).
  - Supports inline override in any build YAML (`source: "Echo of Duriel / Andariel"`).
- **Build schema expansion (`builds/schema.py`, `builds/loader.py`):**
  - Add per-slot beginner guidance: `recommended_tempers`, `recommended_gems`, `masterwork_targets`, and `slot_notes`.
- **Step-by-step Crafting Coach (`builds/evaluator.py`):**
  - Inspect the item's parsed state (`tempers`, `is_enchanted`, `aspect.is_imprinted`, `quality`) and produce a clear **next safe crafting action** on `KEEP` / `ENCHANT` items:
    1. *Temper first* (before spending gold on Enchanting!) with exact Temper suggestions.
    2. *Enchant* the exact unwanted affix → target priority affixes.
    3. *Imprint* the build's recommended Aspect (with drop/dungeon source if missing).
    4. *Masterwork* and which stat to aim crits on.
- **Overlay card update (`overlay/overlay_window.py`):**
  - Always show a compact **"Build Target for \<Slot\>"** section (target Unique/Aspect + where it drops, top affixes, recommended Tempers/Gems) and the **Next Crafting Step** callout.

---

### Task 2 — Equipped Gear Ledger (Real Upgrade vs Downgrade)
**Goal:** Know whether a new drop is actually *better than what you currently wear*, without needing Shift-Compare every time.

- **Local gear memory (`src/d4companion/state/gear_ledger.py`):**
  - Auto-save any scanned `EQUIPPED` item into a local per-character/per-build file (`character_gear.json`, gitignored).
  - Track scan timestamp per slot (e.g. `"vs Equipped (scanned 1h ago)"`).
- **Upgrade comparison (`builds/evaluator.py`):**
  - When scanning a non-equipped drop, compare it against the saved equipped item in that slot:
    - Verdict delta: **`UPGRADE` / `SIDEGRADE` / `DOWNGRADE`** with concrete reasons (e.g. `+1 core affix`, `+1 GA`, `+42 Strength`, `+110 DPS`, or `"Equipped item is already 3/3"`).
  - Basic build-wide duplicate awareness (e.g., flag redundant single-element Resistance if already stacked on multiple equipped pieces).
- **Tray controls:** Option to view or reset the saved Equipped Gear Ledger.

---

### Task 3 — Build Progression Stages (`Starter → Ancestral → Endgame`)
**Goal:** Avoid rejecting good early-game upgrades or hoarding late-game junk as your character climbs from leveling through Torment 1–4.

- **Stage support in build YAML (`builds/schema.py`, `builds/loader.py`):**
  - Allow optional `stages` inside a single build YAML (`starter`, `ancestral`, `endgame`) that override `min_item_power`, `min_rarity`, `min_matches_keep`, required Greater Affixes (`min_ga`), and budget Aspect alternatives when target Uniques aren't owned yet.
- **Tray stage switcher:**
  - Right-click `D4` tray icon → **Build Stage** (`Starter` / `Ancestral` / `Endgame`) — instant switch with no file editing.
- Update shipped Barbarian profiles with clean `starter` and `endgame` stages.

---

### Task 4 — Compare View Dual-Card Overlay
**Goal:** Full support for Diablo IV's Shift-Compare view (two tooltips side by side: Equipped vs Candidate).

- **Dual-item evaluation (`pipeline.py`, `builds/evaluator.py`):**
  - Detect both tooltips cleanly (`max_tooltips=2`), identify which is `EQUIPPED` and which is the candidate, and compute a direct head-to-head comparison delta.
- **Dual-card overlay UI (`overlay/overlay_window.py`, `overlay/app.py`):**
  - Render a clean comparison card (or dual cards) with a clear **UPGRADE / SIDEGRADE / DOWNGRADE** header and side-by-side stat/affix diff without covering either in-game tooltip.
- Add automated regression tests for Compare View evaluation and rendering.

---

### Task 5 — Build Importer (Planner URL / Paste → Editable YAML)
**Goal:** Load community builds in seconds without hand-writing YAML.

- **Importer (`src/d4companion/builds/importer.py`):**
  - Support importing from **Maxroll**, **Mobalytics**, and **D4Builds** planner links, plus a reliable **paste text / JSON fallback** when a site uses heavy client-side JS or blocks automated fetches.
  - Normalize imported affixes through `affix_catalog.py` (`rapidfuzz`), map Uniques/Aspects to our drop-source catalog, and flag any unrecognized entries cleanly.
  - Export to a readable, hand-editable `builds/<build_id>.yaml`.
- **CLI & Tray integration:**
  - CLI: `python -m d4companion.cli import-build <url_or_file>`
  - Tray: **Active Build → Import Build...** dialog that imports, reloads, and activates the new build immediately.

---

### Task 6 — Whole-Character Audit ("What to Farm & Gamble Next")
**Goal:** Give beginners a clear, on-demand checklist of what to focus on next to make their character stronger.

- **On-demand Audit popup (triggered from tray → `Audit My Build` — NOT an always-on dashboard):**
  - Reads your saved **Equipped Gear Ledger** against your active build & stage and shows:
    - **Missing Target Uniques & Aspects** → exact **Boss / Dungeon / Event** to farm them!
    - **Best Obol Gambling Slot right now** (identifies your weakest equipped slot, e.g. *"Gloves: 1/3 core affixes — spend Obols on Gloves next"*).
    - **Unfinished Crafting Alerts** (missing Tempers, empty Sockets, un-upgraded Quality/Masterworking, or un-imprinted Aspects).

---

### Task 7 — Phase 5 Polish: Fast Town Triage Mode & Distribution
- **Fast Town Triage Mode (opt-in, OFF by default):**
  - Toggleable via tray or secondary hotkey (e.g. `F3`); only active when Diablo IV is focused.
  - Scans automatically when the mouse pauses for ~350–500 ms over an item (with frame-hash deduplication so the same tooltip is never rescanned twice).
  - Compact verdict pill + optional soft audio ping on `KEEP` / `ENCHANT` / `ASPECT` (silent on `SALVAGE`) for 10-second bag sweeps.
- **Live edge-case hardening & multi-res:**
  - Validate 1440p/4K scaling and add real captured Greater Affix (`*`) and Tempered tooltips to `tests/`.
- **Portable Windows build:**
  - PyInstaller single-folder spec (`d4companion.spec`) bundling the tray overlay + `builds/` + drop-source data for double-click launch without PowerShell.

---

## Explicit Non-Goals (Keeping the App Safe & Lightweight)
- **No auto-clickers, auto-salvagers, DirectX hooks, or memory reading** — 100% read-only screen capture and native click-through overlay (Blizzard ToS-safe).
- **No full DPS simulator or Paragon board planner** — leave complex seasonal bucket math to Maxroll/D4Builds.
- **No heavy always-on dashboard window** — tray icon + click-through overlay + on-demand audit popup only.
