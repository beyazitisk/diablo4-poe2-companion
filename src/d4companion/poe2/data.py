from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Poe2CampaignBonus:
    id: str
    act: str
    zone: str
    boss_or_quest: str
    reward_en: str
    reward_tr: str

    def reward(self, lang: str = "en") -> str:
        return self.reward_tr if lang == "tr" else self.reward_en


POE2_CAMPAIGN_BONUSES: tuple[Poe2CampaignBonus, ...] = (
    Poe2CampaignBonus(
        "act1_beira",
        "Act 1",
        "Clearfell",
        "Beira of the Rotten Pack",
        "+10% Cold Resistance (permanent)",
        "+%10 Buz Direnci (kalıcı)",
    ),
    Poe2CampaignBonus(
        "act1_crowbell",
        "Act 1",
        "Hunting Grounds",
        "The Crowbell",
        "+2 Weapon Set Passive Skill Points",
        "+2 Silah Seti Pasif Yetenek Puanı",
    ),
    Poe2CampaignBonus(
        "act1_king_mists",
        "Act 1",
        "Freythorn",
        "The King in the Mists",
        "+30 Maximum Spirit (permanent — mandatory!)",
        "+30 Maksimum Spirit (kalıcı — mutlaka al!)",
    ),
    Poe2CampaignBonus(
        "act1_candlemass",
        "Act 1",
        "Ogham Manor",
        "Candlemass, the Living Rite",
        "+20 Maximum Life (permanent)",
        "+20 Maksimum Can (kalıcı)",
    ),
    Poe2CampaignBonus(
        "act2_kabala",
        "Act 2",
        "Keth",
        "Kabala, Constrictor Queen",
        "+2 Weapon Set Passive Skill Points",
        "+2 Silah Seti Pasif Yetenek Puanı",
    ),
    Poe2CampaignBonus(
        "act2_garukhan",
        "Act 2",
        "Spires of Deshar",
        "Sisters of Garukhan Shrine",
        "+10% Lightning Resistance (permanent)",
        "+%10 Yıldırım Direnci (kalıcı)",
    ),
    Poe2CampaignBonus(
        "act2_sekhema",
        "Act 2",
        "Traitors' Passage → Trial of the Sekhemas",
        "Balbala → 1st Ascendancy Trial",
        "Unlock Ascendancy Class + First 2 Ascendancy Points",
        "Ascendancy Sınıfını ve İlk 2 Ascendancy Puanını Aç",
    ),
    Poe2CampaignBonus(
        "act3_azaka",
        "Act 3",
        "Jungle Ruins",
        "Mighty Silverfist",
        "+2 Weapon Set Passive Skill Points",
        "+2 Silah Seti Pasif Yetenek Puanı",
    ),
    Poe2CampaignBonus(
        "act3_ignagduk",
        "Act 3",
        "The Azak Bog",
        "Ignagduk, the Bog Witch",
        "+30 Maximum Spirit (permanent — mandatory!)",
        "+30 Maksimum Spirit (kalıcı — mutlaka al!)",
    ),
    Poe2CampaignBonus(
        "act3_venom",
        "Act 3",
        "The Venom Crypts",
        "Servi's Venom Draught Choice",
        "Choose Permanent Stun Threshold / Ailment Threshold / Mana Regen",
        "Kalıcı Stun Threshold / Ailment Threshold / Mana Regen Seçimi",
    ),
    Poe2CampaignBonus(
        "act3_blackjaw",
        "Act 3",
        "Jiquani's Machinarium",
        "Blackjaw, the Remnant",
        "+10% Fire Resistance (permanent)",
        "+%10 Ateş Direnci (kalıcı)",
    ),
    Poe2CampaignBonus(
        "act3_chaos_trial",
        "Act 3",
        "Chimeral Wetlands → Temple of Chaos",
        "Trial of Chaos (2nd Ascendancy)",
        "Earn Ascendancy Points 3 & 4 (+ Soul Core drops)",
        "3. ve 4. Ascendancy Puanlarını Kazan (+ Soul Core düşer)",
    ),
    Poe2CampaignBonus(
        "endgame_spirit",
        "Cruel / Interlude",
        "Azak Bog (Cruel / Interlude)",
        "Ignagduk + Campaign Finale Bonuses",
        "+40 Final Permanent Spirit (Reaches 100 Base Spirit!)",
        "+40 Son Kalıcı Spirit (Toplam 100 Temel Spirit'e Ulaş!)",
    ),
)


