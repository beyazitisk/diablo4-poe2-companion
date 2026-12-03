# SanctumForge (Diablo IV & Path of Exile 2) — Türkçe Kullanma Kılavuzu

> **%100 Salt Okunur (Read-Only) — Blizzard & Grinding Gear Games (GGG) ToS Güvenli:** SanctumForge tek bir uygulamada hem **Diablo IV** hem de **Path of Exile 2** modlarını destekler. **Oyun belleğini (RAM) okumaz, DLL enjekte etmez, oyun dosyalarına dokunmaz ve senin yerine asla fare hareketi / tıklama / tuş basımı yapmaz.**

---

## Hızlı Başlangıç: Çift Oyun Modu (`Diablo IV` & `Path of Exile 2`)

- **Başlatma:** Klasördeki **`start-sanctumforge.bat`** (veya `start-overlay.bat`) dosyasına çift tıkla (`.\start-sanctumforge.bat -Lang tr`).
- **Otomatik Oyun Algılama (`Auto`):** Varsayılan olarak hangi oyun penceresi açıksa ona otomatik geçer — **Diablo IV** açtığında kırmızı/altın **`D4`** simgesi, **Path of Exile 2** açtığında zümrüt/kehribar **`P2`** simgesi aktif olur!
- **Elle Geçiş:** Kontrol Merkezi sol menüsünün üstündeki **`[ Diablo IV ]` | `[ PoE 2 ]`** anahtarıyla veya sistem tepsisi sağ tık → *Hızlı Değiştir → Oyun Modu* menüsünden anında geçiş yapabilirsin.

---

## Path of Exile 2 (PoE 2) Modu Kullanımı

### 1. Anlık `Ctrl+C` / `Ctrl+Alt+C` Eşya ve Waystone Değerlendirme (< 5 ms)
Path of Exile 2'de OCR gerekmez! Oyun içinde herhangi bir eşyanın veya **Waystone** harita taşının üzerine gelip PoE 2'nin yerleşik tuşuna bas:
- **`Ctrl + C`:** Anında karar kartı açılır (**SAKLA / CRAFT YAP / TİCARET / SALVAGE BENCH / DISENCHANT / SAT**).
- **`Ctrl + Alt + C` (Önerilen!):** Her modun **Tier kademesini (`[T1]` en iyi)** ve **açık Prefix (`X/3`) / Suffix (`Y/3`)** yuvalarını birebir okur!
- **`F2`:** Panodaki son PoE 2 eşyasını tekrar gösterir.

### 2. Scouring Olmayan Kalıcı Craft Koçu & Salvage Bench Kuralı
- PoE 2'de **Orb of Scouring yoktur** — her Orb kalıcıdır. Kart sana boş Prefix/Suffix yuvalarına göre güvenli adımı söyler (*Transmutation/Augmentation → Essence → Regal → Exalted Orb [Prefix 3/3 doluysa uyarır!] → Artificer's Orb + Rune/Soul Core → Distilled Emotion Amulet Anoint → Omen yönlendirme*).
- **Şehir Kuralı:** Kaliteli (`+%`) veya soketli eşyaları otomatik **`SALVAGE BENCH`** olarak işaretler; düz çöp Sarı (Rare) eşyaları **`DISENCHANT`** (Regal Shard) olarak ayırır.

### 3. Waystone Tehlike Kontrolcüsü & Ticaret Uyarısı
- Bir **Waystone** üzerinde `Ctrl+C` yaptığında *Elemental Penetration, -Max Resistances, Less Life/ES Recovery, Extra Chaos, Burning Ground* gibi build kıran modları kırmızı kartla anında uyarır.
- Build'ine uymasa bile **`+2/+4/+5 Yetenek Seviyesi`**, **`%30–35 Hareket Hızlı Bot`**, **`+45+ Spirit`**, **`450+ DPS Silah`** veya **`%90+ Çoklu Direnç`** düşerse mor **`YÜKSEK TİCARET DEĞERİ`** uyarısı çıkar!

