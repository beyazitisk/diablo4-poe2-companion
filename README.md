# Diablo IV Build Companion

A **lightweight, beginner-friendly, Blizzard ToS-safe** in-game build companion for **Diablo IV** on Windows.  
Hover any item in Diablo IV, press **`F2`**, and get an instant, click-through overlay card telling you whether to **KEEP**, **ENCHANT**, **ASPECT**, or **SALVAGE** — plus **exact town NPC/shop-tab crafting steps**, **where to farm your target Unique/Aspect**, and **Base-Game (No-DLC) Gem replacements**.

> **100% Read-Only & Safe:** Works strictly via screen capture + OCR + non-activating click-through overlay. No memory reading, no DLL/DirectX injection, no game file modification, and no automated clicking.

---

## Key Features

- **Instant Tooltip Scanning (~75 ms, ~50 MB RAM):** Uses Windows Native **WinRT OCR** by default, with an optional **RapidOCR + Custom Diablo IV ONNX** backend (`100%` accuracy fallback).
- **Full-Screen & Shift-Compare Detection:** Detects single tooltips anywhere on screen as well as side-by-side **Shift-Compare** tooltips (`EQUIPPED` vs `NEW ITEM` head-to-head upgrade card).
- **Beginner-Proof NPC & Shop Tab Crafting Coach:** Enforces the safe Diablo IV crafting order so beginners never brick items by Enchanting before Tempering, naming the exact **NPC + Tab + Material**:
  1. **Blacksmith → Tempering tab** *(first, using Tempering Manuals)*
  2. **Occultist → Enchant Item tab** *(exact unwanted affix → suggested target affix)*
  3. **Occultist → Imprint Aspect tab** *(target Aspect + exact Dungeon/Obol source)*
  4. **Jeweler → Add Sockets tab** *(Scattered Prism + recommended Gem/Rune)*
  5. **Blacksmith → Masterworking tab** *(Obducite + priority crit targets)*
- **Base-Game (No-DLC) Mode + Expansion Toggle:** Defaults to **Base Game Only** (`owns_dlc=False`). Any *Vessel of Hatred* Runewords imported from build guides (`Igni`, `Gar`, `Cir`, `Mot`, `Bac`, `Tec`, etc.) are automatically substituted with appropriate **Base-Game Gems** (`Ruby`, `Topaz`, `Emerald`, `Sapphire`, `Diamond`, `Skull`) for your class and slot. Own the expansion? Toggle **"I Own Expansion DLCs"** in the system tray anytime.
- **Boss, Dungeon & Obol Drop-Source Guide:** Even when an item is `SALVAGE`, the overlay tells you what Unique or Aspect your build wants for that slot and **which Lair Boss, Dungeon, or Obol category drops it**.
- **Equipped Gear Ledger (`UPGRADE` / `SIDEGRADE` / `DOWNGRADE`):** Automatically remembers your scanned equipped gear per build, compares new drops against what you actually wear, and warns you if you stack duplicate elemental resistances.
- **Build Progression Stages:** Switch between **Starter (Leveling / T1)**, **Ancestral (T2–T3)**, and **Endgame (T4 / Pit Push)** from the system tray without editing files.
- **Build Manager & Website Importer GUI (`build-manager.bat`):**
  - **Maxroll.gg:** Paste any guide or planner URL — fetches natively with zero browser automation.
  - **D4Builds.gg:** Paste any build URL (including `?var=1` variants) — renders automatically via local Edge/Chrome headless DOM.
  - **Mobalytics.gg / Any Website:** Click **Open Mobalytics**, copy the gear section (`Ctrl+C`), and click **Paste from Clipboard & Import**.
- **Audit My Build:** One-click whole-character report showing your weakest slot to gamble **Murmuring Obols** on, missing Uniques/Aspects + where to farm them, and unfinished crafting steps.
- **Fast Town Triage (Opt-in):** Optional hover-idle bag sweep mode that flashes a compact verdict pill + soft audio chime on `KEEP`/`ENCHANT` items while clearing a full inventory.

---

## Requirements & Recommended In-Game Settings

