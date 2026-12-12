<div align="center">

# SanctumForge — Diablo IV & Path of Exile 2 Companion Overlay

**Free, Open-Source, 100% Read-Only Loot Filter Overlay, Item Scanner (OCR), Transparent 2-Point Paragon Overlay, No-DLC Build Adapter & PoE 2 `Ctrl+C` / Waystone Evaluator for Windows**

<p>
  <a href="https://github.com/beyazitisk/diablo4-poe2-companion/releases/latest">
    <img src="https://img.shields.io/badge/⬇️%20DOWNLOAD-SanctumForge.exe%20(Windows)-d93829?style=for-the-badge" alt="Download SanctumForge.exe for Windows" />
  </a>
  <a href="https://beyazitisk.github.io/diablo4-poe2-companion/">
    <img src="https://img.shields.io/badge/🌐%20WEBSITE-Landing%20Page%20(EN%20%2F%20TR)-cfa254?style=for-the-badge" alt="SanctumForge Website" />
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Games-Diablo%20IV%20%2B%20Path%20of%20Exile%202-1f6feb?style=flat-square" alt="Diablo IV and Path of Exile 2" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078d4?style=flat-square" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/ToS%20Safe-100%25%20Read--Only-2ea043?style=flat-square" alt="100% Read-Only ToS Safe" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-cfa254?style=flat-square" alt="MIT License" /></a>
</p>

