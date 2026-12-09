from __future__ import annotations

import re
from typing import Literal

from rapidfuzz import fuzz

from d4companion.models import Affix

from .schema import AffixPriority, BuildProfile, SlotRules

LootStrictness = Literal["relaxed", "balanced", "strict"]

# Curated Mythic Unique names (formerly Uber Uniques) — NEVER suggest salvaging a Mythic!
MYTHIC_UNIQUE_NAMES: frozenset[str] = frozenset(
    {
        "harlequin crest",
        "tyrael's might",
        "ring of starless skies",
        "the grandfather",
        "doombringer",
        "andariel's visage",
        "melted heart of selig",
        "ahavarion, spear of lycander",
        "shroud of false death",
        "heir of perdition",
        "shattered vow",
        "nesekem, the herald",
    }
)

# Category skill-rank affixes -> specific skill-rank keys that belong to that family.
# When an item has `+2 to Imbuement Skills`, it semantically satisfies `+to Shadow Imbuement`!
SKILL_CATEGORY_MEMBERS: dict[str, frozenset[str]] = {
    "to_imbuement_skills": frozenset(
        {"to_shadow_imbuement", "to_poison_imbuement", "to_cold_imbuement"}
    ),
    "to_core_skills": frozenset(
        {
            "to_rapid_fire",
            "to_barrage",
            "to_twisting_blades",
            "to_flurry",
            "to_penetrating_shot",
            "to_whirlwind",
            "to_hammer_of_the_ancients",
            "to_upheaval",
            "to_rend",
            "to_double_swing",
            "to_lightning_storm",
            "to_pulverize",
            "to_landslide",
            "to_tornado",
            "to_shred",
            "to_stone_burst",
            "to_chain_lightning",
            "to_fireball",
            "to_ice_shards",
            "to_frozen_orb",
            "to_charged_bolts",
            "to_incinerate",
            "to_bone_spear",
            "to_blight",
            "to_blood_lance",
            "to_blood_surge",
            "to_sever",
            "to_quill_volley",
            "to_crushing_hand",
            "to_rake",
            "to_stinger",
        }
    ),
    "to_basic_skills": frozenset(
        {
            "to_puncture",
            "to_heartseeker",
            "to_forceful_arrow",
            "to_invigorating_strike",
            "to_blade_shift",
            "to_lunging_strike",
            "to_bash",
            "to_flay",
            "to_frenzy",
            "to_storm_strike",
            "to_earth_spike",
            "to_claw",
            "to_maul",
            "to_wind_shear",
            "to_fire_bolt",
            "to_frost_bolt",
            "to_spark",
            "to_arc_lash",
            "to_reap",
            "to_decompose",
            "to_hemorrhage",
            "to_bone_splinters",
        }
    ),
    "to_agility_skills": frozenset(
        {"to_dash", "to_shadow_step", "to_caltrops", "to_dance_of_knives"}
    ),
    "to_subterfuge_skills": frozenset(
        {"to_concealment", "to_dark_shroud", "to_smoke_grenade", "to_poison_trap"}
    ),
    "to_cutthroat_skills": frozenset(
        {
            "to_twisting_blades",
            "to_flurry",
            "to_invigorating_strike",
            "to_blade_shift",
            "to_dash",
            "to_shadow_step",
            "to_dance_of_knives",
        }
    ),
    "to_marksman_skills": frozenset(
        {
            "to_rapid_fire",
            "to_barrage",
            "to_penetrating_shot",
            "to_heartseeker",
            "to_puncture",
            "to_forceful_arrow",
            "to_rain_of_arrows",
        }
    ),
    "to_defensive_skills": frozenset(
        {
            "to_challenging_shout",
            "to_rallying_cry",
            "to_iron_skin",
            "to_ground_stomp",
            "to_flame_shield",
            "to_ice_armor",
            "to_teleport",
            "to_frost_nova",
            "to_earthen_bulwark",
            "to_cyclone_armor",
            "to_blood_howl",
            "to_debilitating_roar",
        }
    ),
    "to_brawling_skills": frozenset(
        {"to_war_cry", "to_charge", "to_kick", "to_leap"}
    ),
    "to_weapon_mastery_skills": frozenset(
        {"to_death_blow", "to_steel_grasp", "to_rupture", "to_mighty_throw"}
    ),
    "to_conjuration_skills": frozenset(
        {"to_hydra", "to_ice_blades", "to_lightning_spear", "to_familiar"}
    ),
    "to_mastery_skills": frozenset(
        {"to_meteor", "to_blizzard", "to_ball_lightning", "to_firewall"}
    ),
    "to_wrath_skills": frozenset(
        {"to_hurricane", "to_boulder", "to_trample", "to_rabies"}
    ),
    "to_companion_skills": frozenset(
        {"to_wolves", "to_poison_creeper", "to_ravens"}
    ),
    "to_macabre_skills": frozenset(
        {"to_blood_mist", "to_bone_prison", "to_corpse_explosion", "to_bone_spirit"}
    ),
    "to_corruption_skills": frozenset({"to_decrepify", "to_iron_maiden"}),
    "to_ultimate_skills": frozenset(
        {
            "to_shadow_clone",
            "to_death_trap",
            "to_rain_of_arrows",
            "to_wrath_of_the_berserker",
            "to_call_of_the_ancients",
            "to_iron_maelstrom",
            "to_cataclysm",
            "to_grizzly_rage",
            "to_lacerate",
            "to_petrify",
            "to_unstable_currents",
            "to_deep_freeze",
            "to_inferno",
            "to_bone_storm",
            "to_army_of_the_dead",
            "to_blood_wave",
            "to_soulrift",
        }
    ),
}