@dataclass(frozen=True)
class Poe2Milestone:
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


POE2_MILESTONES: tuple[Poe2Milestone, ...] = (
    Poe2Milestone(
        "poe2_act1_spirit",
        "Act 1–3",
        "Collect All Permanent Spirit (+100) & Resistance Bosses",
        "Tüm Kalıcı Spirit (+100) ve Direnç Bosslarını Topla",
        "Check the Campaign Permanent Bonuses checklist below — missing Ignagduk or King in the Mists costs 30–70 permanent Spirit!",
        "Aşağıdaki Kalıcı Kampanya Bonuslarını işaretle — Ignagduk veya King in the Mists bosslarını atlamak kalıcı 30–70 Spirit kaybettirir!",
    ),
    Poe2Milestone(
        "poe2_ascend_4",
        "Lv 22–45",
        "Complete Trial of Sekhemas (2 pts) & Trial of Chaos (4 pts)",
        "Trial of Sekhemas (2 Puan) ve Trial of Chaos'u (4 Puan) Bitir",
        "Press F5 for your Ascendancy order. In Sekhemas, stack Honour Resistance Relics before attempting higher floors.",
        "Ascendancy sıran için F5'e bas. Sekhemas'ta üst katlara girmeden önce mutlaka Honour Resistance Relic'leri tak.",
    ),
    Poe2Milestone(
        "poe2_res_cap",
        "Maps T1",
        "Cap Elemental Resistances at 75% Before Atlas Mapping",
        "Atlas Haritalarına Girmeden Element Dirençlerini %75 Yap",
        "Act penalties cut your resistances sharply! Use Artificer's Orbs + Resistance Runes on armor/weapon sockets to fix cheap gaps.",
        "Bölüm cezaları dirençlerini ciddi düşürür! Eksikleri ucuza kapatmak için zırh soketlerine Artificer's Orb + Direnç Rune'u tak.",
    ),
    Poe2Milestone(
        "poe2_5link_gem",
        "Maps T1–5",
        "Upgrade Core Skill to 4-Socket (Lesser/Greater Jeweller's Orb)",
        "Ana Yeteneğini 4-5 Soket Yap (Lesser / Greater Jeweller's Orb)",
        "Press F4 to verify your Support Gem links and Spirit reservation budget. Never waste a Perfect Jeweller's Orb on a temporary skill.",
        "Support Gem dizilimini ve Spirit bütçeni F4 ile kontrol et. Geçici bir yeteneğe asla Perfect Jeweller's Orb harcama.",
    ),
    Poe2Milestone(
        "poe2_anoint",
        "Maps T6–10",
        "Instill (Anoint) Your Amulet with 3 Distilled Emotions",
        "Kolyene 3 Distilled Emotion ile Önemli Pasif (Anoint) Bas",
        "Right-click a Distilled Emotion in town to anoint your build's target Notable directly onto your Amulet for a huge DPS/defense spike.",
        "Şehirde Distilled Emotion'a sağ tıklayarak build'inin hedef Notable pasifini doğrudan kolyene bas (devasa hasar/savunma artışı).",
    ),
    Poe2Milestone(
        "poe2_ascend_8",
        "Maps T10–14",
        "Unlock Ascendancy Points 5–8 (3-Floor Sekhemas / 10-Room Chaos)",
        "5–8. Ascendancy Puanlarını Aç (Sekhemas / 10 Oda Chaos)",
        "Keep Chaos Resistance above 30%+ and Honour Resistance at 75% before running your 3rd & 4th Ascendancy trials.",
        "3. ve 4. Ascendancy denemeleri öncesi Chaos Direncini %30+, Sekhemas için Honour Direncini %75 yap.",
    ),
    Poe2Milestone(
        "poe2_t15_waystones",
        "Waystone T15",
        "Sustain Tier 15 Waystones & Allocate Atlas Boss/Mechanic Points",
        "Kademe 15 Waystone Döngüsünü Kur & Atlas Puanlarını Dağıt",
        "Press Ctrl+C on Waystones before opening maps — our Waystone Danger Checker flags Ele Penetration / -Max Res brick mods instantly!",
        "Harita açmadan önce Waystone üzerinde Ctrl+C yap — Waystone Tehlike Kontrolcüsü Ele Pen / -Max Res gibi ölümcül modları anında uyarır!",
    ),
    Poe2Milestone(
        "poe2_pinnacles",
        "Pinnacle",
        "Clear Citadels, Breach/Ritual/Expedition & The Arbiter of Ash",
        "Citadel'leri, Breach/Ritual/Expedition ve Arbiter of Ash'i Yen",
        "Farm Iron/Copper/Stone Citadel Crisis Fragments on your Atlas to challenge The Arbiter of Ash in The Burning Monolith.",
        "Atlas'ta Demir/Bakır/Taş Citadel'lerden Crisis Fragment toplayıp Burning Monolith'te The Arbiter of Ash ile yüzleş.",
    ),
)


