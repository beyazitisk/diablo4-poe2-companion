# SanctumForge (Diablo IV & Path of Exile 2) — Türkçe Kullanma Kılavuzu

> **%100 Salt Okunur (Read-Only) — Blizzard & GGG ToS Güvenli:** SanctumForge Diablo IV'te ekran görüntüsü + yerel OCR, Path of Exile 2'de ise pasif `Ctrl+C` / `Ctrl+Alt+C` pano okuma ve tıklama geçirgen (click-through) overlay kullanır. **Oyun belleğini (RAM) okumaz, DLL enjekte etmez, oyun dosyalarına dokunmaz ve senin yerine asla tıklama veya tuş basımı yapmaz.**

---

## 1. İndirme ve İlk Çalıştırma (Python Gerekmez!)

1. GitHub Releases sayfasından **`SanctumForge-Windows-Portable.zip`** dosyasını indir ve bir klasöre çıkar:  
   **[Son Sürümü İndir (`releases/latest`)](https://github.com/beyazitisk/diablo4-poe2-companion/releases/latest)**
2. Klasör içindeki **`SanctumForge.exe`** dosyasına çift tıkla — ilk açılışta **5 adımlı Etkileşimli Başlangıç Sihirbazı** otomatik açılır (dil, oyun OCR dili, DLC, 3 D4 ayarı, build aktarımı, canlı F2/F3 kart önizleme). İstediğin zaman Kontrol Merkezi üst çubuğundaki **`? Eğitim`** butonundan tekrar açabilirsin.
3. Windows saat yanındaki sistem tepsisinde kırmızı/altın **`D4`** simgesi görünür:
   - **`D4` simgesine çift tıkla:** **Kontrol Merkezi** açılır.
   - **`D4` simgesine sağ tıkla:** Hızlı menü (Build, Katılık Modu, Ayarlar, Çıkış) açılır.

> **Verilerin Güvende:** Tüm ayarların, taranan ekipmanların ve aktardığın buildler **`%LOCALAPPDATA%\SanctumForge`** klasöründe saklanır. Yeni `.exe` sürümü indirdiğinde hiçbir verin silinmez.

---

## 2. Diablo IV İçinde Açman Gereken 3 Ayar

Overlay'in oyun üstünde görünmesi ve tüm statların doğru okunması için Diablo IV ayarlarından şu 3 seçeneği aç:

1. **Options → Graphics → Display:** **`Windowed (Fullscreen)`** *(Exclusive Fullscreen'de Windows overlay çizemez).*
2. **Options → Gameplay:** **`Advanced Tooltip Information`** → **AÇIK (ON)**
3. **Options → Gameplay:** **`Advanced Tooltip Compare`** → **AÇIK (ON)** *(`Shift + F2` ile üstündeki eşyayla yan yana karşılaştırma için).*

> **Dil Notu (Bağımsız Arayüz & Oyun OCR Dili):** SanctumForge arayüz dili (`TR` / `EN`) ile Diablo IV oyun içi eşya okuma dili (**Oyun İçi Kart Dili / OCR**: **`İngilizce`** [varsayılan, %100 doğruluk] veya **`Türkçe Beta`** — Windows WinRT `tr-TR`) birbirinden tamamen bağımsızdır. Türkçe oyun kartlarını okusan bile tüm İngilizce Maxroll / Mobalytics build profilleriyle doğrudan eşleşir!

---

## 3. Oyun İçi Kısayol Tuşları (Tamamı Özelleştirilebilir!)

Varsayılan kısayollar aşağıdadır — çakışma varsa **`Kontrol Merkezi → Ayarlar`** üzerinden `F1–F12`, `Alt+Q` vb. istediğin tuşla uygulamayı kapatmadan anında değiştirebilirsin.

| Varsayılan Tuş | Görev | Nasıl Kullanılır? |
|---|---|---|
| **`F2`** | **Eşya Tara / Detay / Kapat** | • **1. basış (eşya üstünde):** Sade 3 bloklu Kompakt Kart açılır ve sen kapatana kadar ekranda kalır.<br>• **2. basış (aynı eşyada):** Anlık **Detaylı Kart** (Boss kaynağı, Temper, Crafting sırası) açılır.<br>• **3. basış (veya boş alanda `F2`):** Kart kapanır.<br>• Farklı bir eşyaya geçip `F2` basarsan doğrudan yeni eşyaya geçer.<br>• `Shift` basılıyken `F2` → **Üstündeki vs Yeni** yan yana kıyaslama! |
| **`F3`** | **Çanta Temizleme (Oto Tarama)** | Zindandan dönüp çanta boşaltırken `F3`'e bas. Fareyi eşyaların üzerinde ~0.4 sn beklettiğinde imlecin hemen yanında tek satırlık renkli rozet (`✓ SAKLA`, `↻ ENCHANT`, `✕ PARÇALA`) çıkar. Yalnızca iyi eşyalarda hafif uyarı sesi çalar; `PARÇALA` eşyalarda ses yoktur ve fareyi çekince rozet kaybolur. |
| **`F4`** | **Yetenek Ağacı Paneli** | Oyunda `A` ile Yetenek Ağacını açtığında adım adım puan dağıtımı, Sınıf Mekaniği ve aktif skill kombo önerisi. |
| **`F5`** | **Paragon & Glyph Paneli** | Oyunda `P` ile Paragon ekranını açtığında 80 gerçek tahta silueti, 21×21 harita, `Ctrl+Tık` rotası ve Pit Glyph takipçisi. |
| **`F6`** | **+1 Yetenek Puanı İşaretle** | Alt-Tab yapmadan sıradaki yetenek adımını tamamlandı işaretler ve bir sonrakini bildirir. |
| **`F7`** | **1-Tık Pazar Fiyat Bak** | Son taranan eşya için ölü statları temizleyip doğrudan `diablo.trade` araması açar. |

---

## 4. Esnek & Semantik Loot Kararları

Eşya tarandığında **3 seviyeli Katılık Modu** (`Rahat` / `Dengeli` [varsayılan] / `Sıkı`) ile değerlendirilir:

- **SAKLA (`KEEP` — Yeşil):** Build'inle uyumlu güçlü eşya.
- **ENCHANT (`ENCHANT` — Turuncu):** Hedefe 1 stat kalmış; kart hangi statı silip ne araman gerektiğini tek satırda gösterir.
- **ASPECT (`ASPECT` — Mavi):** Statlar zayıf ama üzerindeki Legendary Aspect build'in için gerekli → Blacksmith'te parçalayıp Codex'e kaydet.
- **PARÇALA (`SALVAGE` — Kırmızı):** Build'inle uyumsuz.

### Akıllı Koruma & Eşleştirme Kuralları
- **Semantik Yetenek & Stat Eşleştirme:** `+to All Skills` her `+to <Skill>` hedefini, `+to Imbuement Skills` → `+to Shadow Imbuement` hedefini, zaten basılmış hedef Temper'lar (`Imbuement Potency` vb.) ve eşdeğer statlar (`Armor` / `Total Armor`) doğrudan **`✓` (yeşil)** sayılır.
- **Yararlı Statlar (`~` Amber):** Build'in ana statı (`Dexterity` / `Strength` / `Intelligence` / `Willpower`), aktif yetenek çubuğundaki skill rank'ları, build element hasarı (`Shadow Damage Multiplier` vb.) ve slota uygun güçlü statlar (`Weapon Damage`, `Attack Speed`, `CDR`, `Crit`, `Max Life`) amber **`~ (Yararlı)`** olarak puanlanır.
- **Mythic & Yükseltme Koruması:** Mythic Unique'ler (`Harlequin Crest`, `Tyrael's Might` vb.) ve üstündeki eşyadan daha güçlü (`↑ YÜKSELTME`) düşen eşyalar asla `PARÇALA` olarak gösterilmez.
- **Yüksek Ticaret Değeri (`♦`) & Codex Yükseltme (`⇧`):** Build dışı bile olsa çok değerli 2GA–3GA eşyalarda mor ticaret şeridi, Codex rollünü geliştiren Aspect'lerde mavi yükseltme şeridi yanar.

---

## 5. Build Aktarma (Maxroll, Mobalytics & D4Builds)

**Kontrol Merkezi → `Build & Ekipman` → `Buildler & Aktarım`** sekmesinden 3 kolay yolla build aktarabilirsin:

1. **1-Tık Tarayıcı Yer İmi (Mobalytics & D4Builds için EN İYİSİ):**
   - `1-Tık Yer İmi Kodunu Kopyala` butonuna bas → tarayıcı yer imleri çubuğuna sağ tık → **Sayfa Ekle** → URL kutusuna yapıştırıp kaydet.
   - Tarayıcında herhangi bir **Mobalytics / Maxroll / D4Builds** rehberini açıp bu yer imine **1 kez tıkla** → Ekipman, Yetenekler, Sınıf Uzmanlığı ve 21×21 Paragon tahtaları yerel köprü (`127.0.0.1:18444`) üzerinden otomatik uygulamaya aktarılır!
2. **Doğrudan Link Yapıştır:** Maxroll veya D4Builds URL'sini kutuya yapıştırıp **`Link / Metin Aktar`**'a bas.
3. **Kaydedilmiş `.html` / Pano Yapıştırma:** Tarayıcıdan `Ctrl+S` ile kaydettiğin `.html` dosyasını veya `Ctrl+A → Ctrl+C` metnini doğrudan aktarabilirsin.

---

## 6. %100 Temel Oyun (DLC'siz) Otomatik Uyarlayıcı

Uygulama varsayılan olarak **Temel Oyun (DLC Yok)** modunda açılır.
- `Vessel of Hatred` veya `Lord of Hatred` tikleri kapalıyken aktardığın her build (orijinal YAML'a dokunmadan) otomatik Temel Oyuna uyarlanır:
  - DLC Unique hedefleri kaldırılıp yerine Temel Oyun alternatifi yazılır.
  - VoH Rune'ları (`Cir + Mot`, `Moni + Lac` vb.) sınıfına uygun Temel Oyun Gem'lerine (`Emerald`, `Ruby`, `Diamond` vb.) çevrilir.
  - `Horadric Bonus` notları, `Mercenary` ve `Talisman` kalabalığı gizlenir.
- Kontrol Merkezi üst çubuğunda canlı **DLC Uyumluluk Rozeti** görünür:
  - `✓ %100 Temel Oyun Uyumlu`
  - `⚡ Temel Oyuna Uyarlandı (N değişiklik)` *(üzerine gelince tüm dönüşümler listelenir)*
  - `⚠ Ana Yetenek/Sınıf DLC Gerektirir`
- DLC aldığında **`Ayarlar`** altından ilgili kutucuğu işaretlemen yeterlidir; orijinal DLC hedefleri anında geri gelir.

---

## 7. Oyun Üstü Şeffaf Paragon Overlay (2-Nokta Tıkla-Hizala)

**Kontrol Merkezi → `Yetenek & Paragon`** veya `F5` içinden **`🎯 Oyun Üstü Şeffaf Paragon Overlay`** butonuna bas:
1. Üstteki ince çubuktan **`🎯 2 Noktayla Hizala`**'ya tıkla (manuel ölçekleme veya slider gerekmez!).
2. Ekrandaki mini şemayı takip ederek oyundaki **2 referans noktaya** tıkla:
   - **Adım 1/2:** Başlangıç Düğümü (1. tahta) veya Giriş Kapısı (2.+ tahtalar)
   - **Adım 2/2:** Kırmızı Glyph Yuvası (veya Legendary Düğüm / Çıkış Kapısı)
3. 2. tıklama anında rota oyundaki Paragon tahtasına **milimetrik oturur** ve otomatik **tıklama geçirgen (`🔒 Kilitli`)** moda geçer — oyunda **`Ctrl + Sol Tık`** ile numaralı hedeflere (`① → ② → ③`) tıklayıp tahtayı saniyeler içinde bitir!
4. Yeni tahtaya geçtiğinde üst çubuktaki **`▶🎯 Sonraki & Hizala`** butonuna bas → tek tıkta sonraki tahtaya geçip 2-nokta hizalamayı açar.

---

## 8. Sade 3 Sekmeli Kontrol Merkezi & 2. Monitör Desteği

- **Sekme 1 — `Build & Ekipman`:** Aktif build özeti, DLC uyumluluk kartı, üstündeki ekipmanların sağlık tablosu, en zayıf Obol slotu + `Buildler & Aktarım`.
- **Sekme 2 — `Yetenek & Paragon`:** `F4` Yetenek Yardımcısı, `F5` Paragon Paneli, `🎯 Oyun Üstü Şeffaf Paragon Overlay`, aktif skill kombosu ve tahta özeti.
- **Sekme 3 — `Ayarlar`:**
  - **Genel Ayarlar:** Dil (`TR / EN`), DLC tikleri, OCR motoru (`WinRT ~75 ms` / `RapidOCR %100`), **Loot Katılığı**, **Kompakt Kart**, **Manuel Kapatma (`F2`)**, **2. Monitörde Yardımcı Pencereleri Aç**, **Mini Durum Şeridi**, **Özelleştirilebilir Kısayollar**, Debug yakalamaları.
  - **Ek Araçlar:** Karakter Sınırları (`C` paneli canlı OCR), Şehir Kontrol Listesi, Boss Materyal Hesaplayıcı, DLC Alternatif Matrisi ve Diablo IV Sözlüğü.

> **2 Monitör Kuralı:** `Yardımcı pencereleri 2. monitörde aç` açıkken Kontrol Merkezi, `F4` ve `F5` hep **2. monitörde** açılır; oyun içi `F2/F3` kartları, Mini Durum Şeridi ve şeffaf Paragon overlay **her zaman Monitör 1'de (oyunun üstünde)** kalır.

---

## 9. Path of Exile 2 (`PoE 2`) Kullanım Rehberi

SanctumForge, **Path of Exile 2** penceresine geçtiğinde otomatik olarak PoE 2 moduna geçer (tepsi simgesi zümrüt **`P2`** olur) — istersen Kontrol Merkezi sol menüsünden tek tıkla da geçiş yapabilirsin.

### PoE 2 Kısayolları & Pasif Pano Modu
- **`Ctrl+C` (Pasif, <5 ms):** Oyun içinde herhangi bir eşya veya Waystone üstünde `Ctrl+C` bas → anında tıklama geçirgen kart açılır (`SAKLA` / `CRAFT` / `TİCARET` / `SALVAGE BENCH` / `DISENCHANT`), **Scouring Orb olmadan** güvenli kalıcı craft sırasını ve ticaret/alt-build uyarılarını gösterir.
- **`Ctrl+Alt+C` (Tam Tier & Prefix/Suffix):** Tam `X/3 Prefix` ve `Y/3 Suffix` yuvalarını ile `[T1]`–`[T10]` kademelerini okur.
- **`F2`:** Panodaki son eşyayı yeniden açar (veya **Manuel Kapat** açıkken kartı gizler).
- **`F3`:** Alt-Tab yapmadan **Son Eşyayı Takılı Kaydet** (`poe2_gear.json` dosyasına ekler; sonraki düşen eşyalarda canlı `↑ YÜKSELTME` kıyası yapılır).
- **`F4`:** **Yetenek Taşları, Spirit Bütçesi & Adım Adım Seviye Atlama Paneli** (Act 1 → Endgame, 2. Monitör desteği ve opaklık ayarı).
- **`F5`:** **Pasifler, Ascendancy Sırası, Kolye Anoint & Atlas Paneli** (tek tıkla resmi PoE 2 `BuildPlanner` `.build` dışa aktarımı).
- **`F6`:** Alt-Tab yapmadan **+1 PoE 2 seviye adımını** tamamlandı işaretler.
- **`F7`:** **Akıllı `pathofexile.com/trade2` Araması** — çöp modları eler, doğru silah/zırh kategorisini ve ana stat filtrelerini seçili liginle birlikte açar.

### Build'e Özel `.filter` Üreticisi, Waystone Tarayıcısı & Hayatta Kalma Kontrolü
- **PoE 2 Power Tools (`Canlı Ekonomi`, `1-Tık Regex`, `Craft Sim` & `Client.txt` Koçu):**
  - **Canlı `poe.ninja` Ekonomisi:** 450+ Currency, Omen, Emotion, Essence, Rune ve Soul Core canlı Exalted/Divine fiyatlarını çeker — oyun içinde `Ctrl+C` bastığın eşya kartlarında da anında gösterir!
  - **1-Tık `≤250` Karakter Regex Üreticisi:** Build'ine özel Güvenli Waystone, Şehir Satıcı Avcısı (Vendor Sniper), Precursor Tablet ve Sekhema Relic arama kodlarını tek tıkla kopyala (`Ctrl+F`).
  - **Omen Craft Danışmanı & Maliyet Simülatörü:** Prefix/Suffix doluluğuna göre en doğru Omen / Greater Essence tarifini ve bricklemeden önce canlı Exalted/Divine maliyetini hesaplar.
  - **Canlı `Client.txt` İzleyici:** Act 1–3 kalıcı Spirit (+30) / Direnç (+%10) / Pasif (+2) bölgelerine girdiğin an ekranda hatırlatma çıkarır, canlı Harita Kronometresi & Harita/Saat sayar, gelen Trade Fısıltılarını anında bildirir.
- **1-Tık Build'e Özel PoE 2 `.filter` Üreticisi:** **PoE 2 → `Craft & Eşya Testi`** ekranından (veya **PoE 2 Buildler** sayfasındaki **`.filter Üret (PoE 2)`** butonundan) aktif build'ine özel (`Kampanya` / `Haritalar T1–T14` / `Endgame T15+`) yerel `.filter` dosyası üretip doğrudan `Documents\My Games\Path of Exile 2\` klasörüne kaydet. Ardından PoE 2 içinden `Options → Game → Item Filter → Reload` seçerek çöp eşyaları daha yerdeyken gizle, hedef tabanlarını, silah sınıflarını, Anoint Emotion'larını ve Salvage Bench eşyalarını parlak vurgula (`Ctrl+C` ihtiyacını %90 azaltır)!
- **Waystone Tehlike Tarayıcısı:** Haritaya girmeden Waystone üzerinde `Ctrl+C` basarak ölümcül modları (`No Regeneration`, `Cannot Leech`, `Elemental Penetration`, `-Max Resistances`, `Damage Reflect`, `Temporal Chains` vb.) anında yakala.
- **1-Tık Karakter Ekipmanı & Toplu Çanta Tarayıcı (PoB2 + Resmi GGG OAuth API):** **PoE 2 → `Craft & Eşya Testi`** ekranından PoB2 karakter kodunla (sıfır onay, bugün hazır) tüm takılı ekipmanlarını ve gerçek Direnç/Spirit değerlerini tek tıkla doldur; ayrıca **`oauth@grindinggear.com`**'dan alacağın `Client ID` ile (`http://127.0.0.1:18444/poe2/oauth/callback`) resmi **GGG OAuth 2.1** bağlanıp tüm takılı eşyalarını ve çantandaki (`MainInventory`) tüm eşyaları `Ctrl+C` yapmadan toplu değerlendir.
- **Takılı Ekipman & Yükseltme Kıyası (`↑ YÜKSELTME`):** **Craft & Eşya Testi** sayfasından **`Takılı Olarak Kaydet`** ile giydiğin eşyaları kaydet (`poe2_gear.json`) — sonraki `Ctrl+C` taramalarında üstündekine göre canlı DPS/Direnç kıyası yapılır; **Hayatta Kalma** sayfası eksik Anoint/soket/kalite denetimi yapar ve %75 direnç/Spirit değerlerini kaydeder.
- **PoE 2 Build Aktarma:** **PoE 2 → `Buildler & PoB2 Aktarım`** ekranından **PoB2 kodu**, **`pobb.in` linki**, resmi **`.build` JSON** veya **1-Tık Tarayıcı Yer İmi** (`pobb.in`, Maxroll PoE 2, Mobalytics PoE 2) ile aktarabilirsin.

---

## 10. Sıkça Sorulan Sorular

- **`F2` basınca overlay görünmüyor:** Diablo IV'te Display ayarının **`Windowed (Fullscreen)`** olduğundan emin ol.
- **WinRT OCR bazı harfleri yanlış okuyor:** `Ayarlar → OCR Motoru` kısmından gömülü **`RapidOCR D4 ONNX (%100 Doğruluk)`** motoruna tek tıkla geçebilirsin (ek indirme gerekmez).
- **Yeni sürüm indirince buildlerim silinir mi?** Hayır! Tüm veriler `%LOCALAPPDATA%\SanctumForge` içindedir; yeni `SanctumForge.exe`'yi çıkarıp çalıştırman yeterli.
- **PoE 2'de de çalışır mı?** Evet, Path of Exile 2 penceresini açtığında otomatik PoE 2 moduna geçer ve `Ctrl+C` / `Ctrl+Alt+C` ile anında değerlendirme yapar.
