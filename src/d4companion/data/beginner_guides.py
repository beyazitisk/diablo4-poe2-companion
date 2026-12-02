from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SetupChecklistItem:
    id: str
    title_en: str
    title_tr: str
    detail_en: str
    detail_tr: str

    def title(self, lang: str = "en") -> str:
        return self.title_tr if lang == "tr" else self.title_en

    def detail(self, lang: str = "en") -> str:
        return self.detail_tr if lang == "tr" else self.detail_en


@dataclass(frozen=True)
class GlossaryEntry:
    term: str
    en: str
    tr: str

    def text(self, lang: str = "en") -> str:
        return self.tr if lang == "tr" else self.en


@dataclass(frozen=True)
class BossChainRow:
    activity_en: str
    activity_tr: str
    material: str
    summon_boss: str
    pinnacle_mat: str
    pinnacle_boss: str
    key_drops: str


SETUP_CHECKLIST: tuple[SetupChecklistItem, ...] = (
    SetupChecklistItem(
        id="windowed_fullscreen",
        title_en="Set Display Mode to Windowed (Fullscreen)",
        title_tr="Görüntü Modunu 'Windowed (Fullscreen)' Yap",
        detail_en="Options -> Graphics -> Display: Windowed (Fullscreen). Required so click-through overlays show cleanly on top of Diablo IV.",
        detail_tr="Options -> Graphics -> Display: Windowed (Fullscreen). Oyun içi overlay kartının görünmesi için zorunludur.",
    ),
    SetupChecklistItem(
        id="advanced_tooltips",
        title_en="Enable 'Advanced Tooltip Information' & 'Advanced Tooltip Compare'",
        title_tr="'Advanced Tooltip Information' ve 'Compare' Ayarlarını Aç",
        detail_en="Options -> Gameplay -> check BOTH Advanced Tooltip boxes. Shows roll ranges [min-max] and enables side-by-side Shift-Compare scans!",
        detail_tr="Options -> Gameplay -> iki Advanced Tooltip kutusunu da işaretle. Stat aralıklarını gösterir ve Shift-Compare taramasını açar!",
    ),
    SetupChecklistItem(
        id="equip_pet",
        title_en="Equip a Pet in Wardrobe (Free Auto-Loot!)",
        title_tr="Wardrobe'dan Ücretsiz Bir Pet (Evcil Hayvan) Tak",
        detail_en="Visit the Wardrobe in any major town -> Pets tab -> equip a dog/cat. Your Pet automatically picks up Gold, Herbs, Obols, and Materials!",
        detail_tr="Şehirdeki Wardrobe -> Pets sekmesinden ücretsiz bir Pet tak. Altın, bitki, Obol ve materyalleri otomatik toplar!",
    ),
    SetupChecklistItem(
        id="salvage_vs_sell",
        title_en="Salvage Legendaries at Blacksmith (Never Sell Early!)",
        title_tr="Legendary Eşyaları Satma, Blacksmith'te Parçala (Salvage)!",
        detail_en="Salvaging a Legendary permanently saves/upgrades its Aspect inside your Codex of Power AND gives crafting materials. Only sell when broke on Gold.",
        detail_tr="Legendary parçalayınca içindeki Aspect kalıcı olarak Codex of Power'a işlenir ve yüksek rol geldikçe güncellenir.",
    ),
    SetupChecklistItem(
        id="temper_before_enchant",
        title_en="Always Temper FIRST, Enchant SECOND",
        title_tr="Her Zaman ÖNCE Temper Yap, SONRA Enchant Yap",
        detail_en="Go to Blacksmith -> Tempering tab before spending Gold at the Occultist. If Tempers miss, you saved millions of Gold!",
        detail_tr="Occultist'te altın yakmadan önce Blacksmith -> Tempering dene. Temper tutmazsa milyonlarca altın çöpe gitmemiş olur!",
    ),
    SetupChecklistItem(
        id="paragon_ctrl_click",
        title_en="Use Ctrl + Left Click in Paragon Board",
        title_tr="Paragon Ekranında 'Ctrl + Sol Tık' Kısayolunu Kullan",
        detail_en="Holding Ctrl while clicking a distant Paragon node automatically allocates the shortest valid path straight to it — saves tons of clicking!",
        detail_tr="Paragon'da uzak bir düğüme Ctrl + Sol Tık yaparsan oyun en kısa yolu tek tıkla otomatik çizer!",
    ),
    SetupChecklistItem(
        id="alchemist_stack",
        title_en="Stack 1 Elixir + up to 3 Alchemist Incenses (Huge Base-Game Buff!)",
        title_tr="Alchemist'ten 1 İksir + 3 Farklı Tütsü (Incense) Aynı Anda Kullan",
        detail_en="You can run 1 Elixir + 3 Incenses (Type I, II, III) simultaneously for +Armor, +All Resist, +Max Life, and +XP — huge power boost without DLC!",
        detail_tr="Aynı anda 1 Elixir + 3 farklı tipte Incense (Song of the Mountain +300 Armor, Reddamine Buzz +500 Can, Soothing Spices +%10 Direnç) yakabilirsin!",
    ),
)


