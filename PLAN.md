# Diablo IV Build Companion — Next Session Plan

## Quick Reference: How Build Checking & Loading Works Today

### How an item is checked (`src/d4companion/builds/evaluator.py`)
1. **Non-gear check:** Gems immediately return `IGNORE`.
2. **Slot lookup:** Looks up the item's slot (`helm`, `chest`, `gloves`, `pants`, `boots`, `amulet`, `ring`, `one_handed_weapon`, `two_handed_weapon`, `offhand`) in the active YAML profile. If the slot is missing from the build, it returns `UNKNOWN` instead of guessing.
3. **Target Unique check:** On Unique/Mythic items, fuzzy-matches the item name against `preferred_uniques` (and checks optional `min_aspect_value`). Off-build Uniques return `SALVAGE`.
4. **Item Power & Rarity gate:** Checks `min_item_power` and `min_rarity` for that slot.
5. **Affix & Aspect matching:** Compares each normalized affix key against the slot's `affixes` list (`core` / `high` / `useful`) and checks `preferred_aspects` phrases:
   - `>= min_matches_keep` → **`KEEP`**
   - Exactly 1 affix short + rerollable unwanted affix → **`ENCHANT`** (with explicit reroll suggestion)
   - Low affix match, but carries a desired Legendary Aspect → **`ASPECT`**
   - Otherwise → **`SALVAGE`**

### How to load or add builds
- Drop any `.yaml` / `.yml` / `.json` build file into `builds/` (using `builds/barbarian_earthquake_berserker.yaml` as a template).
- **Live overlay:** Right-click the `D4` system tray icon → **Active Build** → pick a build (or click **Reload Builds** after adding/editing a file).
- **Startup flag:** `.\.venv\Scripts\python.exe -m d4companion.overlay --build builds\your_build.yaml`
- **CLI:** `.\.venv\Scripts\python.exe -m d4companion.cli "screenshot.png" --build builds\your_build.yaml`

---

## Planned Tasks (To Run Next Session)

### 1. Initial Git Commit
- Confirm `.gitignore` excludes local screenshots (`test-images/`), `.venv/`, `debug-captures/`, and benchmark outputs (`benchmark/crops/`, `benchmark/results/`, `benchmark/models/`).
- Decide whether to keep `benchmark/*.py` tracked or ignored.
- Make the clean initial commit on `main` covering `pyproject.toml`, `.gitignore`, `PROJECT.md`, `PLAN.md`, `models/`, `builds/`, `src/`, and `tests/`.

### 2. Slot-Specific Armor & Weapon Suggestions in the Overlay
- **Goal:** Whenever you scan any armor/weapon piece (even a `SALVAGE` or `ENCHANT` item), always show what your active build specifically wants in that slot.
- **Schema update (`src/d4companion/builds/schema.py` & `loader.py`):**
  - Extend `SlotRules` with optional structured recommendations:
    - `recommended_aspect` / `preferred_aspects` summary
    - `recommended_tempers` (e.g., `["Earthquake Size", "Damage while Berserking"]`)
    - `recommended_gems` (e.g., `["Ruby (+Strength)"]`)
    - `slot_notes` (concise human tip for that piece of armor/weapon)
- **Evaluator & Overlay update (`evaluator.py`, `overlay_window.py`):**
  - Include a `slot_recommendation` block in `EvaluationResult`.
  - Render a compact **"Build Target for \<Slot\>"** section on the overlay card showing:
    - Target Unique or Aspect (if any)
    - Top priority affixes for that slot
    - Recommended Tempers & Gems/Runes (when defined in the build)
    - Slot note/tip
- Update `builds/barbarian_earthquake_berserker.yaml` and `builds/barbarian_whirlwind_bleed.yaml` with full per-slot suggestions and add tests.

### 3. Phase 5 — Compare View Dual-Card Overlay
- **Goal:** Support Diablo IV's Shift-Compare view (two tooltips side by side: Equipped vs New item).
- **Detector + Pipeline (`tooltip_detector.py`, `pipeline.py`):**
  - Already supports `max_tooltips=2`; add explicit `compare_items(equipped, candidate, build)` logic that compares matched priority affixes, Greater Affixes, DPS/Armor, and Item Power between the two scanned items.
- **Overlay UI (`overlay_window.py`, `app.py`):**
  - Render **dual side-by-side cards** (or a stacked comparison card with an **UPGRADE / SIDEGRADE / DOWNGRADE** verdict banner comparing Candidate vs Equipped).
  - Position cleanly so neither in-game tooltip is covered.
- Add tests using real/composed Compare View screenshots.

### 4. Phase 5 — Build Importer (Planner URL / Paste → YAML)
- **Goal:** Let you load real community builds quickly without hand-writing YAML.
- **Importer module (`src/d4companion/builds/importer.py`):**
  - Support importing from **Maxroll**, **Mobalytics**, and **D4Builds** planner links (or pasted build text/JSON fallback when a site blocks scraping/JS).
  - Map imported affix names through `affix_catalog.py` (`rapidfuzz`) into canonical keys automatically, flagging any unrecognized affixes clearly instead of silently dropping them.
  - Save the result as a clean, editable `builds/<build_id>.yaml` file.
- **CLI & Tray integration:**
  - CLI command: `python -m d4companion.cli import-build <url_or_file>`
  - Tray menu item: **Active Build → Import Build...** (simple input dialog for URL or pasted text → auto-reloads and selects the imported build).

### 5. Phase 5 — Polish & Distribution
- **Auto-scan on hover idle (optional toggle):** Off by default; when enabled in tray, triggers a lightweight scan only after the cursor stays stationary for ~400–600 ms inside Diablo IV (with frame-hash deduplication so the same tooltip isn't rescanned repeatedly).
- **Multi-resolution & live edge cases:** Verify scaling at 1440p/4K and add real screenshots of Greater Affix (`*`) and Tempered items to `tests/` once captured live in-game.
- **Portable Windows distribution:** PyInstaller single-folder spec (`d4companion.spec`) bundling the tray overlay + `builds/` (+ optional ONNX model) for double-click launch without opening PowerShell.
