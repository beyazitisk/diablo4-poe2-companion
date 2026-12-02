from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProgressionMilestone:
    id: str
    stage_tag: str
    title_en: str
    title_tr: str
    action_en: str
    action_tr: str

    def title(self, lang: str = "en") -> str:
        return self.title_tr if lang == "tr" else self.title_en

    def action(self, lang: str = "en") -> str:
        return self.action_tr if lang == "tr" else self.action_en


PROGRESSION_MILESTONES: tuple[ProgressionMilestone, ...] = (
    ProgressionMilestone(
        id="lv60_campaign",
        stage_tag="Lv 1–60",
        title_en="Reach Level 60 & Unlock Class Mechanic",
        title_tr="Seviye 60 Ol ve Sınıf Mekaniğini Aç",
        action_en="Run Campaign / Helltides / Whisper Caches to hit Level 60. Complete your purple Class Quest (Lv 15–30) and salvage spare Legendaries for Codex Aspects.",
        action_tr="Helltide ve Tree of Whispers görevleriyle Seviye 60'a ulaş. Mor renkli Sınıf Görevini tamamla ve fazladan Legendary'leri Blacksmith'te parçalayıp Codex'i doldur.",
    ),
    ProgressionMilestone(
        id="temper_starter",
        stage_tag="Lv 60",
        title_en="Temper & Imprint Your 750+ Starter Gear",
        title_tr="750+ Başlangıç Ekipmanına Temper ve Aspect Bas",
        action_en="Before entering Torment, Temper all 750+ slots at Blacksmith -> Tempering FIRST, then Imprint core Aspects at Occultist -> Imprint Aspect.",
        action_tr="Torment'e girmeden önce 750+ eşyalarına önce Demirci'de Temper bas, ardından Büyücü'de (Occultist) build'inin temel Aspect'lerini ekle.",
    ),
    ProgressionMilestone(
        id="pit20_torment1",
        stage_tag="Torment 1",
        title_en="Clear The Pit Tier 20 to Unlock Torment 1",
        title_tr="The Pit Kademe 20'yi Geçip Torment 1'i Aç",
        action_en="Open The Pit monolith in Cerrigar, clear Tier 20 within the timer, then switch World Difficulty at the Cerrigar statue to Torment 1 (Ancestral drops & Mythics unlock!).",
        action_tr="Cerrigar şehrindeki The Pit anıtından Kademe 20'yi süre içinde bitir, ardından heykelden zorluğu Torment 1'e çek (Ancestral ve Mythic eşyalar artık düşebilir!).",
    ),
    ProgressionMilestone(
        id="caps_t1",
        stage_tag="Torment 1",
        title_en="Hit Torment Survival Caps (1,000 Armor & 70% All Resist)",
        title_tr="Hayatta Kalma Sınırlarını Doldur (1.000 Armor & %70 Direnç)",
        action_en="Open 'C -> Stats & Materials' and scan caps here! Fix gaps with Armor Temper, Grand Diamonds in Jewelry, and Alchemist Incenses (Song of the Mountain + Soothing Spices).",
        action_tr="Oyunda 'C → Stats & Materials' açıp buradan tara! Eksikleri Armor Temper, takılara Grand Diamond ve Alchemist Tütsüleri (Song of the Mountain + Soothing Spices) ile kapat.",
    ),
    ProgressionMilestone(
        id="glyphs_lv15",
        stage_tag="Torment 1–2",
        title_en="Level All 5 Paragon Glyphs to Level 15 in The Pit",
        title_tr="5 Paragon Glyph'inin Tamamını The Pit'te Seviye 15 Yap",
        action_en="Press F5 for your Paragon & Glyph Helper. Leveling every socketed Glyph to 15 expands its board radius and unlocks secondary multipliers.",
        action_tr="Paragon & Glyph Panelini (F5) aç. Tüm 5 Glyph'i Seviye 15'e çıkararak etki alanlarını büyüt ve ikincil bonusları aktif et.",
    ),
    ProgressionMilestone(
        id="lair_boss_uniques",
        stage_tag="Torment 2",
        title_en="Target-Farm Build Uniques from Lair Boss Ladder",
        title_tr="Build Unique'lerini Lair Boss Zincirinden Düşür",
        action_en="Use Helltide Living Steel (Grigoire), Whisper Hearts (Varshan), NMD Fear (Beast in the Ice), and Exquisite Blood (Lord Zir) to farm your build's BiS Uniques -> Duriel & Andariel.",
        action_tr="Living Steel (Grigoire), Malignant Heart (Varshan), Distilled Fear (Beast in the Ice) ve Exquisite Blood (Lord Zir) ile hedef Unique'leri ve Duriel/Andariel anahtarlarını kas.",
    ),
    ProgressionMilestone(
        id="glyphs_lv46_mw",
        stage_tag="Torment 3",
        title_en="Push All 5 Glyphs to Level 46 & Masterwork 8/12+",
        title_tr="5 Glyph'i Seviye 46'ya Çıkar ve Masterwork 8/12+ Bas",
        action_en="Glyph Level 46 upgrades every Glyph to Legendary (massive x% multiplicative damage!). Farm Obducite in Nightmare Dungeons & Infernal Hordes for Masterworking.",
        action_tr="Glyph Seviye 46 her Glyph'i Legendary yapar (dev x% hasar çarpanı!). Masterworking için Nightmare Dungeons ve Infernal Hordes'tan Obducite kas.",
    ),
    ProgressionMilestone(
        id="torment4_endgame",
        stage_tag="Torment 4",
        title_en="Unlock Torment 4 (Pit 65) & Switch Stage to Endgame",
        title_tr="Torment 4'ü (Pit 65) Aç ve Aşamayı 'Endgame' Yap",
        action_en="Clear Pit Tier 65, re-verify 1,000 Armor & 70% Resist after the -1,000 / -100% T4 penalty, and switch Build Stage to 'Endgame' to filter strictly for 1GA+ Ancestrals!",
        action_tr="Pit 65'i geç, Torment 4 cezasından sonra 1.000 Armor & %70 Direnci tekrar doğrula ve Build Aşamasını 'Endgame' yapıp sadece 1GA+ Ancestral eşyaları süz!",
    ),
)