GLOSSARY_ENTRIES: tuple[GlossaryEntry, ...] = (
    GlossaryEntry(
        "Lucky Hit",
        "A two-step proc chance: first your skill's Lucky Hit Chance rolls, then the effect's % chance rolls. Example: 50% skill Lucky Hit x 20% effect = 10% real proc chance per hit.",
        "İki aşamalı tetiklenme şansıdır: önce yeteneğin Lucky Hit şansı, sonra efektin yüzdesi tutar. Örn: %50 yetenek x %20 efekt = vuruş başına %10 gerçek şans.",
    ),
    GlossaryEntry(
        "Overpower",
        "A pale-blue (or orange if also a Crit) bonus damage hit that scales off your Maximum Life + Fortify. Base chance is 3% unless guaranteed by a skill or Unique.",
        "Maksimum Canın + Fortify değerinle ölçeklenen ekstra büyük vuruştur (açık mavi, kritikle birleşirse turuncu görünür). Temel şansı %3'tür.",
    ),
    GlossaryEntry(
        "Vulnerable",
        "A status effect (purple glow on enemy HP bar) that makes enemies take x20% more multiplicative damage — plus scales with Vulnerable Damage stats.",
        "Düşman can barında mor parıltı oluşturan zayıflatmadır; düşmanın doğrudan x%20 daha fazla hasar almasını sağlar.",
    ),
    GlossaryEntry(
        "Fortify",
        "A dark-red sheen filling your Life globe. When your Fortify amount exceeds your current Life, you are Fortified and take 15% reduced damage automatically.",
        "Can kürenin üzerinde koyu kırmızı dolgu oluşturur. Fortify miktarın mevcut canını geçtiğinde otomatik %15 hasar azaltma kazanırsın.",
    ),
    GlossaryEntry(
        "Berserking",
        "A Barbarian buff giving +25% multiplicative Damage and +15% Movement Speed while active. Many Barbarian aspects & glyphs require high Berserking uptime.",
        "Barbarian'a aktifken x%25 hasar ve +%15 hareket hızı veren öfke buff'ıdır. Çoğu Barbarian buildi bunu sürekli açık tutar.",
    ),
    GlossaryEntry(
        "Unstoppable",
        "Breaks you out of Stun, Freeze, Fear, and Knockdown and makes you immune to Crowd Control while active (e.g. Rallying Cry, Iron Skin, Teleport).",
        "Sersemletme, dondurma ve korku gibi kitle kontrollerini anında kırar ve aktifken bağışıklık verir (Rallying Cry, Teleport vb.).",
    ),
    GlossaryEntry(
        "Greater Affix (GA / *)",
        "An Ancestral item (800 Item Power) where 1 to 4 affixes roll with a glowing red star (*) at 1.5x the maximum possible stat value!",
        "800 Item Power Ancestral eşyalarda yanında parlak yıldız (*) bulunan ve maksimum değerin 1.5 katı gelen süper statlardır!",
    ),
    GlossaryEntry(
        "Codex of Power",
        "Your permanent account library of Legendary Aspects. Salvaging a higher-rolled Legendary at the Blacksmith upgrades the Aspect in your Codex forever.",
        "Legendary Aspect'lerin kalıcı kütüphanesidir. Blacksmith'te daha yüksek değerli bir Legendary parçaladığında Codex kalıcı olarak güçlenir.",
    ),
    GlossaryEntry(
        "Tempering (Blacksmith)",
        "Adds 1–2 extra build-targeted affixes from Tempering Manuals you loot. Always do Tempering FIRST before Enchanting so you don't waste Gold.",
        "Blacksmith'te Tempering Manual ile eşyaya 1–2 hedef stat ekleme işlemidir. Eşya bozulursa altın kaybetmemek için her zaman EN ÖNCE yapılır.",
    ),
    GlossaryEntry(
        "Bricking & Scroll of Restoration",
        "When an item runs out of Temper charges without hitting the stat you wanted. Use a Scroll of Restoration (drops in Base Game from Infernal Hordes Materials Chest!) to reset charges once.",
        "Eşyanın Temper haklarının istediğin stat gelmeden bitmesidir. Temel oyunda Infernal Hordes Materials sandığından düşen Scroll of Restoration ile hakları sıfırlayabilirsin!",
    ),
    GlossaryEntry(
        "Enchanting (Occultist)",
        "Rerolls ONE unwanted affix on a Rare or Legendary item at the Occultist -> Enchant Item tab. Once you pick a slot to reroll, only that line can be rerolled again.",
        "Occultist -> Enchant Item sekmesinde istemediğin TEK bir statı değiştirmeni sağlar. Bir satırı seçtikten sonra sadece o satırı tekrar çevirebilirsin.",
    ),
    GlossaryEntry(
        "Masterworking & Obducite",
        "Endgame Blacksmith upgrades (ranks 1–12) boosting all affixes by +5% per rank, with +25% crits on a random stat at ranks 4, 8, and 12. Uses Obducite from Nightmare Dungeons & Infernal Hordes.",
        "Blacksmith'te 1–12 arası tüm statları güçlendirme sistemidir (4, 8 ve 12. seviyede rastgele bir stat +%25 crit alır). Obducite gerektirir.",
    ),
    GlossaryEntry(
        "Murmuring Obols",
        "Purple currency spent at the Purveyor of Curiosities in town to gamble specific gear slots (best way to hunt missing Legendary Aspects and early Ancestrals).",
        "Şehirdeki Purveyor of Curiosities NPC'sinde belirli slotlardan eşya çekmek için kullanılan mor para birimidir. Eksik Aspect aramanın en hızlı yoludur.",
    ),
    GlossaryEntry(
        "Armor Cap (1,000) & Resist Cap (70%)",
        "Physical Damage Reduction caps at 1,000 Armor (85% DR). Elemental Resistances cap at 70%. Each Torment tier subtracts -250 Armor and -25% All Res, so re-check caps every Torment jump!",
        "Zırh sınırı 1.000 Armor (%85 fiziksel koruma), direnç sınırı %70'tir. Her Torment kademesi -250 Armor ve -%25 Direnç düşürür; her Torment geçişinde tekrar kontrol et!",
    ),
    GlossaryEntry(
        "The Pit of the Artificer",
        "Timed dungeon in Cerrigar that unlocks Torment 1–4 difficulties AND levels up your Paragon Glyphs (push every Glyph to Lv 15, then Lv 46!).",
        "Cerrigar şehrindeki süreli zindandır. Torment 1–4 zorluklarını açar ve Paragon Glyph'lerini 15 -> 46 -> 100 seviyelerine yükseltir.",
    ),
    GlossaryEntry(
        "Infernal Hordes",
        "Wave-based Base-Game arena (opened with Infernal Compasses). Best solo source for Obducite, Gold, Greater Affix chests, and Scrolls of Restoration!",
        "Dalga tabanlı temel oyun arenasıdır. DLC olmadan Obducite, Altın, GA eşya ve Scroll of Restoration kasmanın en verimli yeridir!",
    ),
    GlossaryEntry(
        "Lair Bosses & Mythic Uniques",
        "Target-farmable bosses (Varshan, Grigoire, Lord Zir, Beast in the Ice, Duriel, Andariel) with fixed Unique drop tables and the highest Mythic Unique (purple) drop chance.",
        "Sabit Unique düşürme listesi olan çağrılabilir boss'lardır (Duriel, Andariel, Grigoire vb.). Mor renkli Mythic Unique'lerin ana kaynağıdır.",
    ),
)


