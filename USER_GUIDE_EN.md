# Diablo IV Build Companion — Complete User Guide (V3)

> **100% Read-Only & Blizzard ToS-Safe:** This companion operates strictly via screen capture, OCR, and non-activating click-through overlay cards. **Zero memory reading, zero DLL/DirectX injection, zero game file edits, and zero automated mouse/keyboard input.**

---

## Table of Contents
1. [Installation & Launching](#1-installation--launching)
2. [Required Diablo IV Settings (3 Quick Steps)](#2-required-diablo-iv-settings-3-quick-steps)
3. [Global In-Game Hotkeys (F2 / F3 / F4 / F5)](#3-global-in-game-hotkeys-f2--f3--f4--f5)
4. [Item Evaluation Card, Trade Alerts & Codex Tracking](#4-item-evaluation-card-trade-alerts--codex-tracking)
5. [Importing Builds (Maxroll, D4Builds, Mobalytics & 1-Click Bookmarklet)](#5-importing-builds-maxroll-d4builds-mobalytics--1-click-bookmarklet)
6. [Control Center Walkthrough (6 Workspaces)](#6-control-center-walkthrough-6-workspaces)
7. [Skill Tree Helper (F4) & Paragon 21×21 Mini-Map (F5)](#7-skill-tree-helper-f4--paragon-2121-mini-map-f5)
8. [Character Panel (C) Live OCR Cap Reader & Torment Caps](#8-character-panel-c-live-ocr-cap-reader--torment-caps)
9. [Base-Game (No-DLC) Alternatives & Expansions](#9-base-game-no-dlc-alternatives--expansions)
10. [Multi-Character Profiles & Twin-Slot Tracking](#10-multi-character-profiles--twin-slot-tracking)
11. [Portable Windows `.exe` Packaging & Auto-Start](#11-portable-windows-exe-packaging--auto-start)
12. [Troubleshooting & FAQ](#12-troubleshooting--faq)

---

## 1. Installation & Launching

### System Requirements
- **Windows 10 / 11** (64-bit)
- **Python 3.11 or 3.12** *(not needed if running the standalone portable `.exe` build)*
- Supports **1080p, 1440p, 4K, 21:9 Ultrawide**, and **100%–200% Windows DPI scaling**.

### One-Time Setup from Source
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"
```

### Launching the Companion
- **Easiest way:** Double-click **`start-overlay.bat`** (automatically handles PowerShell Execution Policy).
- **Launch in English or Turkish from terminal:**
  ```cmd
  .\start-overlay.bat -Lang en
  .\start-overlay.bat -Lang tr
  ```
- **Test outside Diablo IV (e.g., against screenshots in Photos):**
  ```cmd
  .\start-overlay.bat -AnyWindow
  ```

A crimson/gold **`D4`** icon appears in your Windows System Tray near the clock:
- **Double-click `D4`:** Opens the unified **Control Center**.
- **Right-click `D4`:** Opens the compact, 6-group dark tray menu.

---

## 2. Required Diablo IV Settings (3 Quick Steps)

1. **Options → Graphics → Display:** Set to **`Windowed (Fullscreen)`** *(required so click-through overlays can render above Diablo IV).*
2. **Options → Gameplay:** Enable **`Advanced Tooltip Information`**.
3. **Options → Gameplay:** Enable **`Advanced Tooltip Compare`** *(enables side-by-side **Shift + F2** comparison scans).*

---

## 3. Global In-Game Hotkeys (`F2` / `F3` / `F4` / `F5`)

| Hotkey | Action | Usage Tip |
|---|---|---|
| **`F2`** | **Scan Hovered Item** | Hover any item in your bag or on the ground and press `F2`. Hold `Shift` + `F2` for a **Head-to-Head Compare Card** (`Equipped` vs `New Item`). |
| **`F3`** | **Toggle Hover Auto-Scan** | Press `F3` in town to enable passive Town Triage: pause your cursor ~0.4s on bag items for instant verdict badges + audio pings. Press `F3` again when done! *(100% manual mouse movement — ToS-safe.)* |
| **`F4`** | **Toggle Skill Tree Helper** | Open Diablo's Skill Tree (`A`) and press `F4` to dock your cluster checklist, Action Bar, and Class Mechanic beside it. |
| **`F5`** | **Toggle Paragon & Glyph Helper** | Open Diablo's Paragon screen (`P`) and press `F5` for your rotated 21×21 node mini-map and Pit Glyph tracker. |

> **Tip:** In **Settings**, you can enable **"Show Full Card on Auto-Scan"** if you prefer the full detailed overlay card over the compact badge while `F3` Auto-Scan is active.

---

## 4. Item Evaluation Card, Trade Alerts & Codex Tracking

### Verdict Colors
- **KEEP (Green):** Strong drop for your active build — equip or follow the next safe craft step.
- **ENCHANT (Orange):** Close to BiS — roll 1 specific unwanted stat at **Occultist → Enchant Item** (the card names the exact stat to replace and what to roll for).
- **ASPECT (Gold):** Base item isn't an upgrade, but its Legendary Aspect is needed for your build — **Salvage at the Blacksmith** to save it permanently in your Codex of Power.
- **SALVAGE (Red):** Not needed for your active build — salvage for materials.

### Brick-Proof Crafting Order
Every `KEEP` / `ENCHANT` card enforces the safe endgame crafting sequence with exact **NPC + Tab + Material**:
1. **Blacksmith → Tempering** *(ALWAYS Temper first so you never waste gold Enchanting an item that bricks!)*
2. **Occultist → Enchant Item**
3. **Occultist → Imprint Aspect**
4. **Jeweler → Add Sockets**
5. **Blacksmith → Masterworking**

### V3 Purple Banner: `HIGH TRADE VALUE`
Even when an item scores `SALVAGE` for your current build, V3 checks for cross-build meta rolls worth billions of gold:
- **2GA+ Uniques**
- **3GA+ Ancestral Legendaries**
- **GA Cooldown Reduction / Double-Passive Amulets**
- **2GA Universal Meta** (*Max Life + Main Stat / Crit / Attack Speed / Core Skill Ranks*)

When the purple banner flashes (and pings with a Keep chime in `F3` triage), stash it for trade or an alt!

### V3 Blue Banner: `CODEX UPGRADE (+X%)`
`codex_rolls.json` automatically tracks the highest roll you have scanned per Aspect. When a drop beats your recorded Codex roll, the blue banner alerts you with the exact upgrade delta (e.g., `18% → 24% (+6%)`) so you always salvage it for the Codex upgrade instead of selling it.

---

## 5. Importing Builds (Maxroll, D4Builds, Mobalytics & 1-Click Bookmarklet)

Open **Control Center → Builds & Importer** and use whichever method fits the site:

### Method A — Direct URL Paste (Maxroll & D4Builds)
- Paste any Maxroll guide/planner URL or D4Builds URL and click **Import URL / Text**.
- **Maxroll Full Extraction:** Automatically extracts all gear slots, **Skill Bar & Skill Tree points**, all **5 Paragon boards (rotations, 21×21 node paths, Glyphs)**, Mercenaries, and Talisman/Charms!

### Method B — V3 1-Click Browser Bookmarklet (Fastest Way for Mobalytics & Protected Sites!)
Cloudflare-protected sites block automated scrapers — the Bookmarklet runs directly inside your own open browser tab when *you* click it (zero Cloudflare bypass!):
1. In **Control Center → Builds & Importer**, click **`Copy 1-Click Bookmarklet`**.
2. Right-click your browser's Bookmarks Bar → **Add Page**.
3. Name it `Send to D4`, paste the copied code into the **URL** field, and save.
4. Visit any **Maxroll / Mobalytics / D4Builds** build page and click **`Send to D4`** once — it posts the parsed page straight to the localhost bridge (`127.0.0.1:18444`), imports the build, and activates it with an overlay toast!

### Method C — 1-Click Clipboard Paste (`Ctrl+A → Ctrl+C`)
Open any build guide in your browser, press `Ctrl+A` then `Ctrl+C`, and click **`Paste Clipboard & Import`**.

### Method D — Saved HTML File (`.html`)
Save any build page in your browser (`Ctrl+S`) and load it via **`Import Saved Page (.html)`**.

---

## 6. Control Center Walkthrough (6 Workspaces)

1. **Overview & Audit:** Gear health table, best Obol gambling slot, missing Unique/Aspect drop sources, pending crafts, and the **V3 Level 1 → 60 → Torment 4 Progression Roadmap** (8 checkable milestones).
2. **Builds & Importer:** URL / Clipboard / HTML / 1-Click Bookmarklet importer, saved build selector, slot breakdown preview, and **Loot Filter export (`.txt` & `d4lf .yaml`)**.
3. **No-DLC & Expansions:** Independent toggles for `Vessel of Hatred` and `Lord of Hatred`, plus tailored Base-Game alternatives for every DLC skill, item, runeword, farm, buff, and craft system.
4. **Town & Survival Caps:** NPC-grouped **Smart Town Checklist** + **V3 Character Panel (`C`) Live OCR Cap Reader** + Torment 1–4 Armor/Resistance fixer.
5. **Guides & Glossary:** Beginner Setup Checklist, Boss Ladder Summon Flowchart, and searchable EN/TR Diablo IV Glossary.
6. **Settings:** Language (`EN / TR`), DLC ownership, OCR engine (`WinRT ~75 ms` vs `RapidOCR 100%`), `F3` Full Card mode, **Helltide (5m) & World Boss (10m) pre-alerts**, Local Bridge toggle, **Quiet Windows Auto-Start**, and Gear/Codex resets.

---

## 7. Skill Tree Helper (`F4`) & Paragon 21×21 Mini-Map (`F5`)

- **Skill Tree Helper (`F4`) — Point-by-Point Leveling Order:**
  - Displays your 6-slot **Action Bar** and **Class Mechanic** cleanly at the top.
  - **Step-by-Step Order (`Lv 2 → 60`) tab (default):** Walks you point-by-point through exact chronological skill allocations instead of only final totals!
    - The gold **`NEXT SKILL POINT`** hero card highlights your exact next click (`Lv X • Step #Y`); click **`Allocated ✓ (Next)`** to advance and auto-scroll, **`← Undo`** to step back, or **`My Level → Jump`** to sync immediately to your current character level.
    - Supports official **multi-phase Maxroll leveling transitions** (e.g., *Getting Started → Energy Solved → Extra Skill Points*) with automatic **Phase Respec banners** listing skills to refund when transitioning.
  - **Total Summary tab:** Keeps the cluster-grouped final skill point checklist for quick Level 60 verification.
  - All progress persists in `character_progress.json`, with an Opacity slider for side-by-side docking.
- **Paragon & Glyph Helper (`F5`):** Steps through Boards 1–5 showing exact **CW Rotation (`0°–270°`)**, **Socketed Glyph**, **Legendary & Rare Nodes**, a rotated **21×21 visual Mini-Map**, and a persistent **Pit Glyph Leveling Tracker (`15 → 46 → 100`)**.
  - **Pro Tip:** Hold **`Ctrl + Left Click`** in Diablo IV's Paragon screen to auto-path straight to any target node!

---

## 8. Character Panel (`C`) Live OCR Cap Reader & Torment Caps

To survive Torment 1–4, target **1,000 Armor** and **70% in all 5 Elemental Resistances** *after* Torment penalties.
1. Open Diablo IV's **`C` → Stats & Materials** panel.
2. In **Control Center → Town & Survival Caps**, click **`Scan Character Panel (C)`**.
3. The dialog minimizes for 1.2 seconds, OCRs your live stats panel, restores itself, auto-fills **Armor + all 5 Resistances**, lists exact fixes for any deficits, and displays readouts for **Max Life, Crit Chance, Attack Speed, and Cooldown Reduction**.
4. You can also test offline via **`Read Stats Image...`** or CLI: `d4companion scan-stats panel.png --tier 4`.

---

## 9. Base-Game (No-DLC) Alternatives & Expansions

Defaults to **`Base Game Only (No DLC)`**:
- Automatically converts Runewords (`Bac+Tec`, `Igni+Gar`, etc.) into slot/class-matched **Base-Game Gems**.
- Suggests Base-Game replacements for DLC skills, Uniques, *Kurast Undercity* / *Dark Citadel* farming, *Mercenaries*, *Horadric Cube*, and Rune trading.
- Enable **`Vessel of Hatred`** and/or **`Lord of Hatred`** anytime in **Settings** or **No-DLC & Expansions** to unlock Runeword Ritual/Invocation advice, Mercenary configs, Talisman/Charm Set evaluation, and Horadric Cube transmutation flags.

---

## 10. Multi-Character Profiles & Twin-Slot Tracking

- **Multi-Character Profiles:** Switch or create character profiles (`Default`, `Season Rogue`, `HC Barb`) right from the Control Center top bar — each character's equipped gear ledger is isolated cleanly.
- **Twin-Slot Tracking:** Twin gear slots (`Ring 1 / Ring 2`, `1H Weapon 1 / 2`, Barbarian `2H Bludgeoning / 2H Slashing`) are stored independently so scanning your second ring never overwrites your first ring.

---

## 11. Portable Windows `.exe` Packaging & Auto-Start

- **1-Click Portable Build:** Double-click **`build-portable.bat`** to generate a standalone portable folder at `dist\D4BuildCompanion\D4BuildCompanion.exe` (no Python/venv required to run!).
- **Quiet Windows Auto-Start:** Toggle **`Start quietly with Windows`** in **Control Center → Settings** (adds a standard user-level `HKCU\...\Run` entry launching silently into the System Tray — no admin rights needed).

---

## 12. Troubleshooting & FAQ

**Q: PowerShell says `running scripts is disabled on this system`.**  
A: Launch using **`start-overlay.bat`** (double-click or `.\start-overlay.bat -Lang en`) instead of invoking `.ps1` directly.

**Q: The overlay doesn't appear over Diablo IV.**  
A: Switch Diablo IV to **`Windowed (Fullscreen)`** in *Options → Graphics → Display*.

**Q: Is `F3` Auto-Scan allowed under Blizzard's Terms of Service?**  
A: **Yes — 100% read-only.** `F3` never moves your cursor or sends any clicks/keys. It only takes a passive screenshot when *your own* mouse pauses for ~0.4s on an item.

**Q: Does it work on 1440p / 4K / Ultrawide monitors and 125%–150% DPI scaling?**  
A: Yes — V3 enables Windows Per-Monitor-V2 DPI awareness at startup and adapts tooltip detection thresholds to vertical resolution across 1080p, 1440p, 4K, and 21:9 Ultrawide displays.

**Q: WinRT OCR misreads a few characters on non-English Windows.**  
A: Either install the Windows **English (United States)** OCR language pack, or switch to **`RapidOCR D4 ONNX (100% Accuracy)`** in **Control Center → Settings**.
