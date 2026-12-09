# SanctumForge — Diablo IV (& PoE 2) Build Companion

<p align="center">
  <a href="https://github.com/beyazitisk/d4buildwatcher/releases/latest">
    <img src="https://img.shields.io/badge/⬇️%20İNDİR%20%2F%20DOWNLOAD-SanctumForge.exe%20(Windows)-d93829?style=for-the-badge" alt="Download SanctumForge.exe" />
  </a>
</p>

> **Kurulum / Python Gerekmez (Sadece `.exe`):** **[Son Sürümü İndir (`Releases`)](https://github.com/beyazitisk/d4buildwatcher/releases/latest)** → ZIP'i bir klasöre çıkar → **`SanctumForge.exe`** çift tıkla!  
> **Kullanma Kılavuzları:** **[🇹🇷 Türkçe Kullanma Kılavuzu (`USER_GUIDE_TR.md`)](USER_GUIDE_TR.md)** • **[🇬🇧 English User Guide (`USER_GUIDE_EN.md`)](USER_GUIDE_EN.md)**

> **%100 Salt Okunur (Read-Only) & ToS Güvenli:** Yalnızca ekran görüntüsü + OCR (Diablo IV) veya pasif pano okuma (`Ctrl+C`, PoE 2) ve tıklama geçirgen overlay ile çalışır. Bellek (RAM) okuma, DLL/DirectX enjeksiyonu, oyun dosyası değişikliği veya otomatik tıklama **kesinlikle yoktur**.

---

## 30 Saniyede Başla (Windows `.exe`)

1. **[Buradan `SanctumForge-Windows-Portable.zip` dosyasını indir](https://github.com/beyazitisk/d4buildwatcher/releases/latest)** ve bir klasöre çıkar.
2. **`SanctumForge.exe`** dosyasına çift tıkla — Windows saat yanında **`D4`** simgesi açılır (çift tık: Kontrol Merkezi, sağ tık: Hızlı Menü).
3. **Diablo IV içinde 3 ayarı aç:**
   - `Options → Graphics → Display:` **`Windowed (Fullscreen)`**
   - `Options → Gameplay:` **`Advanced Tooltip Information`** → **ON**
   - `Options → Gameplay:` **`Advanced Tooltip Compare`** → **ON**
4. **Buildini ekle:** Kontrol Merkezi → **`Build & Ekipman → Buildler & Aktarım`** sekmesinden **Maxroll / Mobalytics / D4Builds** linkini yapıştır veya **1-Tık Yer İmini** kullan.

> **Kalıcı Veri:** Tüm ayarların, taranan ekipmanların ve buildlerin `%LOCALAPPDATA%\SanctumForge` klasöründe saklanır — yeni `.exe` sürümü indirdiğinde hiçbir verin silinmez.

---

## Öne Çıkan Diablo IV Özellikleri

### Esnek & Semantik Loot Değerlendirme
- **Semantik Yetenek & Stat Eşleştirme:** `+to All Skills` her yetenek hedefini, `+to Imbuement Skills` → `+to Shadow Imbuement`'ı, mevcut hedef Temper'lar (`Imbuement Potency` vb.) ve eşdeğer statlar (`Armor` / `Total Armor`) doğrudan eşleşir.
- **Yararlı / Sinerji Statları (`~ Yararlı`):** Build'in ana statı, aktif skill bar yetenekleri, element hasarı (`Shadow Damage Multiplier` vb.) ve slota uygun güçlü statlar (`Weapon Damage`, `Attack Speed`, `CDR`, `Crit`, `Max Life`) amber `~` puanı alır.
- **3 Katılık Modu:** **`Rahat`** (leveling/esnek), **`Dengeli`** *(varsayılan)*, **`Sıkı`** (Endgame BiS) — üst bardan, Ayarlar'dan veya sistem tepsisinden tek tıkla değişir.
- **Mythic & Yükseltme Koruması:** Mythic Unique eşyalar ve üstündeki eşyadan daha güçlü (`UPGRADE`) düşen eşyalar asla `PARÇALA` olarak işaretlenmez.
- **Ticaret & Codex Koruması:** Build dışı yüksek değerli 2GA–3GA düşüşlerde mor **`YÜKSEK TİCARET DEĞERİ`** uyarısı ve Codex rollünü yükselten Aspect'lerde mavi **`CODEX YÜKSELTME`** uyarısı verir.

### Sade Oyun İçi Overlay & Kısayollar
- **Kompakt 3 Bloklu Kart + Manuel `F2`:** Kart süre dolup gözünün önünden kaybolmaz:
  - **1. `F2` (eşya üstünde):** Sade Kompakt Kart açılır (`Başlık + ↑ YÜKSELTME` → `✓ / ~ / ✗` stat listesi → tek satır aksiyon).
  - **2. `F2` (aynı eşyada):** Anlık **Detaylı Kart** (Boss kaynağı, Temper, Crafting sırası) açılır.
  - **3. `F2`** *(veya boş alanda `F2`)*: Kart kapanır. *(Farklı eşyada `F2` basarsan doğrudan yeni eşyaya geçer.)*
- **`F3` Çanta Temizleme (Ultra-Minimal İmleç Rozeti):** Fareyi çantada gezdirdikçe imleç yanında tek satırlık renkli rozet (`✓ SAKLA`, `↻ ENCHANT`, `✕ PARÇALA`) çıkar; yalnızca iyi eşyalarda hafif ses çalar, `PARÇALA` eşyalarda tamamen sessizdir.
- **`F4` Yetenek Ağacı & `F6` (+1 Puan):** Alt-Tab yapmadan adım adım seviye puanları + sınıf mekaniği + aktif skill kombo rehberi.
- **`F5` Paragon & Oyun Üstü Şeffaf Paragon Overlay (2-Nokta Tıkla-Hizala):**
  - 80 gerçek Diablo IV Paragon tahta siluetiyle birebir eşleşir.
  - Manuel ölçekleme/slider yok: **`🎯 2 Noktayla Hizala`**'ya bas, oyundaki 2 noktaya tıkla → her çözünürlük ve zoom'da milimetrik oturup otomatik tıklama geçirgen (`🔒`) moda geçer; **`▶🎯 Sonraki & Hizala`** ile tek tıkta sonraki tahtaya geç!
- **2. Monitör Sabitleme:** Kontrol Merkezi, `F4` ve `F5` pencereleri otomatik 2. monitörde açılır; oyun içi `F2/F3` kartları ve şeffaf Paragon overlay **her zaman Monitör 1'de (oyun ekranında)** kalır.
- **Özelleştirilebilir Kısayollar & Mini Durum Şeridi:** `Ayarlar`'dan tüm kısayolları (`F1–F12`, `Alt+Q` vb.) canlı değiştir ve istersen Monitör 1'in üstünde ince tek satırlık durum şeridi aç.

### %100 Temel Oyun (DLC'siz) Otomatik Dönüştürücü
- Varsayılan olarak **Temel Oyun (DLC Yok)** modunda çalışır (`Vessel of Hatred` ve `Lord of Hatred` tikleri `Ayarlar`'da).
- DLC kapalıyken içe aktardığın her buildi (orijinal YAML'ına dokunmadan) otomatik Temel Oyuna uyarlar: DLC Unique'leri yerine Temel Oyun alternatifi yazar, VoH Rune'larını Temel Oyun Gem'lerine çevirir, `Horadric Bonus` / `Mercenary` / `Talisman` kalabalığını temizler ve üst barda **DLC Uyumluluk Rozeti** gösterir.

### Sade 3 Sekmeli Diablo IV Kontrol Merkezi
1. **`Build & Ekipman`:** Ekipman denetimi, en zayıf Obol slotu, DLC uyumluluk özeti + Maxroll / Mobalytics (tam Skill & 21×21 Paragon destekli) / D4Builds **1-Tık Yer İmi** build aktarımı.
2. **`Yetenek & Paragon`:** `F4` Yetenek, `F5` Paragon, **`🎯 Oyun Üstü Şeffaf Paragon Overlay`**, skill kombo ve tahta özeti.
3. **`Ayarlar`:** Katılık modu, Kompakt/Manuel kart, 2. monitör sabitleme, OCR motoru (`WinRT ~75 ms` / `RapidOCR %100`), kısayollar, DLC tikleri + **`Ek Araçlar`** altında Karakter Limitleri (`C` tarama), Boss Materyal Hesaplayıcı, Şehir Listesi ve Sözlük.

> **Path of Exile 2 (`PoE 2`) Desteği:** Aynı uygulama PoE 2 penceresini otomatik algılayıp pasif `Ctrl+C` / `Ctrl+Alt+C` değerlendirme, Waystone tehlike kontrolü ve PoB2 / `.build` aktarımı da sunar.

---

<details>
<summary><b>Geliştiriciler İçin: Kaynaktan Çalıştırma & Derleme (Python)</b></summary>

```powershell
git clone https://github.com/beyazitisk/d4buildwatcher.git
cd d4buildwatcher
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[onnx,dev]"

# Testleri çalıştır (offscreen, pop-up yok)
.\.venv\Scripts\python.exe -m pytest -q

# Taşınabilir Windows .exe derle
.\build-portable.bat
```

</details>
