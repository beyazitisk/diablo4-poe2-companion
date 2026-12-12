# SanctumForge (Diablo IV & Path of Exile 2) — User Guide (EN)

> **100% Read-Only — Blizzard & GGG ToS-Safe:** SanctumForge operates strictly through screen capture + local OCR (**Diablo IV**) or passive `Ctrl+C` / `Ctrl+Alt+C` clipboard reading (**Path of Exile 2**) and click-through overlays. **Zero memory reading, zero DLL/DirectX injection, zero game file edits, and zero automated clicks or keypresses.**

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

---

## 8. Path of Exile 2 (`PoE 2`) Guide

SanctumForge automatically detects when **Path of Exile 2** is your active window (turning the tray icon emerald **`P2`**) — or you can switch manually anytime in the Control Center sidebar.

### PoE 2 Hotkeys & Passive Clipboard Mode
- **`Ctrl+C` (Passive, <5 ms):** Hover any item or Waystone in PoE 2 and press `Ctrl+C` → click-through overlay card pops instantly with verdict (`KEEP` / `CRAFT` / `TRADE` / `SALVAGE BENCH` / `DISENCHANT`), safe permanent crafting order (respecting **No Scouring Orbs**), and cross-build Trade/Alt alerts.
- **`Ctrl+Alt+C` (Advanced Tiers & Prefix/Suffix):** Reveals exact `X/3 Prefix` & `Y/3 Suffix` counts and modifier tiers (`[T1]`–`[T10]`) so you never waste an Exalted Orb on a full side.
- **`F2`:** Re-evaluate the current clipboard item, or dismiss the card when **Manual Dismiss** is enabled.
- **`F3`:** **Mark Last Item Equipped** without Alt-Tabbing (saves to `poe2_gear.json` so future drops show `↑ UPGRADE` deltas).
- **`F4`:** Dockable **Skill Gems, Spirit Budget & Step-by-Step Leveling Helper** (Act 1 → Endgame, with Monitor-2 pinning & opacity slider).
- **`F5`:** Dockable **Passives, Ascendancy Order, Amulet Anoint & Atlas Helper** (with 1-click `.build` export to PoE 2's `BuildPlanner` folder).
- **`F6`:** Mark **+1 PoE 2 leveling step done** without Alt-Tabbing.
- **`F7`:** **Smart `pathofexile.com/trade2` Search** — strips filler mods, maps exact weapon/armour categories, applies core stat filters and your configured League.

### Waystone Danger Scanner, Native `.filter` Generator & Survival Caps
- **PoE 2 Power Tools (`Live Economy`, `1-Click Regex`, `Craft Sim` & `Client.txt` Coach):**
  - **Live `poe.ninja` Economy:** Refresh 450+ real-time Currency, Omen, Distilled/Liquid Emotion, Essence, Rune & Soul Core prices — also displayed automatically right on your in-game `Ctrl+C` overlay card!
  - **1-Click `≤250`-Char Regex Builder:** Generate build-safe Waystone, Campaign Vendor Sniper, Precursor Tablet & Trial of the Sekhemas Relic search strings for PoE 2's `Ctrl+F` box.
  - **Omen Craft Advisor & Simulator:** Shows live Omen/Greater Essence recipes (e.g. skips Dextral Omen when Prefixes are already 3/3 full!) and calculates craft odds & Exalted/Divine cost before you risk bricking a base.
  - **Passive `Client.txt` Watcher:** Automatically alerts you when stepping into an Act 1–3 Permanent Campaign Bonus zone (+30 Spirit, +10% Res, +2 Passives), tracks live Map Clear Time & Maps/Hour on your Mini HUD, and pops incoming Trade Whisper alerts.
- **1-Click Build-Aware PoE 2 `.filter` Generator:** Open **PoE 2 → `Crafting & Item Tester`** (or click **`Export PoE 2 .filter`** on **PoE 2 Builds**) to generate a custom `.filter` tailored to your active build (`Leveling` / `Maps T1–T14` / `Endgame T15+`) and save it straight to `Documents\My Games\Path of Exile 2\`. Then select & reload it in PoE 2 (`Options → Game → Item Filter`) so off-build junk is hidden on the ground and target bases, active weapon classes, Anoint Distilled Emotions, Waystones, and Salvage Bench items glow natively — cutting manual `Ctrl+C` checks by ~90%!
- **Waystone Danger Scanner:** Press `Ctrl+C` on any Waystone before entering a map to flag build-killing modifiers (`No Regeneration`, `Cannot Leech`, `Elemental Penetration`, `-Max Resistances`, `Damage Reflect`, `Temporal Chains`, custom build avoid mods).
- **1-Click Character Gear & Batch Bag Scanner (PoB2 + GGG OAuth 2.1):** On **PoE 2 → `Crafting & Item Tester`**, sync all worn gear & real Resistances/Spirit/Attributes immediately from any **PoB2 share code / `pobb.in` link** (zero API approval required), or connect your **Official GGG OAuth 2.1 Client ID** (`http://127.0.0.1:18444/poe2/oauth/callback`) to pull equipped gear AND batch-evaluate every item in your backpack (`MainInventory`) in 1 click.
- **Equipped Gear Tracking & Audit:** Click **`Mark Equipped`** on the **Crafting & Item Tester** page to record equipped gear per character (`poe2_gear.json`) — future `Ctrl+C` drops automatically display **`↑ UPGRADE` / `↓ DOWNGRADE`** deltas, and the **Survival Caps** page audits missing Anoints, sockets, and quality while persisting your 75% Elemental / Chaos / Spirit / Attribute checks.
- **Importing PoE 2 Builds:** Open **PoE 2 → `Builds & PoB2 Importer`** and paste a **PoB2 share code**, **`pobb.in` URL**, or official **`.build` JSON**, or click the **1-Click Browser Bookmarklet** while viewing a **pobb.in**, **Maxroll PoE 2**, or **Mobalytics PoE 2** guide.
