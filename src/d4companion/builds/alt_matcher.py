from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from d4companion.builds.schema import BuildProfile
from d4companion.data import DlcConfig
from d4companion.models import Item


@dataclass(frozen=True)
class AltBuildMatch:
    build_id: str
    build_name: str
    class_name: str
    verdict: str  # "KEEP" | "ENCHANT" | "ASPECT" | "META"
    matched_count: int = 0
    total_count: int = 0
    reason: str = ""
    is_meta_ref: bool = False


# Curated high-demand Diablo IV Season 16 Mythic & Class-Defining Uniques
# (protects players from salvaging BiS alt/meta drops even if they only imported 1 build!)
_META_UNIQUES: tuple[tuple[str, str, str, str], ...] = (
    # (unique_name, classes_label, en_note, tr_note)
    ("Harlequin Crest", "All Classes (Mythic)", "Universal BiS Mythic Helm (+4 All Skills & CDR)", "Tüm Sınıflar için Mythic BiS (+4 Tüm Yetenekler & CDR)"),
    ("Heir of Perdition", "All Classes (Mythic)", "Top DPS Mythic Helm (x60% Damage & Crit)", "En yüksek hasar veren Mythic Kask (x%60 Hasar & Kritik)"),
    ("Shroud of False Death", "All Classes (Mythic)", "BiS Mythic Chest (+1 to All Passives)", "Tüm Sınıflar için BiS Mythic Göğüslük (+1 Tüm Pasifler)"),
    ("Ring of Starless Skies", "All Classes (Mythic)", "BiS Mythic Ring (Resource Cost & x50% Damage)", "BiS Mythic Yüzük (Kaynak Azaltma & x%50 Hasar)"),
    ("Tyrael's Might", "All Classes (Mythic)", "Top Survival Mythic Chest (Max All Resist & DR)", "En iyi savunma Mythic Göğüslüğü (Maks Direnç & DR)"),
    ("The Grandfather", "Barbarian / Necromancer (Mythic)", "BiS Mythic 2H Sword (x100% Crit Damage)", "Barbarian / Necromancer BiS Mythic Çift El Kılıç"),
    ("Doombringer", "All Classes (Mythic)", "Survival Mythic 1H Sword (Max Life & DR)", "Hayatta kalma Mythic Tek El Kılıç (Maks Can & DR)"),
    ("Shattered Vow", "Barbarian / Druid / Spiritborn (Mythic)", "DoT / Execute Mythic Polearm", "DoT / İnfaz Mythic Gönderli Silah"),
    ("Fists of Fate", "Rogue / Sorcerer / Spiritborn", "Top Lucky Hit & Crowd Control Meta Gloves", "Rogue / Sorcerer / Spiritborn Lucky Hit Meta Eldiveni"),
    ("Tibault's Will", "All Classes", "Unstoppable Resource & Multiplicative Damage Pants", "Unstoppable ile Kaynak & Çarpanlı Hasar Pantolonu"),
    ("Banished Lord's Talisman", "Barbarian / Druid / Spiritborn / Necro", "Core Overpower Meta Amulet", "Overpower Build'lerinin Ana Meta Kolyesi"),
    ("Crown of Lucion", "All Classes", "High-DPS Core Skill Scaling Helm", "Core Yetenek Hasarını Katlayan Meta Kask"),
    ("Yen's Blessing", "All Classes", "All-Resist + Free Cooldown Cast Boots", "Yüksek Direnç & Ücretsiz Yetenek Tetikleyen Çizme"),
    ("Rakanoth's Wake", "All Classes", "Huge All-Resist & CDR Endgame Boots", "Yüksek Tüm Direnç & CDR Endgame Çizmesi"),
    ("Flickerstep", "All Classes", "Evade Ultimate Cooldown Reset Boots", "Evade ile Ultimate Süresi Sıfırlayan Meta Çizme"),
    ("Tuskhelm of Joritz the Mighty", "Barbarian", "Core Berserking Barbarian Meta Helm", "Berserking Barbarian Ana Meta Kaskı"),
    ("Ramaladni's Magnum Opus", "Barbarian", "Core Fury-Scaling Barbarian 1H Sword", "Fury Ölçekleyen Barbarian Ana Tek El Kılıcı"),
    ("Ugly Bastard Helm", "Barbarian", "Fire / Wrath of the Berserker Meta Helm", "Wrath of the Berserker Meta Kaskı"),
    ("Arreat's Bearing", "Barbarian", "Call of the Ancients Meta Pants", "Call of the Ancients Meta Pantolonu"),
    ("Cowl of the Nameless", "Rogue", "Core Lucky Hit & Trick Attacks Rogue Helm", "Rogue Lucky Hit Meta Kaskı"),
    ("Scoundrel's Kiss", "Rogue", "Rapid Fire Endgame Rogue Ring", "Rapid Fire Endgame Rogue Yüzüğü"),
    ("Skyhunter", "Rogue", "Precision Marksman Rogue Bow", "Marksman Rogue Meta Yayı"),
    ("Condemnation", "Rogue", "Combo Points Core Rogue Dagger", "Combo Points Rogue Ana Hançeri"),
    ("Axial Conduit", "Sorcerer", "Chain Lightning Endgame Sorcerer Pants", "Chain Lightning Sorcerer Ana Pantolonu"),
    ("Fractured Winterglass", "Sorcerer", "Frozen Orb / Conjuration Sorcerer Amulet", "Frozen Orb / Conjuration Sorcerer Kolyesi"),
    ("Tal Rasha's Iridescent Loop", "Sorcerer", "BiS Multi-Element Sorcerer Ring", "Çoklu Element Sorcerer BiS Yüzüğü"),
    ("Raiment of the Infinite", "Sorcerer", "Teleport Pull & Stun Speedfarm Chest", "Teleport Çekme & Sersemletme Sorcerer Göğüslüğü"),
    ("Tempest Roar", "Druid", "Storm / Tornado / Shred Werewolf Druid Helm", "Storm / Werewolf Druid Ana Kaskı"),
    ("Mjölnic Ryng", "Druid", "Cataclysm Unlimited Spirit Druid Ring", "Cataclysm Sınırsız Spirit Druid Yüzüğü"),
    ("Insatiable Fury", "Druid", "Pulverize / Werebear Meta Druid Chest", "Pulverize / Werebear Meta Druid Göğüslüğü"),
    ("Ring of Mendeln", "Necromancer", "Core Minion Necromancer Meta Ring", "Minion Necromancer Ana Meta Yüzüğü"),
    ("Blood Moon Breeches", "Necromancer", "Minion / Curse Overpower Necromancer Pants", "Minion / Curse Necromancer Meta Pantolonu"),
    ("Lidless Wall", "Necromancer", "Bone Storm Endless Barrier Shield", "Bone Storm Bariyer Kalkanı"),
    ("Rod of Kepeleke", "Spiritborn", "Core Spiritborn Endgame Quarterstaff", "Spiritborn Ana Endgame Asası"),
    ("Ring of the Midnight Sun", "Spiritborn", "Vigor Refund Core Spiritborn Ring", "Vigor İade Eden Ana Spiritborn Yüzüğü"),
    ("Harmony of Ebewaka", "Spiritborn", "Multi-Spirit Scaling Spiritborn Helm", "Çoklu Ruh Ölçekleyen Spiritborn Kaskı"),
)