### 4. PoE 2 Build Aktarma & Oyun İçi Paneller (`F4` / `F5`)
- **4 Kaynaktan Aktarım:** **Path of Building 2 (`PoB2`) kodu**, **`pobb.in` linki**, resmi GGG **`.build`** dosyası (`Documents\My Games\Path of Exile 2\BuildPlanner\`) ve **Maxroll PoE 2 / Mobalytics PoE 2** (aynı **1-Tık Yer İmi** her iki oyunu da otomatik tanır!).
- **`F4` (Yetenek Taşları & Spirit):** Aktif Skill Gem + Support bağlantıları, Silah Seti ve canlı **Spirit Bütçesi (`Kullanılan / Hedef`)**.
- **`F5` (Pasifler, Ascendancy & Atlas):** 2→4→6→8 Ascendancy puan sırası, **Kolye Anoint (3 Distilled Emotion)**, Keystone/Notable listesi, Atlas öncelikleri ve **`.build` dışa aktarma**.
- **Kontrol Merkezi:** Kalıcı Kampanya Bonusları (+100 Spirit / +10% Direnç bossları), **%75 Element + Chaos Direnci & STR/DEX/INT Kontrolcüsü**, Pinnacle Boss Zinciri ve aranabilir PoE 2 Sözlüğü.

---

## Diablo IV Modu Kullanma Kılavuzu

---

## İçindekiler
1. [Kurulum ve İlk Çalıştırma](#1-kurulum-ve-ilk-çalıştırma)
2. [Diablo IV İçinde Yapılması Gereken 3 Ayar](#2-diablo-iv-içinde-yapılması-gereken-3-ayar)
3. [Oyun İçi Kısayol Tuşları (F2 / F3 / F4 / F5)](#3-oyun-içi-kısayol-tuşları-f2--f3--f4--f5)
4. [Eşya Tarama Kartı, Ticaret Uyarısı ve Codex Takibi](#4-eşya-tarama-kartı-ticaret-uyarısı-ve-codex-takibi)
5. [Build Aktarma (Maxroll, D4Builds, Mobalytics & 1-Tık Yer İmi)](#5-build-aktarma-maxroll-d4builds-mobalytics--1-tık-yer-imi)
6. [Kontrol Merkezi Rehberi (6 Ana Bölüm)](#6-kontrol-merkezi-rehberi-6-ana-bölüm)
7. [Yetenek Ağacı (F4) ve Paragon 21×21 Haritası (F5)](#7-yetenek-ağacı-f4-ve-paragon-2121-haritası-f5)
8. [Karakter Paneli (C) Canlı Stat Okuyucu & Torment Limitleri](#8-karakter-paneli-c-canlı-stat-okuyucu--torment-limitleri)
9. [DLC'siz (Temel Oyun) Modu ve Genişleme Paketleri](#9-dlcsiz-temel-oyun-modu-ve-genişleme-paketleri)
10. [Çoklu Karakter Profilleri ve Çift Slot Takibi](#10-çoklu-karakter-profilleri-ve-çift-slot-takibi)
11. [Taşınabilir Windows `.exe` Paketleme ve Otomatik Başlatma](#11-taşınabilir-windows-exe-paketleme-ve-otomatik-başlatma)
12. [Sıkça Sorulan Sorular ve Sorun Giderme](#12-sıkça-sorulan-sorular-ve-sorun-giderme)

---

## 1. Kurulum ve İlk Çalıştırma

### Gereksinimler
- **Windows 10 / 11** (64-bit)
- **Python 3.11 veya 3.12** *(veya taşınabilir `.exe` paketi kullanıyorsan Python gerekmez)*
- **1080p, 1440p, 4K veya 21:9 Ultrawide** monitör ve **%100–%200 Windows DPI** ölçekleme tam desteklidir.

### Kaynaktan Kurulum (İlk Seferde 1 Kez)
PowerShell'de proje klasöründe şu komutları çalıştır:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"
```

### Uygulamayı Başlatma
- **En kolay yöntem (çift tıkla):** Klasördeki **`start-overlay.bat`** dosyasına çift tıkla! *(PowerShell Execution Policy engeline takılmaz.)*
- **Türkçe modda başlatmak için PowerShell / CMD:**
  ```cmd
  .\start-overlay.bat -Lang tr
  ```
- **Diablo IV açık değilken test etmek için:**
  ```cmd
  .\start-overlay.bat -Lang tr -AnyWindow
  ```

Başlatıldığında Windows saat yanındaki sistem tepsisinde (System Tray) kırmızı/altın **`D4`** simgesi görünür ve ekranda kısa bir hazır bildirimi çıkar.
- **`D4` simgesine çift tıkla:** **Kontrol Merkezi** açılır.
- **`D4` simgesine sağ tıkla:** Sade, 6 gruplu koyu tema hızlı menü açılır.

---

## 2. Diablo IV İçinde Yapılması Gereken 3 Ayar

Overlay'in oyunun üzerinde görünmesi ve tüm statları okuyabilmesi için Diablo IV içinde şu 3 ayarı aç:

1. **Options → Graphics → Display:** **`Windowed (Fullscreen)`** seç *(Exclusive Fullscreen modunda hiçbir overlay oyunun üstünde çizilemez).*
2. **Options → Gameplay:** **`Advanced Tooltip Information`** → **AÇIK (ON)**
3. **Options → Gameplay:** **`Advanced Tooltip Compare`** → **AÇIK (ON)** *(Shift'e basılı tutarak mevcut eşyanla yeni eşyayı yan yana kıyaslamanı sağlar!)*

> **Not:** Oyun içi metin okuma (OCR) motoru Diablo IV'ün İngilizce eşya pencerelerine göre ayarlanmıştır; ancak uygulamanın tüm kartları, kararları, craft adımları, yetenek notları ve Kontrol Merkezi **tamamen Türkçe** çalışır.

---

## 3. Oyun İçi Kısayol Tuşları (`F2` / `F3` / `F4` / `F5`)

| Tuş | İşlev | Kullanım İpucu |
|---|---|---|
| **`F2`** | **Üzerindeki Eşyayı Tara** | Çantada veya yerde bir eşyanın üzerine fareyi getirip `F2`'ye bas. `Shift` basılıyken `F2` yaparsan **Karşılaştırma Kartı (Üstündeki vs Yeni)** açılır! |
| **`F3`** | **Otomatik Taramayı Aç / Kapat** | Şehirde çanta boşaltırken `F3`'e bas; fareyi eşyaların üzerinde ~0.4 saniye beklettiğin anda otomatik özet rozet + sesli bildirim çıkar. Çanta bitince tekrar `F3` ile kapat! *(Fareyi sen gezdirirsin — %100 ToS güvenli.)* |
| **`F4`** | **Yetenek Ağacı Paneli** | Oyunda `A` tuşuna basıp Yetenek Ağacını açtığında `F4` ile yanına sabitle. Alt-Tab yapmadan puan dağıt! |
| **`F5`** | **Paragon & Glyph Paneli** | Oyunda `P` tuşuna basıp Paragon ekranını açtığında `F5` ile 21×21 döndürülmüş mini haritayı aç. |

> **İpucu:** `Ayarlar` sayfasından **"Otomatik taramada tam detaylı kart göster"** seçeneğini açarsan `F3` modunda da mini rozet yerine tam detaylı kart görebilirsin.

---

## 4. Eşya Tarama Kartı, Ticaret Uyarısı ve Codex Takibi

Bir eşyayı `F2` ile taradığında sağ üstte tıklama geçirgen bir karar kartı çıkar:

### Karar Renkleri
- **SAKLA (`KEEP` — Yeşil):** Build'in için güçlü eşya; doğrudan kuşan veya sıradaki craft adımını uygula.
- **ENCHANT YAP (`ENCHANT` — Turuncu):** Statların çoğu mükemmel, yalnızca 1 statı **Occultist → Enchant Item** sekmesinden değiştirmen gerekiyor. Kart sana **tam olarak hangi statı silip ne araman gerektiğini** söyler.
- **ASPECT AL (`ASPECT` — Altın):** Eşyanın kendisi zayıf ama üzerindeki Legendary Aspect build'in için gerekli. **Blacksmith'te parçala (Salvage)** ki Codex of Power'a kalıcı eklensin!
- **PARÇALA (`SALVAGE` — Kırmızı):** Build'in için uygun değil — materyal için Blacksmith'te parçala.

### Güvenli Craft Sırası (Eşyayı "Brick" Etme!)
Kart, yeni başlayanların milyonlarca altın kaybetmesini önlemek için her zaman doğru sırayı gösterir:
1. **Blacksmith → Tempering** *(ÖNCE Temper yap! İstediğin stat gelmezse Enchant'a altın harcamamış olursun.)*
2. **Occultist → Enchant Item** *(Yanlış tek statı değiştir.)*
3. **Occultist → Imprint Aspect** *(Codex'ten hedef Aspect'i bas.)*
4. **Jeweler → Add Sockets** *(Scattered Prism ile soket aç + önerilen Gem/Rune tak.)*
5. **Blacksmith → Masterworking** *(Obducite ile yükselt.)*

### V3 Mor Uyarı: `YÜKSEK TİCARET DEĞERİ` (Milyar Altınlık Eşyayı Parçalama!)
Taradığın eşya aktif build'in için `PARÇALA` çıksa bile, Diablo IV ticaret piyasasında çok değerli bir meta kombinasyonu yakalarsa kartın üstünde **mor bir uyarı şeridi** yanar:
- **2GA+ Unique** eşyalar
- **3GA+ Ancestral** eşyalar
- **GA Cooldown Reduction / Çift Pasif (+2/+3 Passive)** içeren Kolyeler
- **2GA Evrensel Meta** (*Max Life + Ana Stat / Crit / Attack Speed / Core Skill*) kombinasyonları

Bu uyarıyı gördüğünde eşyayı parçalamak yerine sandığa (Stash) atıp satabilir veya yan karakterinde kullanabilirsin!

### V3 Mavi Uyarı: `CODEX YÜKSELTME (+%X)`
Uygulama, gördüğün her Legendary Aspect'in en yüksek değerini yerel olarak `codex_rolls.json` dosyasında hatırlar. Daha yüksek rollü bir eşya düştüğünde kartta **`CODEX YÜKSELTME: Aspect Adı (%18 → %24, +%6)`** uyarısı görünür — böylece Codex'ini yükseltecek bir eşyayı asla satmazsın.

---

## 5. Build Aktarma (Maxroll, D4Builds, Mobalytics & 1-Tık Yer İmi)

**Kontrol Merkezi → Buildler & Aktarım** sayfasında 4 farklı yöntemle her siteden build aktarabilirsin:

### Yöntem A — Doğrudan URL Yapıştır (Maxroll & D4Builds)
- Maxroll (`maxroll.gg/d4/build-guides/...` veya `maxroll.gg/d4/planner/...`) veya D4Builds linkini kutuya yapıştırıp **`Link / Metin Aktar`** düğmesine bas.
- **Maxroll bonusu:** Ekipman slotları, tüm **Yetenek Ağacı puanları & 6 tuş dizilimi**, tüm **5 Paragon tahtası (döndürme açısı + 21×21 harita + Glyph sırası)**, Mercenary ve Talisman verileri tek seferde otomatik çıkar!

### Yöntem B — V3 1-Tık Tarayıcı Yer İmi (Bookmarklet — Cloudflare Korumalı Siteler İçin En Hızlı Yol!)
Mobalytics veya D4Builds gibi Cloudflare korumalı siteler arka plan botlarını engeller; ama kendi tarayıcında zaten açık olan sayfa tamamen sana aittir!
1. **Kontrol Merkezi → Buildler & Aktarım** sayfasında **`1-Tık Yer İmi Kodunu Kopyala`** düğmesine bas.
2. Chrome / Edge / Firefox yer imleri çubuğuna sağ tıkla → **Sayfa Ekle (Add Page)** de.
3. **Ad:** `D4'e Aktar` yaz, **URL** kutusuna kopyaladığın kodu yapıştır ve kaydet.
4. Artık tarayıcında herhangi bir **Maxroll / Mobalytics / D4Builds** build sayfasını açtığında sadece **`D4'e Aktar`** yer imine **1 kez tıkla** — build yerel köprü (`127.0.0.1:18444`) üzerinden anında uygulamaya aktarılır ve aktif olur!

### Yöntem C — Panodan Tek Tıkla Yapıştır (`Ctrl+A → Ctrl+C`)
Herhangi bir build rehberi sayfasında tarayıcındayken `Ctrl+A`, ardından `Ctrl+C` yap ve Kontrol Merkezi'nde **`Panodan Yapıştır ve Aktar`** düğmesine tıkla.

### Yöntem D — Kaydedilmiş Sayfa (`.html`) Aktar
Tarayıcıda build sayfasını `Ctrl+S` ile bilgisayarında `.html` olarak kaydet, ardından **`Kaydedilmiş Sayfa (.html) Aktar`** ile seç.

---

## 6. Kontrol Merkezi Rehberi (6 Ana Bölüm)

Sistem tepsisindeki **`D4`** simgesine **çift tıklayarak** (veya sağ tık → *Kontrol Merkezini Aç...*) ulaşabilirsin:

1. **Genel Bakış & Analiz (`Overview & Audit`):**
   - Üstünde taranan ekipman sayısı, **Obol harcaman gereken en zayıf slot**, eksik Unique/Aspect düşme kaynakları, bekleyen craft işlemleri ve **V3 Seviye 1 → 60 → Torment 4 İlerleme Yol Haritası** (8 adımlı işaretlenebilir görev kartı).
2. **Buildler & Aktarım (`Builds & Importer`):**
   - Maxroll / D4Builds / Mobalytics aktarımı, **1-Tık Yer İmi** çubuğu, kayıtlı profiller, detaylı slot önizlemesi ve **Loot Filter (`.txt` / `d4lf .yaml`)** dışa aktarma.
3. **DLC'siz Alternatifler (`No-DLC & Expansions`):**
   - `Vessel of Hatred` ve `Lord of Hatred` anahtarları + aktif build'indeki DLC öğelerine özel **Temel Oyun (Base Game) alternatifleri**.
4. **Şehir & Torment Limit (`Town & Survival Caps`):**
   - Sol sütunda oturum boyunca taradığın eşyalardan otomatik oluşan **NPC'ye göre gruplanmış Şehir Yapılacaklar Listesi**.
   - Sağ sütunda **V3 Karakter Ekranını Tara (`C`)** butonu ve **Torment 1–4 Armor (1.000) / Direnç (%70) Kontrolcüsü**.
5. **Rehber & Sözlük (`Guides & Glossary`):**
   - İlk Kurulum Kontrol Listesi, Lair Boss Çağırma Zinciri (Helltide/Whispers/NMD → Duriel & Andariel) ve aranabilir Türkçe/İngilizce Diablo IV Terimler Sözlüğü.
6. **Ayarlar (`Settings`):**
   - Dil (`TR / EN`), DLC sahipliği, OCR motoru (`WinRT ~75 ms` vs `RapidOCR %100`), `F3` tam kart modu, **Helltide (5 dk) & World Boss (10 dk) ön bildirimleri**, Yerel Köprü (`127.0.0.1:18444`), **Windows başlangıcında sessiz başlatma**, ekipman ve Codex geçmişi sıfırlama.

---

## 7. Yetenek Ağacı (`F4`) ve Paragon 21×21 Haritası (`F5`)

- **Yetenek Ağacı / Seviye Atlama Yardımcısı (`F4`) — Adım Adım Sıra (D4 & PoE 2):**
  - **Diablo IV Modu:** Üstte 6 tuşluk Yetenek Çubuğu & Sınıf Mekaniği; varsayılan **`Adım Adım Sıra (Sv 2 → 60)`** sekmesinde **`SIRADAKİ PUAN`** kartı (`Verdim ✓`, `← Geri`, `Seviyem → Uygula`), çok aşamalı Maxroll geçişleri (*Getting Started → Energy Solved → Extra Skill Points*) + otomatik **Respec uyarı bandı** ve ikinci sekmede **`Toplam Özet`**.
  - **Path of Exile 2 Modu:** Üstte **Spirit Bütçesi** çubuğu; varsayılan **`Adım Adım Sıra (Sv 1 → Endgame)`** sekmesinde Act 1'den Endgame'e sırayla **Yetenek Gem'i → Destek Gem'i → Spirit Aura → Pasif Notable → Ascendancy Trial → Keystone → Kolye Anoint** adımlarını (`Verdim ✓`, `← Geri`, `Seviyem → Uygula`) takip eder; ikinci sekmede **`Gem & Destek Özeti`** yer alır.
  - Tüm ilerleme `character_progress.json`'a kalıcı kaydedilir ve saydamlık (Opacity) sürgüsüyle ekranına uyarlanabilir.
- **Paragon & Glyph Yardımcısı (`F5`):**
  - **Tahta 1 → 5** arası `Önceki / Sonraki` düğmeleriyle geçiş yap.
  - Her tahtada **Saat Yönü Döndürme Açısı (`0° / 90° / 180° / 270°`)**, takılacak **Glyph**, **Legendary Düğüm**, önemli **Rare Düğümler** ve döndürülmüş **21×21 görsel mini harita** gösterilir.
  - **Altın İpucu:** Diablo IV Paragon ekranında **`Ctrl + Sol Tık`** basılı tutarsan oyun seçtiğin düğüme en kısa yolu otomatik bağlar!
  - Alttaki **Pit Glyph Takipçisi** ile her Glyph'in seviyesini `15 → 46 → 100` olarak takip edebilirsin.

---

## 8. Karakter Paneli (`C`) Canlı Stat Okuyucu & Torment Limitleri

Torment 1–4 zorluklarında hayatta kalmanın temel kuralı **1.000 Armor** ve tüm 5 elementte **%70 Direnç** sınırına ulaşmaktır.

Elle sayı girmek zorunda değilsin:
1. Diablo IV'te **`C`** tuşuna basıp **Stats & Materials** panelini aç (Armor ve Fire/Cold/Lightning/Poison/Shadow dirençleri ekranda görünsün).
2. **Kontrol Merkezi → Şehir & Torment Limit** sayfasında **`Karakter Ekranını Tara (C)`** düğmesine tıkla.
3. Pencere 1.2 saniyeliğine küçülür, Diablo IV ekranındaki statları otomatik OCR ile okur ve geri açılır:
   - **Armor** ve **5 Element Direnci** kutulara otomatik dolar.
   - Seçtiğin Torment seviyesine göre eksiklerin ve tam çözüm önerilerin (Juggernaut Aspect, Skull/Diamond soket, Temper vb.) listelenir.
   - Ek olarak **Max Life, Crit Chance, Attack Speed ve Cooldown Reduction (CDR)** değerlerin de özetlenir!

---

## 9. DLC'siz (Temel Oyun) Modu ve Genişleme Paketleri

Uygulama varsayılan olarak **`Sadece Temel Oyun (DLC Yok)`** modunda başlar.
- Bir Maxroll/D4Builds rehberi **Vessel of Hatred** (Rune'lar, Mercenary, Spiritborn, Kurast Undercity) veya **Lord of Hatred** (Talisman, Charm, Horadric Cube) öğeleri içeriyorsa, uygulama seni oyunda düşmeyen bir eşyanın peşine göndermek yerine:
  - **Runeword yerine** sınıfına ve slotuna uygun **Temel Oyun Taşları (`Ruby / Emerald / Topaz / Diamond / Skull`)** önerir.
  - **DLC Yetenek & Unique'leri için** Temel Oyun muadillerini gösterir.
  - **Undercity / Dark Citadel / Mercenary / Horadric Cube** yerine **Infernal Hordes, Helltide, Nightmare Dungeons, Alchemist 3x Incense + Elixir ve Blacksmith 2-Spark Mythic Cache** alternatiflerini açıklar.
- Genişleme paketlerinden birini satın aldığında **`Ayarlar`** veya **`DLC'siz Alternatifler`** sayfasından ilgili kutucuğu işaretlemen yeterlidir — anında tüm DLC rehberleri aktif olur.

---

## 10. Çoklu Karakter Profilleri ve Çift Slot Takibi

- **Çoklu Karakter Profilleri:** Kontrol Merkezi'nin üst çubuğundaki **`Karakter:`** açılır listesinden ve **`+`** düğmesinden istediğin kadar karakter profili oluşturabilirsin (*örn. `Default`, `Sezon Rogue`, `HC Barb`*). Her karakterin üstündeki taranmış ekipmanlar birbirine karışmadan ayrı tutulur.
- **Çift Slot Akıllı Takibi:** Yüzükler (`Yüzük 1` / `Yüzük 2`), Çift Tek-El Silahlar (`Tek El Silah 1` / `2`) ve Barbarian Arsenal silahları (`Çift El Ezici` / `Çift El Kesici`) artık birbirinin üstüne yazmaz; iki yuva ayrı ayrı takip edilir.

---

## 11. Taşınabilir Windows `.exe` Paketleme ve Otomatik Başlatma

- **Tek Tıkla Taşınabilir `.exe` Oluşturma:** Proje klasöründeki **`build-portable.bat`** dosyasına çift tıkla. Otomatik olarak PyInstaller ile `dist\D4BuildCompanion\D4BuildCompanion.exe` klasörünü üretir. Bu klasörü Python kurulu olmayan başka bir Windows bilgisayara taşıyıp doğrudan çalıştırabilirsin!
- **Windows ile Sessiz Başlatma:** **Kontrol Merkezi → Ayarlar** altında **`Windows açılışında sessiz başlat`** kutucuğunu işaretlersen, bilgisayar açıldığında siyah konsol penceresi çıkmadan doğrudan sistem tepsisinde başlar (yalnızca kullanıcı düzeyinde `HKCU\...\Run` kaydı ekler, yönetici izni gerektirmez).

---

## 12. Sıkça Sorulan Sorular ve Sorun Giderme

**S: PowerShell'de `run-overlay.ps1 cannot be loaded because running scripts is disabled` hatası alıyorum.**  
C: `run-overlay.ps1` yerine **`start-overlay.bat`** dosyasına çift tıkla veya komut satırından `.\start-overlay.bat -Lang tr` çalıştır. `.bat` başlatıcı bu kısıtlamayı güvenli biçimde aşar.

**S: `F2`'ye basınca oyun içinde overlay görünmüyor.**  
C: Diablo IV'te **Options → Graphics → Display** ayarının **`Windowed (Fullscreen)`** olduğundan emin ol. Exclusive Fullscreen'de Windows hiçbir overlay penceresini oyunun üstünde çizemez.

**S: `F3` otomatik tarama Blizzard kurallarına (ToS) aykırı mı?**  
C: **Hayır, %100 güvenlidir.** `F3` modu fareyi senin yerine hareket ettirmez ve hiçbir tuşa basmaz. Sen fareni çantadaki eşyaların üzerinde gezdirdiğinde, fare ~0.4 saniye sabit durunca sadece salt okunur ekran görüntüsü alıp değerlendirme rozeti gösterir.

**S: 1440p, 4K veya 21:9 Ultrawide monitörde / %125–%150 Windows ölçeklemede çalışır mı?**  
C: Evet! V3 ile birlikte Per-Monitor-V2 DPI farkındalığı ve dikey çözünürlüğe uyarlı (1080p / 1440p / 4K / Ultrawide) pencere algılama kalibrasyonu varsayılan olarak etkindir.

**S: Bazı İngilizce eşya adları WinRT OCR'da hafif hatalı okunursa ne yapmalıyım?**  
C: Windows Ayarları'ndan **English (United States)** dil paketini kurabilir VEYA **Kontrol Merkezi → Ayarlar → OCR Motoru** kısmından yerleşik **`RapidOCR D4 ONNX (%100 Doğruluk)`** motoruna tek tıkla geçebilirsin.
