# SanctumForge (Diablo IV) — User Guide (EN)

> **100% Read-Only — Blizzard ToS-Safe:** SanctumForge operates strictly through screen capture + OCR and click-through overlays. **Zero memory reading, zero DLL/DirectX injection, zero game file edits, and zero automated clicks or keypresses.**

---

## 1. Download & First Launch (No Python Required!)

1. Download **`SanctumForge-Windows-Portable.zip`** from GitHub Releases and extract it to any folder:  
   **[Download Latest Release (`releases/latest`)](https://github.com/beyazitisk/diablo4-poe2-companion/releases/latest)**
2. Double-click **`SanctumForge.exe`** — on first launch, the **5-step Interactive Onboarding & Tutorial Wizard** opens automatically (UI/OCR language, DLC, 3 D4 settings, live build import, F2/F3 card simulator). Reopen anytime via **`? Tutorial`** in the Control Center top bar. A crimson/gold **`D4`** icon also appears in your Windows System Tray:
   - **Double-click `D4`:** Opens the **Control Center**.
   - **Right-click `D4`:** Opens the quick tray menu (Build, Strictness, Settings, Quit).

> **Persistent Data:** Your settings, scanned equipped gear, and imported builds are stored safely in **`%LOCALAPPDATA%\SanctumForge`** — upgrading to a newer `.exe` never deletes your data.

---

## 2. Required Diablo IV Settings (3 Quick Steps)

1. **Options → Graphics → Display:** **`Windowed (Fullscreen)`** *(required so click-through overlays can render over Diablo IV).*
2. **Options → Gameplay:** **`Advanced Tooltip Information`** → **ON**
3. **Options → Gameplay:** **`Advanced Tooltip Compare`** → **ON** *(enables `Shift + F2` head-to-head comparison).*

> **Independent Game OCR Language:** App UI language (`TR` / `EN`) and Diablo IV in-game tooltip OCR language (**English** [default, 100% accuracy] or **Turkish Beta** via Windows WinRT `tr-TR`) are completely independent — Turkish in-game tooltips evaluate directly against standard English Maxroll / Mobalytics build profiles!

---

## 3. Global Hotkeys (Fully Customizable!)

All hotkeys can be rebound live without restarting from **Control Center → Settings**:

| Default Key | Action | How It Works |
|---|---|---|
| **`F2`** | **Scan / Details / Close** | • **1st press (hovering item):** Opens the clean 3-block Compact Card (stays open until you dismiss it).<br>• **2nd press (same item):** Expands instantly to **Detailed View** (Boss drop source, Tempers, Crafting order).<br>• **3rd press (or `F2` off-tooltip):** Cleanly hides the card.<br>• Hovering a different item and pressing `F2` immediately scans the new item. Hold `Shift + F2` for **Compare View**. |
| **`F3`** | **Town Triage (Auto-Scan)** | Toggle on while clearing bags in town: pausing ~0.4s on an item pops an ultra-minimal 1-line color badge beside your cursor (`✓ KEEP`, `↻ ENCHANT`, `✕ SALVAGE`). Gentle audio chime plays only on positive hits (silent on `SALVAGE`), and the badge auto-hides when your cursor leaves tooltips. |
| **`F4`** | **Skill Tree Helper** | Step-by-step skill allocation, Class Specialization, and live Skill Combo guide beside Diablo's `A` window. |
| **`F5`** | **Paragon & Glyph Helper** | Real 80-board silhouettes, rotated 21×21 mini-map, `Ctrl+Click` route, and Pit Glyph tracker (`15 → 46 → 100`). |
| **`F6`** | **+1 Skill Point Done** | Marks your next Skill Tree step complete without Alt-Tabbing. |
| **`F7`** | **1-Click Trade Search** | Strips dead stats and opens a pre-filled `diablo.trade` search for your last scanned item. |

---

## 4. Flexible & Semantic Loot Evaluation

- **Semantic Skill & Stat Matching:** `+to All Skills` satisfies any `+to <Skill>` target, category ranks like `+to Imbuement Skills` satisfy `+to Shadow Imbuement`, already-rolled target Tempers match directly, and equivalent stats (`Armor` / `Total Armor`) match cleanly.
- **Synergy Stats (`~ Useful`):** Your class primary stat, active Skill Bar skill ranks, matching elemental damage multipliers, and strong slot stats (`Weapon Damage`, `Attack Speed`, `CDR`, `Crit`, `Max Life`) earn amber `~` synergy credit instead of triggering harsh false `SALVAGE` verdicts.
- **3 Strictness Modes:** **`Relaxed`** (leveling/flexible), **`Balanced`** *(default)*, **`Strict`** (Endgame BiS) — switch in 1 click from the top bar, Settings, or tray menu.
- **Mythic & Upgrade Protection:** Mythic Uniques and items that score as an **`UPGRADE`** over your currently equipped slot are never flagged `SALVAGE`.
- **Trade Value & Codex Alerts:** Compact purple **`HIGH TRADE VALUE`** pills catch multi-GA jackpot drops even on off-build items, and blue **`CODEX UPGRADE`** pills alert whenever a drop upgrades your Codex roll.

---

## 5. Importing Builds & 100% Base-Game (No-DLC) Converter

- **Control Center → `Build & Gear` → `Builds & Importer`** supports **Maxroll**, **Mobalytics** (full Gear + Skills + Spirit Boons + 21×21 Paragon!), and **D4Builds** via direct URL, **1-Click Browser Bookmarklet** (`127.0.0.1:18444`), clipboard paste, or saved `.html`.
- **Automatic No-DLC Adapter:** Defaults to **Base Game Only (No DLC)**. When `Vessel of Hatred` or `Lord of Hatred` are unchecked, imported builds are automatically adapted (without editing your saved YAML): DLC Uniques swap to Base-Game guidance, VoH Runes convert to class/slot Base-Game Gems, and `Horadric Bonus` / `Mercenary` / `Talisman` clutter is hidden, with a live **DLC Compatibility Badge** in the header.

---

## 6. In-Game Transparent Paragon Overlay (2-Point Click-to-Align)

Launch **`🎯 In-Game Paragon`** from **`Skills & Paragon`** or `F5`:
1. Click **`🎯 2-Point Align`** on the floating toolbar (no manual scaling or sliders!).
2. Click the **2 highlighted landmarks** on your in-game Diablo IV Paragon board (e.g., **Starting Node / Entry Gate** → **Red Glyph Socket**).
3. The 21×21 path snaps pixel-exact at ANY resolution or zoom level and auto-locks into click-through mode (`🔒`) so you can immediately **`Ctrl + Left Click`** through waypoints.
4. Click **`▶🎯 Next & Align`** to jump to the next board and start 2-point alignment in 1 click.

---

## 7. Streamlined 3-Tab Control Center & Dual-Monitor Support

- **`Build & Gear`:** Equipped gear audit, weakest Obol slot, DLC adaptation summary, and Build Importer.
- **`Skills & Paragon`:** `F4` Skill Helper, `F5` Paragon Panel, `🎯 In-Game Transparent Paragon Overlay`, Skill Combo, and Board summary.
- **`Settings`:** Strictness, Compact/Manual F2 card, **Monitor 2 Pinning** *(keeps Control Center / `F4` / `F5` on Monitor 2 while keeping the `F2/F3` card, Mini Status Strip, and transparent Paragon Overlay strictly on **Monitor 1**)*, customizable hotkeys, optional Mini Status Strip, OCR Engine (`WinRT ~75 ms` or bundled `RapidOCR D4 ONNX 100%`), plus **`Extra Tools`** (Character `C` Cap Scanner, Boss Mat Calculator, Town Checklist, DLC Matrix, and Glossary).