### System Requirements
- **Windows 10 / 11** (64-bit)
- **Python 3.11 or 3.12**
- *(Optional, recommended for best WinRT OCR accuracy)* Windows **English (United States)** OCR language pack installed. If your Windows only has another language installed, the companion still works via automatic diacritic folding, or you can switch the tray menu to **RapidOCR D4 ONNX**.

### Recommended Diablo IV Settings
1. **Display Mode:** `Windowed (Fullscreen)` — required for any click-through overlay to appear on top of Diablo IV.
2. **Gameplay → Advanced Tooltip Information:** **ON** — shows affix roll ranges and helps both you and the scanner read exact stats.
3. **Gameplay → Advanced Tooltip Compare:** **ON** — enables side-by-side **Shift-Compare** overlay scans.

---

## Installation

```powershell
git clone https://github.com/beyazitisk/d4buildwatcher.git
cd d4buildwatcher

# Create a lightweight virtual environment
py -3.12 -m venv .venv

# Install core package + optional RapidOCR ONNX fallback + test tools
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"
```

Run the test suite to verify your setup:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Quick Start

### 1. Import Your Build (GUI)
Double-click **`build-manager.bat`** (or right-click the tray icon → **Build Manager & Website Importer...**):
- **Maxroll / D4Builds:** Paste the build URL and click **Import URL**.
- **Mobalytics (or any site):** Click **Open Mobalytics**, select and copy (`Ctrl+C`) the build's gear/stat section, then click **Paste from Clipboard & Import**.
- Review all imported slots in the preview pane and click **Activate Selected Build**.

### 2. Launch the Live Overlay
Double-click **`start-overlay.bat`** (or run `.\run-overlay.ps1` in PowerShell).
- A dark crimson/gold **`D4`** icon appears in the Windows system tray (near the clock).
- Open Diablo IV in **Windowed (Fullscreen)**, hover over any item tooltip, and press **`F2`**.
- Hold **`Shift`** while hovering an inventory item and press **`F2`** to trigger **Compare View**.

### 3. Try It Without Launching Diablo IV
You can test the overlay immediately against screenshots on your desktop:

```powershell
# Show a live on-screen overlay preview using a sample screenshot
.\run-overlay.ps1 -Preview

# Allow pressing F2 on any window (e.g. a screenshot open in Windows Photos)
.\run-overlay.ps1 -AnyWindow

# Customize hotkey, progression stage, OCR engine, or DLC mode
.\run-overlay.ps1 -Hotkey Alt+Q -Stage starter -Engine winrt
.\run-overlay.ps1 -OwnsDlc
```

---

## System Tray Controls

Right-click the **`D4`** icon near the Windows clock to access:

| Tray Option | What It Does |
|---|---|
| **Scan Now (`F2`)** | Immediately scans the screen even if Diablo IV isn't focused. |
| **Audit My Build (Farm & Obols)...** | Opens your full-character gear health, Obol gamble slot, Boss/Dungeon farm list, and crafting checklist. |
| **Build Manager & Website Importer...** | Browse, preview, delete, or import builds from Maxroll, D4Builds, Mobalytics, or clipboard text. |
| **Active Build** | Switch between any YAML/JSON build profiles in `builds/`. |
| **Build Stage** | Toggle `Default`, `Starter (Leveling / T1)`, `Ancestral (T2-3)`, or `Endgame (T4 / Pit Push)`. |
| **OCR Engine** | Switch between `WinRT (Fast ~75ms)` and `RapidOCR D4 ONNX (100% Accuracy)`. |
| **Town Triage Mode (Hover Auto-Scan)** | Opt-in fast bag sweep: pause mouse ~0.4s on items for instant compact verdict pills. |
| **Triage Audio Ping on Keep/Enchant** | Plays a subtle chime on valuable drops during Town Triage. |
| **I Own Expansion DLCs (Runewords / Talisman)** | Unchecked by default (**Base-Game Mode**, auto-substituting Runewords with Base Gems). Check if you own *Vessel of Hatred* / expansions. |
| **Only Scan When Diablo IV Focused** | Prevents accidental `F2` scans while browsing or typing outside the game. |
| **Reset Saved Equipped Gear** | Clears stored equipped gear in `character_gear.json` for the active build. |

