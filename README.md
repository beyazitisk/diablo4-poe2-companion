# SanctumForge — Diablo IV & Path of Exile 2 Build Companion

A **lightweight, dual-mode, beginner-friendly, 100% ToS-safe** in-game build companion for **Diablo IV** and **Path of Exile 2** on Windows — sharing one sleek **Sanctuary Obsidian** Control Center, adaptive System Tray icon (`D4` / `P2`), automatic foreground game detection (`Auto / Diablo IV / Path of Exile 2`), 1-Click Browser Bookmarklet bridge, and full **English / Türkçe** coaching!

> **User Manuals:** **[Türkçe Kullanma Kılavuzu (`USER_GUIDE_TR.md`)](USER_GUIDE_TR.md)** • **[English User Guide (`USER_GUIDE_EN.md`)](USER_GUIDE_EN.md)**

> **100% Read-Only & Safe (Blizzard & GGG ToS Compliant):** Works strictly via screen capture + OCR (Diablo IV) or passive read-only `Ctrl+C`/`Ctrl+Alt+C` clipboard reading (Path of Exile 2) + non-activating click-through overlays. Zero memory reading, zero DLL/DirectX injection, zero game file edits, and zero automated clicks or keypresses.

---

## Path of Exile 2 Mode Highlights (`PoE 2`)