# Close-equivalent canonical stat keys that represent the same stat family across build sites & in-game text.
EQUIVALENT_AFFIX_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"armor", "total_armor"}),
    frozenset({"damage", "all_damage_multiplier"}),
    frozenset(
        {
            "resource_cost_reduction",
            "fury_cost_reduction",
            "mana_cost_reduction",
            "spirit_cost_reduction",
            "energy_cost_reduction",
            "essence_cost_reduction",
        }
    ),
    frozenset(
        {
            "maximum_resource",
            "maximum_fury",
            "maximum_mana",
            "maximum_spirit",
            "maximum_energy",
            "maximum_essence",
        }
    ),
    frozenset({"resource_generation", "energy_regeneration"}),
)

_CLASS_PRIMARY_STAT: dict[str, str] = {
    "barbarian": "strength",
    "rogue": "dexterity",
    "spiritborn": "dexterity",
    "sorcerer": "intelligence",
    "necromancer": "intelligence",
    "warlock": "intelligence",
    "druid": "willpower",
}

# Slot-appropriate generally useful stats (excludes garbage affixes like Life on Hit, Life Regen,
# single resistances, Thorns, Potion Capacity, and excludes implicit Ring/Amulet All Resist).
_SLOT_SYNERGY_STATS: dict[str, frozenset[str]] = {
    "one_handed_weapon": frozenset(
        {
            "weapon_damage",
            "all_damage_multiplier",
            "damage",
            "maximum_life",
            "critical_strike_damage",
            "vulnerable_damage",
            "attack_speed",
            "all_stats",
        }
    ),
    "two_handed_weapon": frozenset(
        {
            "weapon_damage",
            "all_damage_multiplier",
            "damage",
            "maximum_life",
            "critical_strike_damage",
            "vulnerable_damage",
            "attack_speed",
            "all_stats",
        }
    ),
    "offhand": frozenset(
        {
            "cooldown_reduction",
            "critical_strike_chance",
            "maximum_life",
            "resource_cost_reduction",
            "lucky_hit_chance",
            "all_damage_multiplier",
            "all_stats",
        }
    ),
    "gloves": frozenset(
        {
            "attack_speed",
            "critical_strike_chance",
            "critical_strike_damage",
            "vulnerable_damage",
            "maximum_life",
            "lucky_hit_chance",
            "all_stats",
        }
    ),
    "ring": frozenset(
        {
            "critical_strike_chance",
            "critical_strike_damage",
            "attack_speed",
            "vulnerable_damage",
            "maximum_life",
            "cooldown_reduction",
            "lucky_hit_chance",
            "resource_generation",
            "resource_cost_reduction",
            "all_stats",
        }
    ),
    "amulet": frozenset(
        {
            "cooldown_reduction",
            "movement_speed",
            "attack_speed",
            "critical_strike_chance",
            "maximum_life",
            "resource_cost_reduction",
            "armor",
            "total_armor",
            "all_damage_multiplier",
            "damage",
            "all_stats",
        }
    ),
    "helm": frozenset(
        {
            "cooldown_reduction",
            "maximum_life",
            "armor",
            "total_armor",
            "resistance_to_all_elements",
            "maximum_resistance_to_all_elements",
            "damage_reduction",
            "resource_cost_reduction",
            "all_stats",
        }
    ),
    "chest": frozenset(
        {
            "maximum_life",
            "armor",
            "total_armor",
            "resistance_to_all_elements",
            "maximum_resistance_to_all_elements",
            "damage_reduction",
            "damage_reduction_from_close_enemies",
            "damage_reduction_from_distant_enemies",
            "damage_reduction_while_fortified",
            "all_stats",
        }
    ),
    "pants": frozenset(
        {
            "maximum_life",
            "armor",
            "total_armor",
            "resistance_to_all_elements",
            "maximum_resistance_to_all_elements",
            "damage_reduction",
            "damage_reduction_from_close_enemies",
            "damage_reduction_from_distant_enemies",
            "damage_reduction_while_fortified",
            "all_stats",
        }
    ),
    "boots": frozenset(
        {
            "movement_speed",
            "maximum_life",
            "armor",
            "total_armor",
            "resistance_to_all_elements",
            "evade_cooldown_reduction",
            "maximum_evade_charges",
            "all_stats",
        }
    ),
}

_ELEMENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "shadow": ("shadow", "darkness", "blight", "sever", "soulrift"),
    "fire": ("fire", "burn", "incinerate", "meteor", "hydra", "inferno", "incendiary"),
    "cold": ("cold", "frost", "blizzard", "ice", "frozen"),
    "lightning": ("lightning", "storm", "shock", "arc", "ball lightning", "cataclysm"),
    "poison": ("poison", "toxic", "plague", "venom", "rabies", "pestilent"),
    "bleed": ("bleed", "bleeding", "rupture", "rend", "flay"),
    "earth": ("earth", "earthquake", "landslide", "pulverize", "boulder", "stone burst"),
    "berserk": ("berserk", "berserking"),
}

_ELEMENT_SYNERGY_AFFIXES: dict[str, frozenset[str]] = {
    "shadow": frozenset(
        {"shadow_damage_multiplier", "shadow_damage", "damage_over_time", "lucky_hit_deal_shadow_damage"}
    ),
    "fire": frozenset(
        {"fire_damage_multiplier", "fire_damage", "damage_over_time", "lucky_hit_deal_fire_damage"}
    ),
    "cold": frozenset({"cold_damage_multiplier", "cold_damage", "lucky_hit_deal_cold_damage"}),
    "lightning": frozenset(
        {"lightning_damage_multiplier", "lightning_damage", "lucky_hit_deal_lightning_damage"}
    ),
    "poison": frozenset(
        {"poison_damage_multiplier", "poison_damage", "damage_over_time", "lucky_hit_deal_poison_damage"}
    ),
    "bleed": frozenset(
        {"physical_damage_multiplier", "physical_damage", "damage_to_bleeding_enemies", "damage_over_time"}
    ),
    "earth": frozenset({"earth_skill_damage", "critical_strike_damage_with_earth_skills", "physical_damage_multiplier"}),
    "berserk": frozenset({"damage_while_berserking"}),
}


