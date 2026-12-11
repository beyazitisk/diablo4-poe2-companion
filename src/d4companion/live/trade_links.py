from __future__ import annotations

import json
import urllib.parse
from typing import Any

from d4companion.models import Item
from d4companion.poe2.models import Poe2Item

_D4_TRADE_SLOT_MAP: dict[str, str] = {
    "helm": "Helm",
    "chest": "Chest Armor",
    "gloves": "Gloves",
    "pants": "Pants",
    "boots": "Boots",
    "amulet": "Amulet",
    "ring": "Ring",
    "one_handed_weapon": "Weapon",
    "two_handed_weapon": "Weapon",
    "offhand": "Offhand",
}

_POE2_ITEM_CLASS_TO_CATEGORY: dict[str, str] = {
    "helmets": "armour.helmet",
    "body armours": "armour.chest",
    "gloves": "armour.gloves",
    "boots": "armour.boots",
    "shields": "armour.shield",
    "bucklers": "armour.buckler",
    "foci": "armour.focus",
    "quivers": "armour.quiver",
    "amulets": "accessory.amulet",
    "rings": "accessory.ring",
    "belts": "accessory.belt",
    "bows": "weapon.bow",
    "crossbows": "weapon.crossbow",
    "staves": "weapon.staff",
    "quarterstaves": "weapon.warstaff",
    "wands": "weapon.wand",
    "sceptres": "weapon.sceptre",
    "one hand maces": "weapon.onemace",
    "two hand maces": "weapon.twomace",
    "one hand swords": "weapon.onesword",
    "two hand swords": "weapon.twosword",
    "one hand axes": "weapon.oneaxe",
    "two hand axes": "weapon.twoaxe",
    "daggers": "weapon.dagger",
    "claws": "weapon.claw",
    "spears": "weapon.spear",
    "flails": "weapon.flail",
    "talismans": "weapon.talisman",
    "talisman": "weapon.talisman",
    "jewels": "jewel",
    "waystones": "map.waystone",
    "tablet": "map.tablet",
    "tablets": "map.tablet",
}

_POE2_TRADE_CATEGORY_MAP: dict[str, str] = {
    "helmet": "armour.helmet",
    "body_armour": "armour.chest",
    "gloves": "armour.gloves",
    "boots": "armour.boots",
    "shield": "armour.shield",
    "focus": "armour.focus",
    "quiver": "armour.quiver",
    "amulet": "accessory.amulet",
    "ring": "accessory.ring",
    "belt": "accessory.belt",
    "bow": "weapon.bow",
    "crossbow": "weapon.crossbow",
    "staff": "weapon.staff",
    "quarterstaff": "weapon.warstaff",
    "wand": "weapon.wand",
    "sceptre": "weapon.sceptre",
    "talisman": "weapon.talisman",
    "one_handed_weapon": "weapon.one",
    "two_handed_weapon": "weapon.two",
    "weapon": "weapon",
    "jewel": "jewel",
    "waystone": "map.waystone",
    "tablet": "map.tablet",
}

# Offline GGG pathofexile.com/trade2 stat IDs for high-value canonical PoE 2 mods
_POE2_MOD_TO_TRADE_STAT: dict[str, str] = {
    "level_all_spell_skills": "explicit.stat_124131830",
    "level_all_minion_skills": "explicit.stat_2162097452",
    "level_all_projectile_skills": "explicit.stat_9187492",
    "level_all_melee_skills": "explicit.stat_1545858329",
    "level_all_skills": "explicit.stat_2321178454",
    "movement_speed": "explicit.stat_2250533757",
    "spirit": "explicit.stat_3981240776",
    "maximum_life": "explicit.stat_3299347043",
    "maximum_mana": "explicit.stat_1050105434",
    "maximum_energy_shield": "explicit.stat_3489782002",
    "all_elemental_resistances": "explicit.stat_2901986750",
    "fire_resistance": "explicit.stat_3372524247",
    "cold_resistance": "explicit.stat_4220027924",
    "lightning_resistance": "explicit.stat_1671376347",
    "chaos_resistance": "explicit.stat_2923486259",
    "all_attributes": "explicit.stat_1379411836",
    "strength": "explicit.stat_4080418644",
    "dexterity": "explicit.stat_3261801346",
    "intelligence": "explicit.stat_328541901",
    "attack_speed": "explicit.stat_210067635",
    "cast_speed": "explicit.stat_2891184298",
    "critical_hit_chance": "explicit.stat_587431675",
    "critical_damage_bonus": "explicit.stat_3556824919",
    "spell_damage": "explicit.stat_2974417149",
    "rarity_of_items": "explicit.stat_3917489142",
    "mana_regeneration": "explicit.stat_789117908",
}