BOSS_LADDER: tuple[BossChainRow, ...] = (
    BossChainRow(
        activity_en="Helltide Tortured Gift Chests",
        activity_tr="Helltide Sandıkları (Living Steel / Mystery)",
        material="Living Steel",
        summon_boss="Grigoire, The Galvanic Saint (Hall of the Penitent)",
        pinnacle_mat="Shard of Agony",
        pinnacle_boss="Echo of Duriel (Gaping Crevasse)",
        key_drops="Ramaladni's Magnum Opus, Rage of Harrogath -> Duriel drops Tuskhelm of Joritz & Mythics!",
    ),
    BossChainRow(
        activity_en="Tree of Whispers & Grotesque Debtors",
        activity_tr="Tree of Whispers Sandıkları & Harita Görevleri",
        material="Malignant Hearts",
        summon_boss="Echo of Varshan (Malignant Burrow)",
        pinnacle_mat="Mucus-Slick Egg",
        pinnacle_boss="Echo of Duriel (Gaping Crevasse)",
        key_drops="Ring of Red Furor, Tal Rasha's Loop -> Duriel drops BiS Uniques & Mythics!",
    ),
    BossChainRow(
        activity_en="Nightmare Dungeons & Helltide",
        activity_tr="Nightmare Dungeons & Helltide",
        material="Distilled Fear",
        summon_boss="The Beast in the Ice (Glacial Fissure)",
        pinnacle_mat="Pincushioned Doll",
        pinnacle_boss="Echo of Andariel (Hanged Man's Hall)",
        key_drops="Paingorger's Gauntlets, Fist of Fate -> Andariel shares Duriel's Mythic & Unique table!",
    ),
    BossChainRow(
        activity_en="Helltide Blood Maiden & World Bosses",
        activity_tr="Helltide Blood Maiden & World Boss",
        material="Exquisite Blood",
        summon_boss="Lord Zir (Darkened Way)",
        pinnacle_mat="Sandscorched Shackle",
        pinnacle_boss="Echo of Andariel (Hanged Man's Hall)",
        key_drops="Arreat's Bearing, Yen's Blessing, Razorplate -> Andariel drops Mythics & top Uniques!",
    ),
)