def normalize_skill_key(name: str) -> str:
    """Convert a skill or temper display name into a canonical slug (e.g. 'Shadow Imbuement' -> 'to_shadow_imbuement')."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    # Strip trailing class suffix like "(rogue_only)"
    slug = re.sub(r"_[a-z]+_only$", "", slug)
    if slug.startswith("ranks_to_"):
        slug = "to_" + slug[len("ranks_to_") :]
    elif slug.startswith("rank_to_"):
        slug = "to_" + slug[len("rank_to_") :]
    return slug


def is_mythic_unique(name: str, rarity: str = "") -> bool:
    """Return True if an item is a Diablo IV Mythic Unique (by rarity or canonical name)."""
    if rarity.strip().lower() == "mythic":
        return True
    low = name.strip().lower()
    if not low:
        return False
    if low in MYTHIC_UNIQUE_NAMES:
        return True
    for mythic in MYTHIC_UNIQUE_NAMES:
        if fuzz.WRatio(low, mythic) >= 88.0:
            return True
    return False


def find_semantic_direct_match(
    affix_key: str,
    wanted_by_key: dict[str, AffixPriority],
    rules: SlotRules,
    lang: str = "en",
) -> tuple[AffixPriority | None, str]:
    """Check whether `affix_key` semantically directly matches one of the slot's target affixes or tempers.

    Examples:
    - `to_all_skills` matches any `to_*` skill target (e.g. `to_shadow_imbuement`, `to_skills`).
    - `to_imbuement_skills` matches `to_shadow_imbuement` / `to_poison_imbuement` / `to_cold_imbuement`.
    - `total_armor` matches `armor`; `all_damage_multiplier` matches `damage`.
    - Already-rolled target Temper (e.g. `imbuement_potency` in `recommended_tempers`) matches directly.
    """
    norm_key = normalize_skill_key(affix_key)

    # 1. Normalized exact match (handles "ranks_to_..." or "(rogue_only)" suffix variations)
    if norm_key in wanted_by_key:
        spec = wanted_by_key[norm_key]
        return spec, (
            f"{spec.priority} öncelikli stat ile eşleşti"
            if lang == "tr"
            else f"Matches {spec.priority}-priority build affix"
        )

    # 2. "+to All Skills" / generic "+to Skills" matches any targeted skill rank on this slot
    if norm_key in ("to_all_skills", "to_skills"):
        for wkey, spec in wanted_by_key.items():
            if wkey.startswith("to_"):
                return spec, (
                    f"Tüm yetenek bonusu '{spec.display_name or wkey}' hedefini karşılar"
                    if lang == "tr"
                    else f"All Skills bonus satisfies '{spec.display_name or wkey}'"
                )

    # If the build imported generic "to_skills" (e.g. Maxroll), any specific skill rank satisfies it
    if norm_key.startswith("to_") and "to_skills" in wanted_by_key:
        spec = wanted_by_key["to_skills"]
        return spec, (
            "Yetenek seviyesi build hedefini karşılar"
            if lang == "tr"
            else "Skill rank satisfies build skill target"
        )

    # 3. Skill category family match (e.g. `to_imbuement_skills` <-> `to_shadow_imbuement`)
    if norm_key in SKILL_CATEGORY_MEMBERS:
        members = SKILL_CATEGORY_MEMBERS[norm_key]
        for wkey, spec in wanted_by_key.items():
            if normalize_skill_key(wkey) in members:
                return spec, (
                    f"Yetenek grubu '{spec.display_name or wkey}' hedefini kapsar"
                    if lang == "tr"
                    else f"Skill category covers target '{spec.display_name or wkey}'"
                )

    for cat_key, members in SKILL_CATEGORY_MEMBERS.items():
        if norm_key in members and cat_key in wanted_by_key:
            spec = wanted_by_key[cat_key]
            return spec, (
                f"Hedef yetenek grubu '{spec.display_name or cat_key}' ile uyumlu"
                if lang == "tr"
                else f"Member of target skill family '{spec.display_name or cat_key}'"
            )

    # 4. Close-equivalent canonical stat families
    for group in EQUIVALENT_AFFIX_GROUPS:
        if norm_key in group:
            for wkey, spec in wanted_by_key.items():
                if wkey in group:
                    return spec, (
                        f"'{spec.display_name or wkey}' ile eşdeğer stat"
                        if lang == "tr"
                        else f"Equivalent to target '{spec.display_name or wkey}'"
                    )

    # 5. Already-rolled recommended Temper on this slot (e.g. `imbuement_potency` <-> "Imbuement Potency")
    for temper in rules.recommended_tempers:
        t_slug = re.sub(r"[^a-z0-9]+", "_", temper.strip().lower()).strip("_")
        if t_slug and (norm_key == t_slug or (len(t_slug) >= 6 and t_slug in norm_key)):
            return (
                AffixPriority(key=norm_key, priority="high", display_name=temper),
                (
                    f"Build'in hedef Temper'ı ({temper})"
                    if lang == "tr"
                    else f"Matches target build Temper ({temper})"
                ),
            )

    return None, ""


def _infer_build_elements(build: BuildProfile) -> set[str]:
    """Infer elemental / damage themes used by a build from its name, description, skills, and affixes."""
    parts: list[str] = [build.name, build.description or ""]
    if build.skills is not None:
        parts.extend(build.skills.skill_bar or [])
        parts.extend(a.name for a in (build.skills.allocations or []))
    for slot_rules in build.slots.values():
        parts.extend(ap.key for ap in slot_rules.affixes)
        parts.extend(slot_rules.recommended_tempers)
    blob = " ".join(parts).lower()

    found: set[str] = set()
    for elem, kws in _ELEMENT_KEYWORDS.items():
        if any(kw in blob for kw in kws):
            found.add(elem)
    return found


def _build_active_skill_keys(build: BuildProfile) -> set[str]:
    """Return canonical `to_<skill>` keys for all skills actively used by this build."""
    keys: set[str] = set()
    if build.skills is not None:
        for sk in build.skills.skill_bar or []:
            slug = re.sub(r"[^a-z0-9]+", "_", sk.strip().lower()).strip("_")
            if slug:
                keys.add(f"to_{slug}")
        for alloc in build.skills.allocations or []:
            if getattr(alloc, "kind", "active") == "active" and getattr(alloc, "points", 0) > 0:
                slug = re.sub(r"[^a-z0-9]+", "_", alloc.name.strip().lower()).strip("_")
                if slug:
                    keys.add(f"to_{slug}")
    for slot_rules in build.slots.values():
        for ap in slot_rules.affixes:
            if ap.key.startswith("to_"):
                keys.add(normalize_skill_key(ap.key))
    return keys


def find_synergy_affix(
    affix: Affix,
    build: BuildProfile,
    rules: SlotRules,
    lang: str = "en",
) -> tuple[bool, str]:
    """Determine if a non-target affix is genuinely synergistic/useful for this build & slot.

    Returns `(is_synergy, human_reason)`.
    Never credits dead/junk stats (e.g. Life on Hit, Life Regen, single-element resist, Thorns,
    off-element damage, or implicit Ring/Amulet All Resist).
    """
    key = normalize_skill_key(affix.canonical_name)
    if not key or key == "unknown_affix":
        return False, ""

    # 1. "+to All Skills" is universally strong for every Diablo IV build
    if key == "to_all_skills":
        return True, (
            "Tüm yetenekleri güçlendirir" if lang == "tr" else "Boosts all active skills"
        )

    # 2. Skill rank matching an active skill on this build's Skill Bar (e.g. `+to Rapid Fire` on Shadow Rogue)
    if key.startswith("to_"):
        active_skills = _build_active_skill_keys(build)
        if key in active_skills:
            return True, (
                "Build'in kullandığı aktif yeteneği güçlendirir"
                if lang == "tr"
                else "Boosts an active skill used by this build"
            )
        if key in SKILL_CATEGORY_MEMBERS and (SKILL_CATEGORY_MEMBERS[key] & active_skills):
            return True, (
                "Build'in kullandığı yetenek grubunu güçlendirir"
                if lang == "tr"
                else "Boosts a skill category used by this build"
            )
        return False, ""

    # 3. Class primary attribute (e.g. Dexterity for Rogue, Strength for Barbarian)
    primary_stat = _CLASS_PRIMARY_STAT.get(build.class_name.strip().lower(), "")
    if primary_stat and key == primary_stat:
        return True, (
            f"{build.class_name} ana statı"
            if lang == "tr"
            else f"{build.class_name} primary attribute"
        )

    # 4. Build's own damage element / theme (e.g. Shadow Damage Multiplier on Shadow Rogue)
    # Only on offensive/jewelry slots so Armor pieces don't accidentally credit off-slot damage
    if rules.slot in ("one_handed_weapon", "two_handed_weapon", "offhand", "gloves", "ring", "amulet"):
        elements = _infer_build_elements(build)
        for elem in elements:
            if key in _ELEMENT_SYNERGY_AFFIXES.get(elem, ()):
                return True, (
                    f"Build hasar türü ({elem.title()}) ile uyumlu"
                    if lang == "tr"
                    else f"Synergizes with build damage element ({elem.title()})"
                )

    # 5. Slot-appropriate universally strong stats (e.g. Weapon Damage on weapons, CDR/Move Speed on amulet,
    #    Attack Speed/Crit on gloves/rings, Max Life/DR/Armor/All Res on armor)
    slot_useful = _SLOT_SYNERGY_STATS.get(rules.slot, frozenset())
    if key in slot_useful:
        return True, (
            "Bu slot için yararlı stat" if lang == "tr" else "Useful stat for this slot"
        )

    return False, ""