def lookup_meta_unique_match(item: Item, lang: str = "en") -> AltBuildMatch | None:
    if item.rarity not in ("unique", "mythic") or not item.name:
        return None
    name_up = item.name.upper()
    for uname, cls_lbl, en_note, tr_note in _META_UNIQUES:
        if uname.upper() in name_up or fuzz.WRatio(name_up, uname.upper()) >= 86.0:
            return AltBuildMatch(
                build_id=f"meta_{uname.lower().replace(' ', '_')}",
                build_name=f"Meta Unique: {uname}",
                class_name=cls_lbl,
                verdict="META",
                reason=tr_note if lang == "tr" else en_note,
                is_meta_ref=True,
            )
    return None


def find_alt_build_matches(
    item: Item,
    active_build_id: str,
    other_builds: list[BuildProfile] | None = None,
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
    max_matches: int = 2,
) -> list[AltBuildMatch]:
    """Check if an item that didn't fit the active build is valuable for another saved build or meta alt."""
    if item.is_equipped or item.slot in ("gem", "unknown", "nightmare_sigil"):
        return []

    from d4companion.builds.evaluator import _evaluate_item_core

    matches: list[AltBuildMatch] = []
    verdict_prio = {"KEEP": 3, "ENCHANT": 2, "ASPECT": 1}

    for prof in other_builds or []:
        if prof.id == active_build_id:
            continue
        if prof.get_slot_rules(item.slot) is None:
            continue
        res = _evaluate_item_core(item=item, build=prof, dlc_config=dlc_config, lang=lang)
        if res.verdict in ("KEEP", "ENCHANT", "ASPECT"):
            n_m = len(res.matched_affixes)
            n_t = len(item.affixes)
            if res.unique_match:
                reason = (
                    f"Hedef Unique ({res.unique_match})"
                    if lang == "tr"
                    else f"Target Unique ({res.unique_match})"
                )
            elif res.aspect_match and res.verdict == "ASPECT":
                reason = f"Aspect: {res.aspect_match}"
            else:
                reason = f"{n_m}/{n_t} stat" if lang == "tr" else f"{n_m}/{n_t} affixes"
            matches.append(
                AltBuildMatch(
                    build_id=prof.id,
                    build_name=prof.name,
                    class_name=prof.class_name,
                    verdict=res.verdict,
                    matched_count=n_m,
                    total_count=n_t,
                    reason=reason,
                    is_meta_ref=False,
                )
            )

    matches.sort(key=lambda m: (verdict_prio.get(m.verdict, 0), m.matched_count), reverse=True)
    top = matches[:max_matches]

    # Always append Season 16 Meta Unique alert if item is a high-demand Unique/Mythic not already matched
    if len(top) < max_matches:
        meta = lookup_meta_unique_match(item, lang=lang)
        if meta is not None:
            top.append(meta)

    return top