- **Instant `Ctrl+C` / `Ctrl+Alt+C` Passive Clipboard Evaluation (< 5 ms, 100% Exact):** Hover any item or Waystone in Path of Exile 2 and press PoE 2's built-in **`Ctrl+C`** (or **`Ctrl+Alt+C`** for exact **Prefix `X/3` / Suffix `Y/3`** counts & **Tier `T1–T10`** badges!) for an instant click-through verdict card (`KEEP` / `CRAFT` / `TRADE` / `SALVAGE BENCH` / `DISENCHANT` / `VENDOR`).
- **No-Scouring Permanent Crafting Coach:** Because PoE 2 has **no Orb of Scouring**, warns before slamming Exalted Orbs when Prefixes or Suffixes are already 3/3 full, recommends safe **Transmutation/Augmentation (Greater/Perfect) → Essence → Regal → Exalt → Artificer's Orb + Runes/Soul Cores → Distilled Emotion Amulet Anoint → Omen steering**, and separates **Salvage Bench** (Quality/Sockets) from **Disenchant** (junk Rares).
- **Waystone Danger & Juice Analyzer:** Press `Ctrl+C` on any Waystone to instantly catch build-killing mods (*Elemental Penetration, -Max Resistances, Less Recovery, Extra Chaos, Burning Ground*) before losing portals or XP.
- **Cross-Build PoE 2 Trade Alerts (`HIGH TRADE VALUE`):** Flags jackpot drops (*+Skill Levels, 30–35% Move Speed Boots, High Spirit, 450+ DPS Weapons, 90%+ Tri-Res / Chaos Res, Multi-T1*) even when off-build, plus 1-click official PoE 2 Trade lookup.
- **4-Source PoE 2 Build Importer & Official `.build` Sync:** Import from **Path of Building 2 (`PoB2`) export codes / `pobb.in` / XML**, official GGG **`.build`** JSON files (`Documents\My Games\Path of Exile 2\BuildPlanner\`), or **Maxroll PoE 2 / Mobalytics PoE 2** via the 1-Click Bookmarklet — plus 3 bundled starter builds (*Lightning Arrow Deadeye*, *Spark Archmage Stormweaver*, *Earthshatter Titan*).
- **PoE 2 In-Game Panels (`F4` & `F5`):** **`F4`** opens the **Skill Gems, Support Links & Spirit Budget Calculator**; **`F5`** opens **Passives, Ascendancy Trial Order (2→4→6→8), Amulet Anoint & Atlas Priorities** with 1-click `.build` export!
- **Campaign Permanent Bonuses & 75% + Chaos Survival Checker:** Track all mandatory Act 1–3 & Cruel permanent `+Spirit` (+100), `+10% Resistance`, and `+2 Weapon Set Passive` bosses, check **75% Elemental + Chaos Res / Spirit / STR-DEX-INT** gaps, and browse the bilingual **Pinnacle Boss Ladder & PoE 2 Glossary**.

---

## Diablo IV Mode Highlights (`D4`)

### Loot Evaluation & In-Town Crafting Coach
- **Instant Tooltip Scanning (~75 ms, ~50 MB RAM):** Uses Windows Native **WinRT OCR** by default, with an optional **RapidOCR + Custom Diablo IV ONNX** backend (`100%` accuracy fallback).
- **Full-Screen & Shift-Compare Detection:** Detects single tooltips anywhere on screen as well as side-by-side **Shift-Compare** tooltips (`EQUIPPED` vs `NEW ITEM` head-to-head upgrade card).
- **Beginner-Proof NPC & Shop Tab Crafting Coach:** Enforces the safe Diablo IV crafting order so beginners never brick items by Enchanting before Tempering, naming the exact **NPC + Tab + Material**:
  1. **Blacksmith → Tempering tab** *(first, using Tempering Manuals)*
  2. **Occultist → Enchant Item tab** *(exact unwanted affix → suggested target affix)*
  3. **Occultist → Imprint Aspect tab** *(target Aspect + exact Dungeon/Obol source)*
  4. **Jeweler → Add Sockets tab** *(Scattered Prism + recommended Gem/Rune)*
  5. **Blacksmith → Masterworking tab** *(Obducite + priority crit targets)*
- **Smart Town Return Checklist:** Automatically aggregates scanned bag items during your play session into an NPC-grouped checklist (*Blacksmith / Occultist / Jeweler*) so town runs take seconds.
- **Equipped Gear Ledger (`UPGRADE` / `SIDEGRADE` / `DOWNGRADE`):** Automatically remembers your scanned equipped gear per build & **per-character profile** (`Default`, `Season Rogue`, etc.), tracks twin slots independently (`Ring 1/2`, `1H Weapon 1/2`, `2H Bludgeoning/Slashing`), compares new drops against what you wear, and warns about duplicate elemental resistances.
- **Cross-Build High Trade Value Alert (`HIGH TRADE VALUE`):** Flashes a purple trade alert (even on `SALVAGE` items!) when a drop rolls billion-gold cross-build combos (**2GA+ Uniques**, **3GA+ Ancestrals**, **GA CDR / Double-Passive Amulets**, **2GA Meta**) so you never accidentally salvage a jackpot drop.
- **Live Codex of Power Roll Tracker (`+X% Upgrade!`):** Tracks your highest scanned Aspect rolls in `codex_rolls.json` and flashes a blue upgrade badge whenever a drop improves your Codex roll.
- **Build Progression Stages & Lv 1 → 60 → Torment 4 Roadmap:** Switch between **Starter**, **Ancestral**, and **Endgame** stages from the tray, and track 8 checkable progression milestones right in Control Center Overview.
- **In-Game `F3` Quick Hover Auto-Scan (Opt-in Town Triage):** Press **`F3`** right inside Diablo IV to toggle passive hover-idle scanning (0% automated input) with your choice of **Compact Badge** or **Full Detailed Card** plus audio pings.
- **Character Stats Panel (`C`) Live OCR Cap Reader:** Click **`Scan Character Panel (C)`** in Control Center to auto-OCR live **Armor, 5 Elemental Resistances, Max Life, Crit Chance, Attack Speed, and CDR** into the Torment 1–4 Survival Cap Checker.
- **1-Click Browser Bookmarklet & Localhost Bridge (`127.0.0.1:18444`):** Copy the Bookmarklet from Control Center once, then click it on any open **Maxroll / D4Builds / Mobalytics** tab in your own browser to import straight into the companion in 1 click (zero Cloudflare bypass).
- **Multi-Resolution (1080p / 1440p / 4K / 21:9 Ultrawide) & Windows DPI Calibration:** Per-Monitor-V2 DPI awareness + height-adaptive tooltip detection.

### Skill Tree & Paragon Assistants (Zero Alt-Tab!)
- **Skill Tree Distribution Helper (`F4`):** Dockable always-on-top checklist showing your exact **6-slot Action Bar**, **Class Mechanic** (e.g., Barbarian Technique & Arsenal assignments), cluster-by-cluster skill points (`Basic → Core → Defensive → Brawling → Ultimate → Key Passive`), upgrades, 1-line beginner *why* notes, and persistent checkmarks (`character_progress.json`).
- **Paragon Board & Glyph Helper (`F5`):** Interactive Board Stepper (`Board 1 → 5`) displaying exact **Board Rotation (`0° / 90° / 180° / 270°`)**, **Socketed Glyph**, **Legendary & Rare Nodes**, a live **rotated 21×21 visual Mini-Map**, Diablo IV's **`Ctrl + Left Click` auto-pathing tip**, and a persistent **Pit Glyph Leveling Tracker (`15 → 46 → 100`)**.
- **Automatic Maxroll Skill & Paragon Extraction:** Importing any Maxroll guide/planner URL automatically extracts all gear slots, Skill Bar, Skill Tree points & upgrades, all 5 Paragon boards with exact 21×21 node coordinates/rotations/glyphs, Mercenaries, and Talisman/Charms!

### Granular Base-Game (No-DLC) vs Expansion Support
- **Defaults to `Base Game Only (No DLC)`** — with independent tray toggles for **`Vessel of Hatred`** and **`Lord of Hatred`** saved in `user_settings.json`.
- **Deep No-DLC Alternative Engine:** When a build references DLC-only content while you don't own the expansion, the companion suggests concrete Base-Game replacements across **every system**:
  - **DLC Skills & Classes:** *Spiritborn / Warlock / Mighty Throw / Familiar / Dance of Knives / Stone Burst / Soulrift* → Base-Game class/skill swaps right in the Skill Tree Helper.
  - **DLC Uniques & Runewords:** *Shroud of False Death*, *Heir of Perdition*, *Igni+Gar*, *Cir+Mot*, *Bac+Tec*, etc. → Base-Game Unique/Aspect & class/slot-matched **Base-Game Gems** (`Ruby`/`Topaz`/`Emerald`/`Sapphire`/`Diamond`/`Skull`).
  - **DLC Farming Activities:** *Kurast Undercity* & *Dark Citadel* → **Infernal Hordes (Scrolls of Restoration + Obducite)**, **Nightmare Dungeons**, **Helltide**, **Tree of Whispers**, and **Base Lair Bosses**.
  - **DLC Buffing Systems:** *Mercenaries / Reinforcements* & *Talisman / Charm Sets* → **Alchemist Elixirs + stacking 3 Incenses**, **Base Gems**, and **Level 46+ Pit Glyphs**.
  - **DLC Affix Modification & Mythic Crafting:** *Horadric Cube* & *Jeweler Rune-Targeted Mythic Crafting* → **Blacksmith Tempering + Occultist Enchant + Infernal Hordes Scrolls + Blacksmith 2-Spark Mythic Cache**.
  - **DLC Trading Economy:** *Rune Trading* → **Boss Summoning Materials (Living Steel / Exquisite Blood / Distilled Fear / Malignant Hearts)** & **1GA–3GA Legendary trading**.
- **Active Expansion Modules (When Enabled):**
  - *Vessel of Hatred ON:* Live **Runeword Ritual (Trigger) + Invocation (Effect) Advisor**, Mercenary/Reinforcement config, and Kurast Undercity Tribute guide.
  - *Lord of Hatred ON:* **Talisman / Seal / Charm Set** evaluator + **Horadric Cube** 3-to-1 transmutation & Ancestral Unique → Unique Charm flags.

### Beginner Onboarding, Bilingual Coaching & Utilities
- **Bilingual Coach Language (`English` / `Türkçe`):** Keeps OCR strictly in English (matching game tooltips) while switching overlay verdicts, NPC crafting steps, Skill/Paragon helpers, and guides to **Turkish or English**!
- **6-Tab Beginner Hub & No-DLC Guide:**
  1. **Setup Checklist** (Windowed Fullscreen, Advanced Tooltips, Free Pet auto-loot, Salvage vs Sell, Temper-first rule, `Ctrl+Click`, Alchemist 3-Incense stack)
  2. **No-DLC Alternatives** (dynamic for your active build + all 6 system categories)
  3. **Boss Ladder & Farm Guide** (complete Helltide / Whispers / NMD / Blood Maiden → Lair Boss → Duriel/Andariel summoning flowchart)
  4. **Torment Survival Cap Checker** (checks **1,000 Armor** & **70% Elemental Resistance** across Torment 1–4 with GearLedger pre-fill + exact fixes)
  5. **Interactive Jargon Glossary** (searchable in EN & TR: *Lucky Hit, Overpower, Vulnerable, Fortify, Berserking, GA, Brick, Obducite, Pit, Infernal Hordes*)
  6. **Smart Town Return Checklist**
- **Unified Control Center (`Open Control Center...` / double-click tray icon):** One clean, left-sidebar Sanctuary Obsidian desktop workspace uniting **Overview & Audit**, **Builds & Importer** (supports Maxroll URLs, D4Builds URLs, full-page `Ctrl+A → Ctrl+C` paste, and local browser-saved `.html` files for Cloudflare-protected sites like Mobalytics), **No-DLC & Expansions**, **Town Checklist & Torment Survival Caps**, **Beginner Guides & Glossary**, and **Settings**.
- **Clean 6-Group Dark System Tray Menu:** Right-clicking the **`D4`** tray icon shows a concise, dark-themed, fully localized (`TR` / `EN`) menu: live status header, **Open Control Center**, **Scan Hovered Item (`F2`)**, **In-Game Panels (`F4`/`F5`)**, **Quick Switch** (*Build / Stage / Auto-Scan / World Events*), **Settings**, and **Quit**.
- **Loot Filter Exporter (`build-manager.bat` / Control Center):** Export any active build to a **Loot Checklist (`.txt`)** or **d4lf-compatible YAML (`.yaml`)**.
- **Live World Event Timers:** Offline-capable deterministic **Helltide** countdown + optional public **World Boss / Legion** timer shown in the tray tooltip & notice popup.

---

## Requirements & Recommended In-Game Settings

### System Requirements
- **Windows 10 / 11** (64-bit)
- **Python 3.11 or 3.12**
- *(Optional, recommended for best WinRT OCR accuracy)* Windows **English (United States)** OCR language pack. Without it, automatic diacritic folding still works, or switch to **RapidOCR D4 ONNX** in the tray menu.

### Recommended Diablo IV Settings
1. **Display Mode:** `Windowed (Fullscreen)` — required for click-through overlays to appear above Diablo IV.
2. **Gameplay → Advanced Tooltip Information:** **ON**
3. **Gameplay → Advanced Tooltip Compare:** **ON** (enables **Shift-Compare** scans!)

---

## Installation

```powershell
git clone https://github.com/beyazitisk/d4buildwatcher.git
cd d4buildwatcher

py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"
```

Verify everything passes:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Quick Start

1. **Import Your Build (`build-manager.bat`):** Double-click `build-manager.bat`, paste a **Maxroll** or **D4Builds** URL (or copy & paste a **Mobalytics** gear section), and activate it.
2. **Launch the Live Overlay (`start-overlay.bat`):** Double-click `start-overlay.bat` — a crimson/gold **`D4`** icon appears in the system tray.
3. **Use Hotkeys In-Game:**
   - **`F2`** — Scan hovered item (or hold `Shift` + `F2` for **Compare View**)
   - **`F3`** — Toggle **Hover Auto-Scan (Town Triage)** on/off in-game
   - **`F4`** — Toggle **Skill Tree Distribution Helper** beside Diablo's `A` window
   - **`F5`** — Toggle **Paragon Board 21×21 Mini-Map & Glyph Tracker** beside Diablo's `P` window

### PowerShell Launcher Examples

```powershell
# Launch live overlay with Turkish coaching and Base-Game (No-DLC) mode
.\run-overlay.ps1 -Lang tr

# Preview a sample overlay card without opening Diablo IV
.\run-overlay.ps1 -Preview -Lang tr

# Test F2 hotkey against a screenshot open in Photos
.\run-overlay.ps1 -AnyWindow

# Enable Vessel of Hatred or Lord of Hatred DLC modes
.\run-overlay.ps1 -VoH
.\run-overlay.ps1 -VoH -LoH
```

---

## CLI Reference

```powershell
# Scan a screenshot (with optional --lang tr, --stage starter, --voh, --loh, --json)
.\.venv\Scripts\d4companion.exe "path\to\screenshot.png" --build builds\barbarian_earthquake_berserker.yaml --lang tr

# Print the full No-DLC / DLC Alternative Guide for any build
.\.venv\Scripts\d4companion.exe dlc-guide --build builds\barbarian_whirlwind_barbarian.yaml --lang tr

# Import a build (extracts Gear + Skills + Paragon + Mercenary + Talisman from Maxroll!)
.\.venv\Scripts\d4companion.exe import-build "https://maxroll.gg/d4/build-guides/whirlwind-barbarian-guide"
.\.venv\Scripts\d4companion.exe import-build "https://d4builds.gg/builds/whirlwind-barbarian-endgame/?var=1"

# Whole-character build audit (weakest Obol slot + Boss farm targets + crafting alerts)
.\.venv\Scripts\d4companion.exe audit --build builds\barbarian_earthquake_berserker.yaml

# Export Loot Filter checklist or d4lf-style YAML
.\.venv\Scripts\d4companion.exe export-filter --build builds\barbarian_earthquake_berserker.yaml --format checklist
.\.venv\Scripts\d4companion.exe export-filter --build builds\barbarian_earthquake_berserker.yaml --format d4lf --output my_filter.yaml

# Check Helltide / World Boss / Legion timers
.\.venv\Scripts\d4companion.exe events --lang tr

# OCR a Diablo IV Character Stats ('C') screenshot & check Torment 4 caps
.\.venv\Scripts\d4companion.exe scan-stats "path\to\stats_panel.png" --tier 4 --lang tr

# Launch SanctumForge in Turkish (auto-detects Diablo IV or Path of Exile 2!)
.\start-sanctumforge.bat -Lang tr

# Force Path of Exile 2 mode explicitly
.\start-sanctumforge.bat -Game poe2 -Lang tr

# Evaluate a Path of Exile 2 Ctrl+C item text file from CLI
.\.venv\Scripts\d4companion.exe poe2-eval item.txt --lang tr

# Import a Path of Building 2 (PoB2) code, pobb.in URL, or GGG .build file
.\.venv\Scripts\d4companion.exe poe2-import "https://pobb.in/..."

# Print the 1-Click Browser Bookmarklet JavaScript URL (works for both D4 & PoE 2!)
.\.venv\Scripts\d4companion.exe bookmarklet
```

---

## Portable Windows Build (1-Click)

Double-click **`build-portable.bat`** (or run PyInstaller manually):

```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconfirm d4companion.spec
```

Outputs a standalone portable folder at `dist/D4BuildCompanion/D4BuildCompanion.exe` (no Python installation required). You can also toggle quiet Windows startup in **Control Center → Settings**.

---

## Project Documentation

- **[USER_GUIDE_TR.md](USER_GUIDE_TR.md)** — Kapsamlı Türkçe Kullanma Kılavuzu (V3).
- **[USER_GUIDE_EN.md](USER_GUIDE_EN.md)** — Complete English User Guide (V3).
- **[ROADMAP_V2.md](ROADMAP_V2.md)** — `r/diablo4` beginner market research, V2 pillars & completed Phase V3 wave.
- **[PROJECT.md](PROJECT.md)** — Architecture, OCR benchmark numbers, and ToS safety rules.
- **[PLAN.md](PLAN.md)** — Original V1 engineering milestones.

---

## Disclaimer

Diablo IV is a trademark of Blizzard Entertainment, Inc. This project is an independent, non-commercial, strictly read-only community companion tool and is not affiliated with or endorsed by Blizzard Entertainment.