@dataclass(frozen=True)
class Poe2CurrencyEntry:
    name: str
    tier: str  # basic | socket | endgame | special
    use_en: str
    use_tr: str

    def use(self, lang: str = "en") -> str:
        return self.use_tr if lang == "tr" else self.use_en


POE2_CURRENCY_GUIDE: tuple[Poe2CurrencyEntry, ...] = (
    Poe2CurrencyEntry(
        "Salvage Bench vs Disenchant (Town Rule)",
        "basic",
        "Items with Quality (+%) or Rune Sockets -> SALVAGE BENCH (gives Whetstones/Scraps/Artificer Shards). Plain junk Rares -> DISENCHANT at vendor (gives Regal Shards) or Sell for Gold.",
        "Kaliteli (+%) veya Soketli eşyalar -> SALVAGE BENCH (Whetstone/Scrap/Artificer Shard verir). Düz çöp Sarı (Rare) eşyalar -> Satıcıda DISENCHANT (Regal Shard) veya Altına sat.",
    ),
    Poe2CurrencyEntry(
        "No Orb of Scouring Warning!",
        "basic",
        "Path of Exile 2 has NO Orb of Scouring — you cannot wipe a Rare back to Normal. Every Orb click is permanent; always inspect open Prefixes (X/3) & Suffixes (Y/3) with Ctrl+Alt+C first!",
        "Path of Exile 2'de Orb of Scouring YOKTUR — bir Rare eşyayı sıfırlayamazsın. Her Orb basışı kalıcıdır; önce Ctrl+Alt+C ile açık Prefix (X/3) ve Suffix (Y/3) yuvalarına bak!",
    ),
    Poe2CurrencyEntry(
        "Transmutation / Augmentation (Normal / Greater / Perfect)",
        "basic",
        "Upgrade white -> blue (1 mod -> 2 mods). Greater & Perfect variants enforce higher minimum modifier tiers so you stop rolling low-level junk on high iLvl bases.",
        "Beyazı Mavi'ye çevirir (1 mod -> 2 mod). Greater ve Perfect versiyonları yüksek minimum mod kademesi (Tier) zorlayarak düşük seviye çöp stat gelmesini önler.",
    ),
    Poe2CurrencyEntry(
        "Regal Orb & Essences",
        "basic",
        "Regal upgrades a 2-mod Magic item to Rare (+1 mod). Essences upgrade Normal -> Magic or Magic -> Rare while GUARANTEEING a targeted mod category (Life, Speed, Resist, etc.).",
        "Regal 2 modlu Mavi eşyayı Rare yapar (+1 mod). Essence'lar Normal->Mavi veya Mavi->Rare yaparken belirli bir stat türünü (Can, Hız, Direnç vb.) GARANTİLER.",
    ),
    Poe2CurrencyEntry(
        "Exalted Orb",
        "basic",
        "Primary trade currency AND adds 1 random modifier to a Rare item with an open Prefix or Suffix slot (up to 6 total: 3 Prefixes + 3 Suffixes).",
        "Ana ticaret para birimidir VE boş Prefix/Suffix yuvası olan Rare eşyaya +1 rastgele stat ekler (en fazla 3 Prefix + 3 Suffix = 6 mod).",
    ),
    Poe2CurrencyEntry(
        "Artificer's Orb, Runes & Soul Cores",
        "socket",
        "Artificer's Orb adds sockets (up to 2 on 2H/Body, 1 on Helm/Gloves/Boots/1H). Runes give reliable Res/Life/Damage; Soul Cores (Trial of Chaos) give powerful endgame effects — note Soul Cores give DIFFERENT stats in Weapons vs Armour!",
        "Artificer's Orb soket açar (Zırh/2H'de 2, Miğfer/Eldiven/Bot/1H'de 1). Rune'lar ucuz Direnç/Hasar verir; Soul Core'lar (Trial of Chaos) üst seviye bonus verir — dikkat: Soul Core Silah ile Zırhta FARKLI stat verir!",
    ),
    Poe2CurrencyEntry(
        "Distilled Emotions (Delirium & Amulet Anoints)",
        "special",
        "Two uses: (1) Right-click to Instill (Anoint) a Passive Tree Notable onto an Amulet using 3 Emotions, or (2) Apply to Waystones to add Delirium fog & extra loot.",
        "İki kullanımı vardır: (1) Sağ tıklayıp 3 Emotion ile Kolyene Pasif Ağacı Notable'ı (Anoint) bas, veya (2) Waystone'a ekleyip Delirium sisi ve ekstra ganimet kazan.",
    ),
    Poe2CurrencyEntry(
        "Omens (Ritual)",
        "endgame",
        "Activate in your inventory to steer Chaos / Exalted / Annulment / Vaal Orbs deterministically (e.g. 'next Exalted only adds a Prefix', 'next Chaos removes lowest-level mod'). Crucial for high-budget crafts.",
        "Çantanda aktif bırakarak Chaos / Exalted / Annulment / Vaal Orb'ları yönlendirir (örn. 'sıradaki Exalt sadece Prefix eklesin', 'Chaos en düşük seviye modu silsin'). Yüksek bütçeli craft'ın anahtarıdır.",
    ),
    Poe2CurrencyEntry(
        "Chaos / Annulment / Divine / Fracturing / Vaal Orbs",
        "endgame",
        "Chaos replaces 1 random mod; Annulment removes 1 random mod; Divine rerolls numeric values within existing tiers; Fracturing locks 1 mod permanently on 4+ mod Rares; Vaal corrupts irreversibly (can add extra socket/enchant or brick!).",
        "Chaos 1 rastgele modu değiştirir; Annulment 1 modu siler; Divine mevcut tier içindeki sayıları yeniden zarlar; Fracturing 4+ modlu Rare'de 1 modu kalıcı kilitler; Vaal geri dönülmez bozar (ekstra soket/enchant verebilir veya eşyayı yakabilir!).",
    ),
)