# Filler / low-value PoE 2 mod keys that should be auto-stripped during Smart Trade queries
_POE2_DEAD_MOD_TOKENS: tuple[str, ...] = (
    "light_radius",
    "stun_threshold",
    "thorns",
    "life_on_kill",
    "mana_on_kill",
    "reduced_attribute",
    "life_regeneration",
)


def build_d4_trade_url(item: Item) -> str:
    """Build a pre-filled diablo.trade search URL from a scanned Diablo IV item."""
    params: dict[str, str] = {"mode": "season softcore"}
    if item.rarity in ("unique", "mythic") and item.name:
        params["itemType"] = "unique"
        params["search"] = item.name.title()
    else:
        slot_lbl = _D4_TRADE_SLOT_MAP.get(item.slot)
        if slot_lbl:
            params["equipment"] = slot_lbl
        if item.rarity in ("legendary", "rare"):
            params["rarity"] = item.rarity
        ga_count = sum(1 for a in item.affixes if a.is_greater_affix)
        if ga_count > 0:
            params["minGreaterAffixes"] = str(ga_count)
        if item.item_power and item.item_power >= 750:
            params["minPower"] = str(min(800, item.item_power))
        # Prioritize Greater Affixes first, then top 3 recognized non-unknown affixes
        ranked = sorted(
            [a for a in item.affixes if a.canonical_name != "unknown_affix" and a.display_name],
            key=lambda a: (0 if a.is_greater_affix else 1, -(a.match_score or 0.0)),
        )
        if ranked:
            params["search"] = " ".join(a.display_name for a in ranked[:3])
    return "https://diablo.trade/listings/items?" + urllib.parse.urlencode(params)


def format_d4_trade_summary(item: Item) -> str:
    """Format a clean 1-line Diablo IV trade listing summary for copy/paste."""
    ga_count = sum(1 for a in item.affixes if a.is_greater_affix)
    ga_tag = f"[{ga_count}GA] " if ga_count else ""
    ip_tag = f"IP {item.item_power} " if item.item_power else ""
    affs = ", ".join(
        f"{'★' if a.is_greater_affix else ''}{a.display_name}" for a in item.affixes[:4] if a.display_name
    )
    return f"{ga_tag}{item.name} ({ip_tag}{item.item_type or item.slot}) — {affs}".strip(" —")