---

## CLI Reference

All features are also available from the command line:

```powershell
# Scan a screenshot and print a human-readable evaluation + Crafting Coach
.\.venv\Scripts\d4companion.exe "path\to\screenshot.png" --build builds\barbarian_earthquake_berserker.yaml

# Scan with a specific stage, GearLedger, JSON output, or DLC Runewords enabled
.\.venv\Scripts\d4companion.exe "path\to\screenshot.png" --build builds\barbarian_whirlwind_barbarian_endgame.yaml --stage starter --json
.\.venv\Scripts\d4companion.exe "path\to\screenshot.png" --build builds\barbarian_whirlwind_barbarian_endgame.yaml --owns-dlc

# Import a build from Maxroll, D4Builds, or a local text file
.\.venv\Scripts\d4companion.exe import-build "https://d4builds.gg/builds/whirlwind-barbarian-endgame/?var=1"
.\.venv\Scripts\d4companion.exe import-build "https://maxroll.gg/d4/build-guides/whirlwind-barbarian-guide"

# Run a CLI whole-character build audit
.\.venv\Scripts\d4companion.exe audit --build builds\barbarian_earthquake_berserker.yaml

# Launch the overlay or Build Manager directly
.\.venv\Scripts\d4companion-overlay.exe --hotkey F2 --engine winrt
.\.venv\Scripts\d4companion-builds.exe
```

---

## Building a Portable Windows Package (Optional)

A PyInstaller spec is included in [`d4companion.spec`](d4companion.spec) to produce a self-contained folder distribution:

```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe d4companion.spec
```

The portable build will be output to `dist/D4BuildCompanion/`.

---

## Project Architecture & Documentation

- **[ROADMAP_V2.md](ROADMAP_V2.md)** — Detailed V2 expansion plan & `r/diablo4` beginner market research (**Skill Tree Helper**, **Paragon Board & Glyph Assistant**, **Modular DLC Support for *Vessel of Hatred* & *Lord of Hatred***, **Bilingual Coach**, and **Beginner Onboarding**).
- **[PROJECT.md](PROJECT.md)** — Technical architecture, OCR benchmark results (`WinRT` vs `RapidOCR D4 ONNX` vs `PaddleOCR`), and safety principles.
- **[PLAN.md](PLAN.md)** — Completed V1 engineering & progression milestones.

### Repository Layout
```text
D4BUILDCOMP/
├── start-overlay.bat          # Double-click launcher for live overlay
├── build-manager.bat          # Double-click launcher for Build Manager & Importer GUI
├── run-overlay.ps1            # PowerShell launcher with -Preview, -AnyWindow, -OwnsDlc, etc.
├── builds/                    # YAML/JSON build profiles (editable & importable)
├── models/                    # Custom lightweight Diablo IV ONNX recognition model (optional fallback)
├── src/d4companion/
│   ├── ocr/                   # Pluggable WinRT & RapidOCR D4 ONNX backends
│   ├── detection/             # Full-screen & Shift-Compare tooltip frame detector
│   ├── parsing/               # Modern Diablo IV affix/rarity/slot/GA/aspect parser
│   ├── builds/                # Schema, evaluator, Crafting Coach, Audit, Maxroll/D4Builds/text importers
│   ├── data/                  # Boss/Dungeon/Obol drop-source catalog & No-DLC Rune->Gem fallback
│   ├── state/                 # Persistent equipped GearLedger (character_gear.json)
│   ├── live/                  # Win32 hotkeys, mss capture, foreground gate, Town Triage watcher
│   └── overlay/               # Click-through PySide6 overlay card, tray app, Audit & Build Manager GUIs
└── tests/                     # Automated pytest suite (OCR, detection, parsing, coaching, importers, overlay)
```

---

## Disclaimer

Diablo IV is a trademark of Blizzard Entertainment, Inc. This project is an independent, non-commercial, strictly read-only community companion tool and is not affiliated with or endorsed by Blizzard Entertainment.