@dataclass(frozen=True)
class Poe2BossRow:
    mechanic: str
    fragment: str
    boss: str
    key_rewards_en: str
    key_rewards_tr: str

    def rewards(self, lang: str = "en") -> str:
        return self.key_rewards_tr if lang == "tr" else self.key_rewards_en


POE2_BOSS_LADDER: tuple[Poe2BossRow, ...] = (
    Poe2BossRow(
        "Atlas Citadels (Iron / Copper / Stone)",
        "3x Crisis Fragments (Faded, Ancient, Weathered)",
        "The Arbiter of Ash (Burning Monolith)",
        "Pinnacle Uniques (Morior Invictus, Sacred Flame, Ab Aeterno) + Boss Atlas Points",
        "Pinnacle Unique'ler (Morior Invictus, Sacred Flame vb.) + Boss Atlas Puanları",
    ),
    Poe2BossRow(
        "Breach Maps",
        "300x Breach Splinters → Breachstone",
        "Xesht, We That Are One",
        "Hand of Wisdom and Action (HoWA), Xoph's Blood, Breach Rings + Breach Atlas Points",
        "Hand of Wisdom and Action (HoWA), Breach Yüzükleri + Breach Atlas Puanları",
    ),
    Poe2BossRow(
        "Delirium Maps",
        "300x Simulacrum Splinters → Simulacrum",
        "Kosis & Omniphobia (15 Waves)",
        "Distilled Emotions, Megalomaniac, Melting Maelstrom + Delirium Atlas Points",
        "Distilled Emotion'lar, Megalomaniac, Melting Maelstrom + Delirium Atlas Puanları",
    ),
    Poe2BossRow(
        "Ritual Maps",
        "An Audience with the King (Ritual Altar)",
        "The King in the Mists (Crux of Nothingness)",
        "Ingenuity Belt, High-Tier Omens, From Nothing Jewel + Ritual Atlas Points",
        "Ingenuity Kemeri, Üst Seviye Omen'lar, From Nothing Jewel + Ritual Atlas Puanları",
    ),
    Poe2BossRow(
        "Expedition Logbooks",
        "Level 79+ Logbook Boss Area",
        "Olroth, Origin of the Fall",
        "Olroth's Resolve, Heroic Tragedy Timeless Jewel + Expedition Atlas Points",
        "Olroth's Resolve, Heroic Tragedy Jewel + Expedition Atlas Puanları",
    ),
    Poe2BossRow(
        "Trial of Chaos (10 Rooms)",
        "3x Fates (Cowardly, Deadly, Victorious)",
        "The Trialmaster",
        "Mahuxotl's Machination, Adorned Diamond, Rare Soul Cores",
        "Mahuxotl's Machination, Adorned Elması, Nadir Soul Core'lar",
    ),
)