**[🇬🇧 English](#-quick-start-30-seconds--windows-exe)** &nbsp;|&nbsp; **[🇹🇷 Türkçe](#-türkçe-özet)** &nbsp;|&nbsp; **[📘 Full English Guide](USER_GUIDE_EN.md)** &nbsp;|&nbsp; **[📗 Türkçe Kullanma Kılavuzu](USER_GUIDE_TR.md)**

</div>

---

> **100% Read-Only & ToS-Safe (Blizzard & Grinding Gear Games):** SanctumForge operates strictly via standard Windows screen capture + local OCR (**Diablo IV**) or passive `Ctrl+C` / `Ctrl+Alt+C` clipboard reading (**Path of Exile 2**) and click-through overlays. **Zero memory (RAM) reading, zero DLL/DirectX injection, zero game file modification, and zero automated clicks or key inputs.** See [SECURITY.md](SECURITY.md).

---

## ⚡ Quick Start (30 Seconds — Portable Windows `.exe`, No Python Needed)

1. **[Download `SanctumForge-Windows-Portable.zip` from Releases](https://github.com/beyazitisk/diablo4-poe2-companion/releases/latest)** and extract it to any folder.
2. Double-click **`SanctumForge.exe`** — an interactive **5-Step Onboarding Wizard** launches on first run (reopen anytime via **`? Tutorial`**). A crimson/gold **`D4`** (or emerald **`P2`**) icon sits in your Windows System Tray.
3. **Diablo IV — Enable 3 In-Game Settings:**
   - `Options → Graphics → Display:` **`Windowed (Fullscreen)`** *(required for click-through overlays)*
   - `Options → Gameplay:` **`Advanced Tooltip Information`** → **ON**
   - `Options → Gameplay:` **`Advanced Tooltip Compare`** → **ON**
4. **Import Any Build:**
   - **Diablo IV:** Open **Control Center → Build & Gear → Builds & Importer** and paste a **Maxroll** or **D4Builds** link — or use the **1-Click Browser Bookmarklet** for **Mobalytics** (imports full Gear + Skills + Spirit Boons + 21×21 Paragon!).
   - **Path of Exile 2:** Switch to **PoE 2** in the sidebar → **Builds & PoB2 Importer** and paste a **PoB2 share code**, **`pobb.in` URL**, or official **`.build` JSON** — or click the **1-Click Browser Bookmarklet** on **pobb.in**, **Maxroll PoE 2**, or **Mobalytics PoE 2**.

> **Persistent Data:** Your settings, equipped gear ledger, and imported builds are stored safely in `%LOCALAPPDATA%\SanctumForge` — upgrading to a newer `.exe` never wipes your data.

---

## 🎮 Dual-Game Feature Overview

| Capability | Diablo IV (`D4`) | Path of Exile 2 (`PoE 2`) |
|---|---|---|
| **Item Evaluation** | Local OCR (`WinRT ~75 ms` / `RapidOCR ONNX 100%`) with `F2` Compact/Detailed card & `F3` 1-line cursor badge | Instant (<5 ms) passive `Ctrl+C` / `Ctrl+Alt+C` clipboard watcher & exact affix tier readout |
| **Build Importers** | **Maxroll**, **Mobalytics** (full Gear + Skills + 21×21 Paragon), **D4Builds**, 1-Click Bookmarklet, YAML | **Path of Building 2 (PoB2)** share codes, `.build` / XML, Maxroll & Mobalytics PoE 2 guides |
| **Progression Overlays** | `F4/F6` Step-by-Step Skill Helper + **`F5` Transparent 2-Point Click-to-Align Paragon Overlay** (80 real D4 boards) | `F4` Skill Gems & Spirit Budget Helper + `F5` Passives, Ascendancy & Atlas Helper |
| **Smart Protection** | Semantic skill/stat synergy, `Relaxed / Balanced / Strict` modes, Mythic & Upgrade protection, High Trade Value & Codex alerts | **Waystone Danger Scanner** (flags deadly map mods), Safe Permanent Crafting order, Smart Trade links (`F7`) |
| **DLC & Language** | **100% No-DLC Base-Game Converter** (adapts VoH / LoH builds) + Independent **EN / TR UI** & **EN / TR (Beta) Game OCR** | Auto-detects active game window (`D4` / `PoE 2`) + Full **EN / TR** coaching |

---

## 🔥 Key Diablo IV Features

### 1. Semantic & Flexible Loot Filter Engine
- **Understands Real Build Synergy:** `+to All Skills` satisfies any `+to <Skill>` target, category ranks (`+to Imbuement Skills`) satisfy `+to Shadow Imbuement`, already-rolled target Tempers match directly, and equivalent stats (`Armor` / `Total Armor`) match cleanly.
- **Useful Synergy Credit (`~ Useful`):** Your class primary stat, active Skill Bar ranks, matching elemental multipliers, and strong slot stats (`Weapon Damage`, `Attack Speed`, `CDR`, `Crit`, `Max Life`) earn amber `~` credit instead of harsh false `SALVAGE` verdicts.
- **3 Strictness Modes:** **`Relaxed`** (leveling/flexible), **`Balanced`** *(default)*, and **`Strict`** (Endgame BiS) — 1-click toggle from the top bar, Settings, or system tray.
- **Mythic & Upgrade Protection:** Mythic Uniques (`Harlequin Crest`, `The Grandfather`, `Tyrael's Might`, etc.) and items that score as an **`↑ UPGRADE`** over your equipped slot are never flagged `SALVAGE`.
- **High Trade Value (`♦`) & Codex Upgrade (`⇧`):** Purple trade jackpot alerts for valuable multi-GA off-build drops and blue Codex roll upgrade alerts.

### 2. Clean In-Game Overlay & Manual Hotkeys (Customizable Live!)
- **`F2` Manual Sticky Card (`F2 × 2` Instant Details):**
  - **1st `F2` (hovering an item):** Opens a crisp 3-block Compact Card that stays open until you dismiss it.
  - **2nd `F2` (same item):** Instantly expands to **Detailed View** (Boss drop sources, Tempering, Safe Crafting order).
  - **3rd `F2`** *(or `F2` off-tooltip)*: Cleanly closes the card. Hold **`Shift + F2`** for side-by-side **Compare View**.
- **`F3` Fast Town Triage (1-Line Cursor Badge):** Hover items in your bag (~0.4 s) for a tiny color badge right beside your cursor (`✓ KEEP`, `↻ ENCHANT`, `✕ SALVAGE`). Gentle audio chime plays only on positive hits (silent on `SALVAGE`) and auto-hides off-tooltip.
- **`F4` / `F6` Skill Tree Helper:** Step-by-step skill allocation, Class Specialization, and live Skill Combo recommendations (`F6` marks +1 point done without Alt-Tabbing).
- **`F5` Transparent In-Game Paragon Overlay (2-Point Click-to-Align):**
  - Renders **80 real Diablo IV Paragon board silhouettes** directly over the in-game Paragon screen (`P`).
  - Zero manual sliders: click **`🎯 2-Point Align`**, click 2 landmarks on your in-game board (Start/Entry Gate + Red Glyph Socket) → snaps pixel-exact at any resolution/zoom and auto-locks click-through (`🔒`), then click **`▶🎯 Next & Align`** to move to the next board!
- **Monitor-2 Pinning & Optional Mini HUD:** Control Center, `F4`, and `F5` open automatically on Monitor 2 while in-game `F2`/`F3` cards and the transparent Paragon Overlay stay strictly on **Monitor 1** (your game screen).

### 3. 100% Base-Game (No-DLC) Automatic Build Converter
- Defaults to **Base Game Only (No DLC)** — toggle `Vessel of Hatred` or `Lord of Hatred` anytime in Settings.
- Automatically adapts imported builds (without modifying your saved YAML): swaps DLC Uniques to Base-Game guidance, converts VoH Runewords into class/slot Base-Game Gems, hides `Mercenary` / `Talisman` / `Horadric Bonus` noise, and shows a live **DLC Compatibility Badge**.

### 4. Independent App UI & Game OCR Languages (EN / TR)
- App UI language (`English` / `Türkçe`) and Diablo IV in-game text OCR language (**`English`** default for 100% accuracy, or **`Turkish Beta`** via Windows WinRT `tr-TR`) are **completely independent**.
- Turkish in-game tooltips normalize to canonical English keys via [`tr_catalog.yaml`](src/d4companion/parsing/tr_catalog.yaml) and evaluate directly against standard English Maxroll / Mobalytics build guides!

---

## ⚔️ Key Path of Exile 2 (`PoE 2`) Features
- **Live `poe.ninja` Economy & In-Game Price Badge:** Fetches 450+ real-time PoE 2 prices (`Currency`, `Omens`, `Distilled/Liquid Emotions`, `Essences`, `Soul Cores`, `Runes`, `Fragments`, `Abyss`, `Uncut Gems`) with automatic active-league detection — displaying live **`≈ Exalted / Divine`** values right on your in-game `Ctrl+C` overlay card!
- **1-Click Build-Aware Native `.filter` & `≤250`-Char Regex Generator:** Saves a PoE-2-validated `.filter` straight to `Documents\My Games\Path of Exile 2\` (`Leveling` / `Maps T1–T14` / `Endgame T15+`) AND generates 1-click Stash/Vendor/Waystone/Tablet/Sekhema Relic search regexes tailored to your build.
- **Live `Client.txt` Watcher (Zone Bonus Coach, Map Timer & Trade Whispers):** 100% read-only log tailer that flashes Act 1–3 permanent Spirit (+30) / Resistance (+10%) / Passive Point (+2) reminders the second you enter those zones, tracks live Map Clear Time & Maps/Hour on your Mini HUD, and pops incoming Trade Whisper alerts.
- **Omen Craft Advisor, Probability Simulator & Character Sync:** Live Omen/Greater Essence recipes (`Skip Omen` when a side is already 3/3 full, `Sinistral/Dextral Exaltation`, `Omen of Whittling` cost warnings), interactive Craft vs. Buy simulator, zero-approval **PoB2 Character Sync**, and **Official GGG OAuth 2.1 PKCE Batch Bag Scanner** (`GET /character/poe2`).
- **Zero-Latency `Ctrl+C` / `Ctrl+Alt+C` Item & Waystone Evaluator:** Exact Prefix/Suffix & Fractured/Desecrated mod tiers, Waystone Danger Scanner, `F3` Mark Equipped (`↑ UPGRADE` deltas), `F4/F6` Gems & Leveling Order, `F5` Passives & Atlas (`.build` export), and `F7` Smart `trade2` Search.

---

<a id="türkçe-özet"></a>

## 🇹🇷 Türkçe Özet

> **Kurulum / Python Gerekmez (Sadece `.exe`):** **[Son Sürümü İndir (`Releases`)](https://github.com/beyazitisk/diablo4-poe2-companion/releases/latest)** → ZIP'i çıkar → **`SanctumForge.exe`** çift tıkla!  
> **Detaylı Kılavuz:** **[📗 Türkçe Kullanma Kılavuzu (`USER_GUIDE_TR.md`)](USER_GUIDE_TR.md)** • **[🌐 Web Sayfası (TR/EN)](https://beyazitisk.github.io/diablo4-poe2-companion/?lang=tr)**

- **%100 Salt Okunur (ToS Güvenli):** Diablo IV'te ekran görüntüsü + yerel OCR, Path of Exile 2'de pasif `Ctrl+C` pano okuma ve tıklama geçirgen overlay kullanır. RAM okuma, DLL enjeksiyonu veya otomatik tıklama **kesinlikle yoktur**.
- **5 Adımlı Etkileşimli Eğitim Sihirbazı:** İlk açılışta otomatik açılır (dil, bağımsız oyun OCR dili, DLC, 3 D4 ayarı, build aktarımı, canlı F2/F3 kart simülatörü); istediğin zaman üst çubuktaki **`? Eğitim`** butonundan tekrar açabilirsin.
- **Arayüzden Bağımsız Oyun OCR Dili:** Arayüzün Türkçe iken İngilizce D4 kartlarını okuyabilir **veya** `Ayarlar → Oyun İçi Kart Dili (OCR)` üzerinden **`Türkçe (Beta — WinRT tr-TR)`** açarak Türkçe oyun kartlarını tüm İngilizce Maxroll / Mobalytics buildleriyle doğrudan kıyaslayabilirsin!
- **Esnek & Semantik Loot Motoru:** `Rahat / Dengeli / Sıkı` katılık modu, `~ Yararlı` stat puanlaması, Mythic & Yükseltme koruması, Yüksek Ticaret Değeri (`♦`) ve Codex (`⇧`) uyarıları.
- **Sade `F2` / `F3` Kartları & 2-Nokta Şeffaf Paragon Overlay (`F5`):** `F2` ile aç → aynı eşyada 2. `F2` ile Detay → 3. `F2` ile kapat; `F3` ile imleç yanında tek satır rozet; `F5` şeffaf Paragon overlay'ini oyundaki 2 noktaya tıklayarak her çözünürlükte milimetrik hizala (`🎯 2 Noktayla Hizala` & `▶🎯 Sonraki & Hizala`).
- **%100 Temel Oyun (DLC'siz) Otomatik Dönüştürücü:** VoH / LoH kapalıyken tüm buildleri otomatik Temel Oyuna uyarlar (DLC Unique alternatifleri + Rune → Temel Oyun Gem dönüşümü).
- **Path of Exile 2 Devrim Paketi:** Oyunu otomatik algılar; **Canlı `poe.ninja` Ekonomi & Oyun İçi Fiyat Rozeti** (450+ Currency/Omen/Rune/Emotion anlık Ex/Div fiyatı), **1-Tık Build'e Özel `.filter` + ≤250 Karakter Stash/Vendor/Waystone Regex Üreticisi**, **Canlı `Client.txt` İzleyici** (Act 1–3 kalıcı Spirit/Direnç/Pasif bölge uyarıları, Harita Kronometresi & Gelen Trade Fısıltısı), **Omen Craft Maliyet Simülatörü**, **PoB2 + Resmi GGG OAuth 2.1 Toplu Çanta Tarayıcı**, `Ctrl+C` / `Ctrl+Alt+C` eşya & Waystone tarayıcısı, `F3` Takılı Kaydet, `F4/F6` Gem & Seviye Sırası, `F5` Pasif & Atlas ve `F7` Akıllı `trade2` araması içerir.
- **Kalıcı Kullanıcı Verisi:** Tüm buildlerin ve ayarların `%LOCALAPPDATA%\SanctumForge` içinde saklanır — yeni `.exe` indirince silinmez.

---

<details>
<summary><b>🛠️ For Developers: Run & Build from Source (Python 3.12, Windows)</b></summary>

```powershell
git clone https://github.com/beyazitisk/diablo4-poe2-companion.git
cd diablo4-poe2-companion
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"

# Run full headless test suite (QT_QPA_PLATFORM=offscreen, zero popups)
.\.venv\Scripts\python.exe -m pytest -q

# Build portable Windows executable (dist\SanctumForge\SanctumForge.exe)
.\build-portable.bat
```

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

</details>
