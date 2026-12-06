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
    "one_handed_weapon": "weapon.one",
    "two_handed_weapon": "weapon.two",
    "jewel": "jewel",
    "waystone": "map.waystone",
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

    # For Rares / Magic / Bases: auto-strip dead filler mods and keep high-tier valuable mods (T1..T5 or core stats)
    kept_mods: list[str] = []
    for m in item.explicits:
        key_low = (m.canonical_key or m.raw_text).lower()
        if any(dead in key_low for dead in _POE2_DEAD_MOD_TOKENS):
            continue
        # If exact tier was parsed via Ctrl+Alt+C, prefer strong tiers (T1..T5)
        if m.tier is not None and m.tier > 5:
            continue
        kept_mods.append(m.raw_text)

    if not kept_mods and item.explicits:
        kept_mods = [m.raw_text for m in item.explicits[:3]]

    filters: dict[str, Any] = {}
    cat = _POE2_TRADE_CATEGORY_MAP.get(item.slot)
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

    query_payload: dict[str, Any] = {
        "query": {
            "status": {"option": "online"},
            "filters": filters,
        },
        "sort": {"price": "asc"},
    }
    if item.base_type and not cat:
        query_payload["query"]["type"] = item.base_type

    q_str = urllib.parse.quote(json.dumps(query_payload, separators=(",", ":")), safe="")
    url = f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}?q={q_str}"
    return url, kept_mods[:5]