@dataclass(frozen=True)
class Poe2GlossaryEntry:
    term: str
    en: str
    tr: str

    def text(self, lang: str = "en") -> str:
        return self.tr if lang == "tr" else self.en


POE2_GLOSSARY: tuple[Poe2GlossaryEntry, ...] = (
    Poe2GlossaryEntry("Prefix & Suffix (3+3)", "Every Rare piece of gear can hold at most 3 Prefixes (usually Life, Energy Shield, Armour, Movement Speed, Flat Damage, Spirit) and 3 Suffixes (usually Resistances, Attributes, Attack/Cast Speed, Crit). Press Ctrl+Alt+C to see exact counts!", "Her Rare eşya en fazla 3 Prefix (genelde Can, Energy Shield, Zırh, Hareket Hızı, Düz Hasar, Spirit) ve 3 Suffix (genelde Dirençler, STR/DEX/INT, Saldırı/Büyü Hızı, Crit) alabilir. Tam sayıyı görmek için Ctrl+Alt+C bas!"),
    Poe2GlossaryEntry("Modifier Tier (T1 = Best)", "In Path of Exile 2's advanced view (Alt / Ctrl+Alt+C), Tier 1 is the strongest possible roll bracket for that stat on that item level.", "Path of Exile 2'de (Alt / Ctrl+Alt+C) Tier 1, o stat için ulaşılabilecek en güçlü kademedir; sayı küçüldükçe stat güçlenir."),
    Poe2GlossaryEntry("Spirit", "A dedicated resource used to reserve permanent buffs, Auras, Heralds, Cast-on-X meta triggers, and Minions. Campaign bosses grant 100 base Spirit; Body Armours, Amulets, and Sceptres can roll extra Spirit.", "Kalıcı buff, Aura, Herald, Cast-on-X tetikleyici ve Minion çağırmak için kullanılan kaynak. Kampanya bossları 100 temel Spirit verir; Göğüslük, Kolye ve Sceptre ekstra Spirit verebilir."),
    Poe2GlossaryEntry("Waystone", "Path of Exile 2's endgame Map items (Tier 1 to Tier 15+). Insert into Atlas Map Device nodes. Higher Tiers drop better iLvl gear but carry deadlier monster modifiers.", "Path of Exile 2'nin endgame harita taşları (Kademe 1'den 15+'ya). Atlas harita cihazına takılır. Yüksek kademe daha iyi iLvl eşya düşürür ama tehlikeli modlar içerir."),
    Poe2GlossaryEntry("Item Level (iLvl)", "Hidden level of the drop determined by the zone/Waystone level. High iLvl (78–82+) unlocks Tier 1 modifiers like 35% Movement Speed and +5 Skill Levels.", "Eşyanın düştüğü bölge seviyesine göre belirlenen gizli seviye. Yüksek iLvl (78–82+) %35 Hareket Hızı ve +5 Yetenek Seviyesi gibi Tier 1 modların kilidini açar."),
    Poe2GlossaryEntry("Salvage Bench vs Disenchant", "Always Salvage items with Quality (+%) or Rune Sockets at the Salvage Bench for upgrade currency; Disenchant plain unwanted Rares at a vendor for Regal Shards.", "Üzerinde Kalite (+%) veya Soket olan eşyaları her zaman Salvage Bench'te parçala; düz istenmeyen Rare eşyaları Regal Shard için satıcıda Disenchant yap."),
    Poe2GlossaryEntry("Runes & Soul Cores", "Socketed into gear using Artificer's Orbs. Runes fix Resistances or add base damage early; Soul Cores drop from Trial of Chaos and provide stronger, distinct bonuses in Weapons vs Armour.", "Artificer's Orb ile açılan soketlere takılır. Rune'lar erken oyunda direnç/hasar çözer; Soul Core'lar Trial of Chaos'tan düşer ve Silah/Zırhta farklı güçlü etkiler verir."),
    Poe2GlossaryEntry("Anoint (Distilled Emotions)", "Applying 3 Distilled Emotions to an Amulet allocates a Passive Skill Tree Notable permanently without spending passive points to travel there.", "Kolyene 3 adet Distilled Emotion basarak Pasif Ağacı'nın uzak bir yerindeki Notable yeteneğini puan harcamadan kalıcı olarak açmanı sağlar."),
    Poe2GlossaryEntry("Omen", "Ritual meta-crafting items held in inventory that modify your next Chaos, Exalted, Annulment, or Vaal Orb outcome (e.g., targeting only Prefixes or Suffixes).", "Ritual'dan düşen ve çantanda durduğunda sıradaki Chaos, Exalted, Annulment veya Vaal Orb'un davranışını yönlendiren (örn. sadece Prefix hedefleyen) craft eşyaları."),
    Poe2GlossaryEntry("Jeweller's Orbs (Lesser / Greater / Perfect)", "Add Support Gem sockets directly to your Skill Gems (3 → 4 → 5 support links). Skills hold sockets in PoE 2, NOT your armor!", "Support Gem yuvalarını doğrudan Yetenek Taşına (Skill Gem) ekler (3 → 4 → 5 bağlantı). PoE 2'de yetenek soketleri zırhta değil, doğrudan Skill Gem'in üzerindedir!"),
    Poe2GlossaryEntry("Honour (Trial of the Sekhemas)", "Secondary health pool during Sanctum/Sekhemas Ascendancy runs. Taking hits drains Honour; stacking 75% Honour Resistance Relics makes trials drastically easier.", "Trial of the Sekhemas (Ascendancy) sırasında çalışan ikinci can barı. Hasar aldıkça düşer; %75 Honour Resistance Relic takmak denemeyi çok kolaylaştırır."),
    Poe2GlossaryEntry("Chaos Resistance", "Unlike Elemental Resistances (Fire/Cold/Lightning), Chaos Resistance starts at 0% and is rarer on gear — yet high-tier Waystones and Ritual/Breach mobs deal massive Chaos bursts. Aim for 40%–75% in endgame!", "Element dirençlerinden farklı olarak %0 başlar ve eşyada daha nadir gelir; ancak yüksek Waystone ve Breach/Ritual yaratıkları ağır Chaos hasarı vurur. Endgame'de en az %40–%75 hedefle!"),
    Poe2GlossaryEntry("Weapon Set Passive Points", "Special passive points that let Weapon Set I (e.g. Bossing) and Weapon Set II (e.g. Map Clear / Curse) allocate different Passive Tree branches automatically on weapon swap!", "Silah Seti I (örn. Boss hasarı) ve Silah Seti II (örn. Harita temizleme / Lanet) arasında otomatik farklı pasif ağaç dalları kullanmanı sağlayan özel puanlar."),
    Poe2GlossaryEntry("Corrupted (Vaal Orb)", "Irreversible state — you can NEVER apply currency orbs, runes, or quality again (except benching nothing!). Can grant +1 extra socket, special implicit enchant, or reroll mods.", "Geri dönülmez durum — artık hiçbir Orb veya kalite basılamaz. Ekstra soket, özel enchant verebilir veya eşyanın statlarını bozabilir."),
)
