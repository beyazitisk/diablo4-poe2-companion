# Diablo IV Build Companion — V2 Roadmap & Reddit Market Research

> Detailed expansion plan built around **real beginner & returning player pain points** researched from `r/diablo4`, designed to keep the companion **lightweight, 100% Blizzard ToS-safe (read-only), and friendly for both Base-Game and DLC players**.

---

## 1. Market Research Summary (`r/diablo4` Community Findings)

Analysis of beginner, returning-player, overlay, and expansion threads on `r/diablo4` reveals a clear product gap: **existing tools (`d4lf`, `Maxroll`, `D4Builds`, `Mobalytics`) are built for veteran min-maxers**, leaving beginners overwhelmed by systems Diablo IV poorly explains in-game.

### Top 7 Real Pain Points Beginners Report on Reddit

| # | Pain Point | What Players Say on `r/diablo4` | How Our Companion Solves It |
|---|---|---|---|
| **1** | **NPC & Currency Confusion** | Players drown in 10+ currencies (Obols, Prisms, Obducite, Veiled Crystals) and don't know *which town shop/tab* changes an affix, adds a socket, or imprints an Aspect. | **Step-by-Step NPC Shop Coach** naming the exact NPC + Tab + Material (*"Occultist → Enchant Item tab"*, *"Blacksmith → Tempering tab"*). |
| **2** | **Endgame Crafting Order ("Bricking")** | Beginners waste millions of gold Enchanting or Masterworking gear *before* Tempering it, then brick the item. | Enforced safe crafting order (**Temper → Enchant → Imprint → Socket → Masterwork**) directly on every `KEEP` / `ENCHANT` overlay card. |
| **3** | **Endless Alt-Tabbing for Skills & Paragon** | Copying a 5-board Paragon setup (board order, rotation, glyph sockets) and 60-level Skill Tree feels like an "engineering exam" with constant Alt-Tabbing. | **In-Game Click-Through Skill Tree & Paragon Assistant** (plus teaching Diablo's hidden `Ctrl+Click` auto-pathing shortcut!). |
| **4** | **Base Game vs DLC Confusion (Unfilled Gap!)** | Almost all Maxroll/D4Builds guides include **Runewords (`Bac+Tec`, `Igni+Gar`)**, **Mercenaries**, **Talisman/Charms**, and **Horadric Cube** steps — leaving **Base-Game-only players** confused why those items never drop. | **Owned-DLC Toggle (`Base Game Only` / `Vessel of Hatred` / `Lord of Hatred`)**: auto-substitutes DLC Runewords with Base Gems when No-DLC, and unlocks full DLC coaches when owned. |
| **5** | **Diablo Jargon & Hidden Caps** | Beginners don't know to enable **Advanced Tooltips**, don't understand *Lucky Hit / Overpower / Vulnerable / Fortify*, and get one-shot in Torment 1 because they missed the **1,000 Armor / 70% Resistance** caps. | **Beginner Setup Checklist**, **Torment Cap Monitor**, and **1-Click Jargon Glossary** (with optional Turkish/English coach explanations). |
| **6** | **Salvage vs Sell & Codex Mistakes** | Beginners sell Legendaries for pennies instead of salvaging at the Blacksmith to permanently upgrade their Codex of Power. | Explicit Salvage/Codex reminders on `SALVAGE` and `ASPECT` verdicts. |
| **7** | **"What Do I Farm Next?" Paralysis** | After finishing the campaign, players don't know which activity drops which summoning material or Lair Boss Unique. | **Audit My Build** + **Boss Ladder & Activity Guide** showing exact Boss, Summon Material, Activity, and best Obol gambling slot. |

---

## 2. Detailed V2 Feature Plan

### Pillar A — Interactive In-Town NPC & Shop Guide *(Phase 6A — Partially Shipped Today!)*
**Goal:** Never leave a beginner guessing *where in town* to go or *which tab* to click.

- **Shipped immediately:**
  - Every Crafting Coach step specifies **NPC + Tab + Material**:
    - `TEMPER` → **Blacksmith → Tempering tab** *(uses Tempering Manuals — do FIRST so you never waste gold on a bricked item!)*
    - `ENCHANT` → **Occultist → Enchant Item tab** *(reroll the exact unwanted affix into the suggested priority stat)*
    - `IMPRINT` → **Occultist → Imprint Aspect tab** *(imprint from Codex of Power + exact dungeon/Obol farm source if missing)*
    - `SOCKET` → **Jeweler → Add Sockets tab** *(uses Scattered Prism)* + exact Gem/Rune
    - `MASTERWORK` → **Blacksmith → Masterworking tab** *(uses Obducite from Pit / Nightmare Dungeons — shows which stat to aim crits on)*
- **Next expansion:**
  - **Smart Town Checklist ("When You Return to Town"):** Aggregates actions across your recently scanned `KEEP`/`ENCHANT` bag items grouped by NPC (*Blacksmith: 2 items to Temper, 12 to Salvage • Occultist: 1 Enchant, 1 Imprint • Purveyor: Spend Obols on Gloves*).
  - **Bilingual Coach Language (`English` / `Türkçe`):** Keeps OCR strictly in English (matching game tooltips) while allowing all overlay coaching instructions, verdicts, and NPC names to display in **Turkish or English**!

---

### Pillar B — Skill Tree Distribution Helper *(Phase 6B)*
**Goal:** Eliminate Alt-Tabbing while leveling `1 → 60` or respeccing into a new imported build.

- **Data Extraction (Zero Manual Work!):**
  - **Maxroll:** `window.__remixContext` → `plannerProfile.data.profiles[i].skills` ALREADY contains every allocated skill ID + exact point count (`1–5`), upgrade nodes (`Enhanced` / `Furious` / `Violent`), key passives, and Class Mechanic (`weaponExpertise` / `druidSpirits` / `bookOfTheDead`) — and `data.enus.json` gives every English skill name!
  - **D4Builds:** Rendered DOM already exposes `build__skill__wrapper` and skill-bar order.
  - Extend `BuildProfile` schema (`v1.2`) with `skills`:
    - `skill_bar: list[str]` (6 active slots: Left-Click, Right-Click, `1`, `2`, `3`, `4`)
    - `allocations: list[{name, cluster, points, upgrades, order}]` (grouped by Skill Tree cluster: *Basic → Core → Defensive → Brawling → Weapon Mastery → Ultimate → Key Passive*)
    - `class_mechanic: dict` (e.g., Barbarian Technique Slot: *Two-Handed Axe Expertise*, weapon assignment per skill)
- **In-Game Overlay UI (`Skill Tree Helper`):**
  - Triggered by tray menu or hotkey (e.g. `F4`) when the Skill Tree (`A`) is open.
  - Compact side-panel overlay showing **cluster-by-cluster point checklist** with checkboxes you can tick off (or level-range steps: *Lv 1–15, 16–30, 31–45, 46–60*), plus exact **Action Bar** layout and **Class Mechanic** setup.
  - Highlights **why** each skill is taken in 1 short sentence for beginners (e.g., *"Rallying Cry: Gives Unstoppable to escape CC + Fury generation"*).

---

### Pillar C — Paragon Board & Glyph Helper *(Phase 6C)*
**Goal:** Make Diablo IV's most intimidating endgame system effortless without Alt-Tabbing.

- **Data Extraction:**
  - Maxroll's `plannerProfile.data.profiles[i].paragon` ALREADY includes:
    - Exact **Board Order** (Board 1 Starter → Board 2 → Board 3 → Board 4 → Board 5)
    - Exact **Board Rotation** (`0° / 90° / 180° / 270°`)
    - Exact **Glyph** assigned to each board + **Glyph Leveling Order** in The Pit (`Level all 5 to 15 → then 46 for Legendary radius bonus!`)
    - Exact **allocated grid `(x, y)` coordinates**, Legendary Node, and Rare Nodes!
- **In-Game Click-Through Paragon Assistant:**
  - **Board Stepper Card** (docked cleanly at top-left/right when Paragon window `P` is open):
    - Shows `Board 2 of 5: Carnage — Rotate 90° CW — Socket Glyph: Wrath (Level to 46)`
    - Shows exact **Key Nodes** to grab on this board (Legendary Node + top Rare Nodes)
    - Reminds beginners of Diablo IV's built-in **`Ctrl + Left Click` auto-pathing shortcut**!
  - **Optional Transparent Grid Mini-Map Overlay:** Renders the imported 21×21 board path cleanly as a visual node map right beside the game board (100% read-only, click-through, zero memory injection) so you can trace boards in 2 minutes instead of 20.
  - **Pit Glyph Priority Tracker:** Tracks which Glyphs to level first at the end of Pit runs (`15 → 46 → 100`).

---

### Pillar D — Expansion / DLC Modular Architecture (`Base Game` vs `Vessel of Hatred` vs `Lord of Hatred`) *(Phase 6D)*
**Goal:** Support base-game players cleanly *today* while building first-class support for DLC systems so the companion grows with you if you ever buy expansions.

- **Owned DLC Setting (Tray Menu + Config):**
  - `[ ] Vessel of Hatred DLC` *(Runewords, Mercenaries, Spiritborn, Kurast Undercity, Dark Citadel)*
  - `[ ] Lord of Hatred DLC` *(Talisman, Seals, Charms & Charm Sets, Horadric Cube, Warlock)*
- **When Playing Base Game Only (`No DLC` — Shipped Foundation Today!):**
  - **Automatic Rune → Base Gem Fallback:** Any imported Maxroll/D4Builds Runeword (`Igni + Gar`, `Cir + Mot`, `Bac + Tec`, `Poc + Lac`) automatically displays a **Base-Game Gem Replacement** (e.g., *Ruby (+Strength)* on Armor, *Emerald (+Crit Dmg) / Skull* on Weapons, *Diamond (+All Res)* on Jewelry) with a clear note that Runewords require *Vessel of Hatred*.
  - **DLC-Locked Item Tagging:** If an imported build recommends a DLC-only Unique, Spiritborn/Warlock mechanic, or Talisman Charm, explicitly labels it `[Requires DLC]` and suggests a Base-Game Legendary Aspect alternative instead of sending the player hunting for something that cannot drop!
  - **Mythic Crafting Warning:** Notes that targeted Mythic crafting with Runes at the Jeweler requires *Vessel of Hatred*, while Base Game players can still farm Mythics from Tormented Lair Bosses or craft a random Mythic Cache with **2 Resplendent Sparks** at the Blacksmith.
- **When `Vessel of Hatred` DLC Is Enabled:**
  - **Runeword Advisor:** Explains each Ritual (Trigger) + Invocation (Effect) pair (`e.g. Bac [Walk 5m] + Tec [Cast Earthquake]`), how Offering works, and where to farm Runes (Kurast Undercity Tribute of Harmony, Bosses, World Bosses).
  - **Mercenary & Reinforcement Card:** Shows Primary Mercenary + skill choices + Reinforcement Mercenary + trigger skill right in Build Manager & Audit.
  - **Kurast Undercity Tribute Helper:** Explains which Tribute to run when you need Boss Mats vs Runes vs Uniques vs Ancestrals.
- **When `Lord of Hatred` DLC Is Enabled:**
  - **Talisman, Seal & Charm Evaluator:** Extends tooltip parser & build importer (Maxroll slots `20–25`!) to recognize **Talisman Seals**, **Charms**, and **Charm Set bonuses** (*2pc / 3pc / 4pc*).
  - **Horadric Cube Coach:** Guides 3-to-1 Charm transmutation recipes and flags eligible Ancestral Uniques that can be converted into **Unique Charms** in the Horadric Cube!

---

### Pillar E — High-Leverage Beginner Onboarding Features (Driven by Reddit Research) *(Phase 6E)*

1. **First-Run Beginner Setup Checklist (1-Time Popup / Tray Reference):**
   - Remind player to enable **Advanced Tooltip Compare** & **Advanced Tooltip Information** in *Diablo IV → Options → Gameplay*.
   - Remind player to equip a **Pet** (auto-loots Gold & Materials).
   - Quick **Salvage vs Sell Rule:** Always salvage Rares/Legendaries at the Blacksmith (materials + permanent Codex Aspect upgrades).
2. **Torment Survival Cap Checker (Armor `1,000` & Resistances `70%`):**
   - Optional 1-hotkey scan of the Character Stats panel (`C`) or Gear Ledger sum that warns: *"Your Armor is 780/1,000 for Torment 1 — add Juggernaut's Aspect or Armor Temper on Pants/Chest!"* and highlights which Resistance is below 70%.
3. **Interactive Diablo IV Glossary ("What Does This Stat Mean?"):**
   - Accessible from Tray (or mini-link in Build Manager) explaining confusing mechanics in 2 plain sentences: *Lucky Hit, Overpower, Vulnerable, Fortify, Berserking, Greater Affix (`*`), Ancestral, Codex of Power, Brick, Obducite*.
4. **Boss Ladder & Summoning Material Flow Guide:**
   - Clean visual cheat sheet inside **Audit My Build**:
     - *Helltide Chests → Living Steel → Grigoire → Shards of Agony → Duriel*
     - *Tree of Whispers → Malignant Hearts → Varshan → Mucus-Slick Eggs → Duriel*
     - *Nightmare Dungeons → Distilled Fear → Beast in the Ice → Pincushioned Dolls → Andariel*
     - *Blood Maiden / World Boss → Exquisite Blood → Lord Zir → Sandscorched Shackles → Andariel*
5. **Live World Event Timer (Helltide / World Boss / Legion):**
   - Lightweight optional tray tooltip / notification pill using public event timers (zero game hooking) so beginners never miss World Bosses or Helltides for boss materials.
6. **Direct Mobalytics & D4LootFilter Export Interop:**
   - Export any active build profile as an in-game Diablo IV Loot Filter share string / checklist so your overlay and in-game filter stay 100% in sync.

---

## 3. Recommended Implementation Priority Order

| Priority | Module | Effort | Status |
|---|---|---|---|
| **P0** | Explicit NPC + Tab Crafting Coach & Base-Game (No-DLC) Rune→Gem fallback + Smart Town Checklist | Small | **Shipped** |
| **P1** | **Skill Tree Helper (`F4`)** (Maxroll/D4Builds skill extraction + interactive checklist overlay + Class Mechanic + No-DLC skill swaps) | Medium | **Shipped** |
| **P2** | **Paragon Board & Glyph Helper (`F5`)** (Board order, rotations, glyph priority tracker, rotated 21×21 visual mini-map overlay) | Medium-Large | **Shipped** |
| **P3** | **Bilingual Coach UI (`TR / EN`) + Beginner Setup Checklist & Searchable Glossary** | Small-Medium | **Shipped** |
| **P4** | **Boss Ladder Summon Flowchart + Torment Armor/Res Cap Checker** | Small-Medium | **Shipped** |
| **P5** | **Granular DLC Engine & No-DLC Alternative Advisor** (Base Game alternatives for Skills, Uniques, Runes, Farming, Buffing, Affix Mods, Trading + active *Vessel of Hatred* & *Lord of Hatred* Talisman/Charm/Horadric Cube modules) | Medium-Large | **Shipped** |
| **P6** | **World Event Timers (Helltide / World Boss / Legion) + Loot Filter Exporter (`checklist` & `d4lf`)** | Small | **Shipped** |

---

## 4. Phase V3 — Next-Wave Feature & Quality Plan *(Shipped!)*

All 10 high-leverage V3 upgrades shipped:

| Priority | Module | What It Delivers | Effort | Status |
|---|---|---|---|---|
| **V3-1** | **1-Click Browser Bookmarklet / Localhost Bridge** | A 100% ToS-safe, user-triggered browser bookmarklet running inside the user's own open Maxroll / Mobalytics / D4Builds tab that posts DOM/text straight to `127.0.0.1:18444` in 1 click (zero Cloudflare bypass). | Small-Medium | **Shipped** |
| **V3-2** | **Character Stats Panel (`C`) Live OCR Cap Reader** | One-click OCR reader for Diablo IV's `C` → *Stats & Materials* panel that automatically reads live **Armor, 5 Elemental Resistances, Crit Chance, Attack Speed, Cooldown Reduction, and Maximum Life** into the Torment 1–4 Cap Checker (plus `d4companion scan-stats` CLI). | Medium | **Shipped** |
| **V3-3** | **Cross-Build Meta Trade Value Warning (`HIGH TRADE VALUE`)** | Even when an item scores `SALVAGE` for the active build, detects universal high-value **2GA+ / Meta Ancestral / 2GA+ Unique / Double-Passive Amulet** rolls and flashes a purple trade warning banner + keep chime. | Small-Medium | **Shipped** |
| **V3-4** | **Live Codex of Power Roll Tracker (`+X% Upgrade!`)** | Persists the highest Aspect roll seen per account (`codex_rolls.json`) and flags drops that beat the player's current Codex roll with an exact delta (`18% → 24% (+6%)`). | Small | **Shipped** |
| **V3-5** | **Level 1 → 60 → Torment 4 Progression Milestone Coach + Event Alerts** | Interactive 8-step progression roadmap in Control Center Overview persisted in `character_progress.json` plus optional in-game toast pre-alerts 5 min before Helltide / 10 min before World Boss. | Small-Medium | **Shipped** |
| **V3-6** | **Multi-Slot Equipment (`Ring 1/2`, `2H Bludgeon/Slash`, `1H Dual-Wield`) & Character Profiles** | Separates twin slots (`ring_1`/`ring_2`, `one_handed_weapon_1`/`2`, `two_handed_bludgeoning`/`slashing`) in `GearLedger` and adds independent per-character profiles right in the Control Center top bar. | Medium | **Shipped** |
| **V3-7** | **Multi-Resolution (1440p / 4K / 21:9 Ultrawide) & Windows DPI (125%–150%) Calibration** | Per-Monitor-V2 DPI awareness (`enable_dpi_awareness()`), height-adaptive tooltip detector downscaling across 1080p/1440p/4K/Ultrawide, and multi-resolution automated test coverage. | Medium | **Shipped** |
| **V3-8** | **1-Click Portable Windows `.exe` Release & Optional Auto-Start** | 1-click `build-portable.bat` + updated `d4companion.spec` for `dist/D4BuildCompanion/D4BuildCompanion.exe` plus optional quiet Windows startup (`HKCU\...\Run`) toggle in Settings. | Small | **Shipped** |
| **V3-9** | **In-Game `F3` Quick Hover Auto-Scan Toggle + Card Mode** | Global `F3` hotkey to toggle passive Hover Auto-Scan (Town Triage) on/off right inside Diablo IV without Alt-Tabbing (0% automated input, 100% ToS-safe), plus option to pick Compact Pill vs Full Card during auto-scan. | Small | **Shipped** |
| **V3-10** | **Comprehensive User Manuals (`USER_GUIDE_TR.md` & `USER_GUIDE_EN.md`)** | Complete step-by-step bilingual handbooks (Turkish + English) covering setup, Diablo IV settings, all hotkeys (`F2`/`F3`/`F4`/`F5`), importing (including 1-Click Bookmarklet), No-DLC alternatives, Skill/Paragon helpers, Torment Caps, and FAQ. | Small | **Shipped** |

---

## 5. Phase V4 — SanctumForge Dual-Mode Expansion: Path of Exile 2 (`Shipped!`)

Unified **SanctumForge** Dual-Mode release supporting both **Diablo IV** and **Path of Exile 2** in one 100% ToS-safe companion:

| ID | Module | What It Delivers | Status |
|---|---|---|---|
| **PoE2-1** | **SanctumForge Dual-Mode & Auto-Detect** | Adaptive `D4` / `P2` tray icon, sidebar switcher, foreground auto-detection (`Diablo IV` ↔ `Path of Exile 2`), and isolated `builds/poe2/` profiles. | **Shipped** |
| **PoE2-2** | **Passive `Ctrl+C` / `Ctrl+Alt+C` Parser (< 5 ms)** | Zero-automation passive clipboard watcher parsing Item Class, Rarity, iLvl, Quality, Sockets, Weapon pDPS/eDPS, Defences, exact Prefix (`X/3`) & Suffix (`Y/3`), and Tiers (`T1–T10`). | **Shipped** |
| **PoE2-3** | **PoE 2 Build Evaluator + Salvage Bench vs Disenchant** | Scores drops (`KEEP` / `CRAFT` / `TRADE` / `SALVAGE_BENCH` / `DISENCHANT` / `VENDOR`) and teaches Salvage Bench vs Disenchant rules. | **Shipped** |
| **PoE2-4** | **No-Scouring Permanent Crafting Coach** | Open Prefix/Suffix-aware currency advisor (*Transmute/Augment/Greater/Perfect → Essence → Regal → Exalt → Artificer + Runes/Soul Cores → Distilled Emotion Anoint → Omens*). | **Shipped** |
| **PoE2-5** | **Waystone Danger & Juice Analyzer** | Instant `Ctrl+C` danger scan flagging *Elemental Penetration, -Max Res, Less Recovery, Extra Chaos, Burning Ground*, and build-specific avoid mods. | **Shipped** |
| **PoE2-6** | **Cross-Build PoE 2 Trade Value Alert** | Purple jackpot banner on *+Skill Levels, 30–35% MS Boots, +45+ Spirit, 450+ DPS Weapons, 90%+ Tri-Res / Chaos Res, Multi-T1* + PoE 2 Trade URL. | **Shipped** |
| **PoE2-7** | **4-Source PoE 2 Importer & GGG `.build` Sync** | Imports **PoB2 codes / `pobb.in` / XML**, official GGG **`.build`** files, and **Maxroll/Mobalytics PoE 2** via 1-Click Bookmarklet (`127.0.0.1:18444`) + 3 starter builds. | **Shipped** |
| **PoE2-8** | **`F4` Skill Gems/Spirit & `F5` Passives/Atlas** | Dockable always-on-top PoE 2 helpers with live Spirit reservation bar, Support links, Ascendancy order (2→4→6→8), Anoint recipe, and `.build` export. | **Shipped** |
| **PoE2-9** | **Campaign Permanent Bonuses & 75%+Chaos Caps** | Checkable Act 1–3 & Cruel permanent `+100 Spirit` / `+10% Res` / `+2 Weapon Set Passive` tracker + 75% Ele / Chaos / Spirit / STR-DEX-INT Cap Checker. | **Shipped** |
| **PoE2-10** | **Bilingual PoE 2 Currency Guide, Boss Ladder & Glossary** | Full EN/TR Crafting & Currency reference, Pinnacle Boss Ladder (*Arbiter of Ash, Xesht, Simulacrum, King in the Mists, Olroth, Trialmaster*), Glossary, and updated User Manuals. | **Shipped** |

---

## 6. Non-Negotiable Safety Rules (Never Violate)
- **100% Read-Only (Blizzard & GGG Compliant):** No memory reading, no DLL/DirectX injection, no automated mouse clicks or keypresses.
- **Zero CAPTCHA / Anti-Bot Bypassing:** Always respect site protections (use public data endpoints, official `.build`/PoB2 exports, user-triggered browser bookmarklet, or local saved HTML).
- **Lightweight First:** Keep background idle CPU near `0%` and RAM under `~80–100 MB`.