def build_poe2_trade_url(item: Poe2Item, league: str = "Standard") -> tuple[str, list[str]]:
    """Build a pre-filtered pathofexile.com/trade2 query URL, auto-stripping dead filler mods.

    Returns (url, kept_mod_descriptions).
    """
    league_slug = urllib.parse.quote((league or "Standard").strip() or "Standard", safe="")

    # Unique items search directly by exact unique name
    if item.rarity == "unique" and item.name:
        query_obj: dict[str, Any] = {
            "query": {
                "name": item.name,
                "status": {"option": "online"},
            },
            "sort": {"price": "asc"},
        }
        q_str = urllib.parse.quote(json.dumps(query_obj, separators=(",", ":")), safe="")
        return f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}?q={q_str}", [item.name]

    # Waystones: filter by Waystone category + minimum tier
    if item.is_waystone:
        ws_filters: dict[str, Any] = {
            "type_filters": {"filters": {"category": {"option": "map.waystone"}}},
        }
        if item.waystone_tier:
            ws_filters["map_filters"] = {"filters": {"map_tier": {"min": int(item.waystone_tier)}}}
        if item.is_corrupted:
            ws_filters["misc_filters"] = {"filters": {"corrupted": {"option": "true"}}}
        ws_payload: dict[str, Any] = {
            "query": {
                "status": {"option": "online"},
                "filters": ws_filters,
            },
            "sort": {"price": "asc"},
        }
        q_str = urllib.parse.quote(json.dumps(ws_payload, separators=(",", ":")), safe="")
        tier_desc = f"Waystone Tier {item.waystone_tier}+" if item.waystone_tier else "Waystone"
        return f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}?q={q_str}", [tier_desc]

    # For Rares / Magic / Bases: auto-strip dead filler mods and keep high-tier valuable mods (T1..T5 or core stats)
    kept_mods: list[str] = []
    kept_mod_objs = []
    for m in item.explicits:
        key_low = (m.canonical_key or m.raw_text).lower()
        if any(dead in key_low for dead in _POE2_DEAD_MOD_TOKENS):
            continue
        # If exact tier was parsed via Ctrl+Alt+C, prefer strong tiers (T1..T5)
        if m.tier is not None and m.tier > 5:
            continue
        kept_mods.append(m.raw_text)
        kept_mod_objs.append(m)

    if not kept_mods and item.explicits:
        kept_mods = [m.raw_text for m in item.explicits[:3]]
        kept_mod_objs = list(item.explicits[:3])

    # Build official trade2 stat filters for mapped kept mods (up to 4 so searches stay practical)
    stat_filters: list[dict[str, Any]] = []
    seen_stat_ids: set[str] = set()
    for m in kept_mod_objs:
        stat_id = _POE2_MOD_TO_TRADE_STAT.get(m.canonical_key or "")
        if not stat_id or stat_id in seen_stat_ids:
            continue
        seen_stat_ids.add(stat_id)
        entry: dict[str, Any] = {"id": stat_id}
        if m.values:
            raw_v = float(m.values[0])
            if raw_v > 0:
                if (m.canonical_key or "").startswith("level_"):
                    min_v = int(raw_v)
                else:
                    min_v = max(1, int(raw_v * 0.85))
                entry["value"] = {"min": min_v}
        stat_filters.append(entry)
        if len(stat_filters) >= 4:
            break

    filters: dict[str, Any] = {}
    cat = _POE2_ITEM_CLASS_TO_CATEGORY.get((item.item_class or "").strip().lower()) or _POE2_TRADE_CATEGORY_MAP.get(item.slot)
    if cat:
        filters["type_filters"] = {"filters": {"category": {"option": cat}}}
    es_val = item.energy_shield or 0
    ev_val = item.evasion or 0
    ar_val = item.armour or 0
    if item.total_dps and item.total_dps >= 150:
        filters["equipment_filters"] = {
            "filters": {"dps": {"min": int(item.total_dps * 0.9)}}
        }
    elif es_val >= 120 or ev_val >= 250 or ar_val >= 250:
        eq_f: dict[str, Any] = {}
        if es_val >= 120:
            eq_f["es"] = {"min": int(es_val * 0.9)}
        if ev_val >= 250:
            eq_f["ev"] = {"min": int(ev_val * 0.9)}
        if ar_val >= 250:
            eq_f["ar"] = {"min": int(ar_val * 0.9)}
        filters["equipment_filters"] = {"filters": eq_f}

    if item.item_level and item.item_level >= 75:
        filters.setdefault("misc_filters", {"filters": {}})["filters"]["ilvl"] = {"min": item.item_level}
    if item.is_corrupted:
        filters.setdefault("misc_filters", {"filters": {}})["filters"]["corrupted"] = {"option": "true"}

    query_body: dict[str, Any] = {
        "status": {"option": "online"},
        "filters": filters,
    }
    if stat_filters:
        query_body["stats"] = [{"type": "and", "filters": stat_filters}]
    if item.base_type and not cat:
        query_body["type"] = item.base_type

    query_payload: dict[str, Any] = {
        "query": query_body,
        "sort": {"price": "asc"},
    }

    q_str = urllib.parse.quote(json.dumps(query_payload, separators=(",", ":")), safe="")
    url = f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}?q={q_str}"
    return url, kept_mods[:5]
