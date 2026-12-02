from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz, process

_DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "drop_sources.yaml"

# Vessel of Hatred Ritual & Invocation Runes (DLC-only socketables)
_KNOWN_DLC_RUNES: frozenset[str] = frozenset(
    {
        # Ritual Runes (Triggers)
        "ahu",
        "bac",
        "cem",
        "cir",
        "feo",
        "igni",
        "kaa",
        "lith",
        "moni",
        "neo",
        "noc",
        "poc",
        "tam",
        "xol",
        "yax",
        "yul",
        "zan",
        # Invocation Runes (Effects)
        "ceh",
        "chak",
        "eom",
        "gar",
        "jah",
        "kry",
        "lac",
        "lum",
        "met",
        "mot",
        "ner",
        "ohm",
        "ona",
        "qax",
        "qua",
        "que",
        "tal",
        "teb",
        "tec",
        "thul",
        "ton",
        "tun",
        "tzic",
        "vex",
        "wat",
        "xal",
        "xan",
        "yom",
        "zec",
    }
)

_RUNE_SPLIT_RE = re.compile(r"[\s+/&,-]+")

_ARMOR_SLOTS = frozenset({"helm", "chest", "pants"})
_WEAPON_SLOTS = frozenset({"one_handed_weapon", "two_handed_weapon", "offhand"})
_JEWELRY_SLOTS = frozenset({"amulet", "ring"})

_CLASS_ARMOR_GEM: dict[str, str] = {
    "barbarian": "Ruby (+Strength)",
    "sorcerer": "Topaz (+Intelligence)",
    "necromancer": "Topaz (+Intelligence)",
    "warlock": "Topaz (+Intelligence)",
    "rogue": "Emerald (+Dexterity)",
    "spiritborn": "Emerald (+Dexterity)",
    "druid": "Sapphire (+Willpower)",
}


def is_dlc_rune(name: str) -> bool:
    """Return True if a socketable string refers to a Vessel of Hatred Rune/Runeword."""
    cleaned = name.strip().lower()
    if not cleaned:
        return False
    if "rune" in cleaned:
        return True
    tokens = [t for t in _RUNE_SPLIT_RE.split(cleaned) if t]
    if not tokens:
        return False
    return all(t in _KNOWN_DLC_RUNES for t in tokens) or (tokens[0] in _KNOWN_DLC_RUNES and len(tokens) <= 2)


def base_game_gem_fallback(slot: str, class_name: str = "") -> str:
    """Return a sensible Base-Game (no-DLC) Gem recommendation for a given slot and class."""
    slot_low = slot.strip().lower()
    if slot_low in _ARMOR_SLOTS:
        return _CLASS_ARMOR_GEM.get(class_name.strip().lower(), "Ruby (+Main Stat / Max Life)")
    if slot_low in _WEAPON_SLOTS:
        return "Emerald (+Crit Damage) or Skull (+Life on Kill)"
    if slot_low in _JEWELRY_SLOTS:
        return "Diamond (+All Resistance) or Skull (+Armor)"
    return "Diamond (+All Resistance) or Main-Stat Gem"


def resolve_socket_recommendations(
    gems: list[str],
    slot: str,
    class_name: str = "",
    owns_dlc: bool = False,
) -> tuple[list[str], str | None]:
    """Resolve socket recommendations for Base-Game vs DLC players.

    When `owns_dlc` is False and the build specifies Vessel of Hatred Runes (e.g. Igni/Gar,
    Cir/Mot, Bac/Tec), replaces them with an appropriate Base-Game Gem and returns a short note.
    """
    if not gems or owns_dlc:
        return list(gems), None

    dlc_runes: list[str] = []
    base_gems: list[str] = []
    for entry in gems:
        if is_dlc_rune(entry):
            dlc_runes.append(entry)
        else:
            base_gems.append(entry)

    if not dlc_runes:
        return list(gems), None

    fallback = base_game_gem_fallback(slot, class_name)
    resolved = list(base_gems)
    if fallback not in resolved:
        resolved.append(fallback)
    note = (
        f"Base-Game mode (No DLC): replaced Vessel of Hatred Runes "
        f"({', '.join(dlc_runes)}) with {fallback}."
    )
    return resolved, note


@lru_cache(maxsize=1)
def _load_catalog() -> dict[str, Any]:
    if not _DEFAULT_DATA_PATH.exists():
        return {"uniques": {}, "aspects": {}, "slot_obol_tips": {}}
    data = yaml.safe_load(_DEFAULT_DATA_PATH.read_text(encoding="utf-8")) or {}
    return {
        "uniques": data.get("uniques", {}) or {},
        "aspects": data.get("aspects", {}) or {},
        "slot_obol_tips": data.get("slot_obol_tips", {}) or {},
    }


def lookup_unique_source(name: str, explicit_source: str | None = None) -> str:
    """Return where to farm a Unique/Mythic item (uses build override first, then catalog)."""
    if explicit_source:
        return explicit_source
    uniques: dict[str, dict[str, str]] = _load_catalog()["uniques"]
    if not name or not uniques:
        return "Lair Bosses / World Drops / Purveyor of Curiosities (Obols)"

    # Exact case-insensitive match first
    low_map = {k.lower(): k for k in uniques}
    if name.lower().strip() in low_map:
        return uniques[low_map[name.lower().strip()]]["source"]

    hit = process.extractOne(name.lower().strip(), list(low_map.keys()), scorer=fuzz.WRatio)
    if hit is not None and hit[1] >= 84.0:
        return uniques[low_map[hit[0]]]["source"]

    return "Lair Bosses / World Drops / Purveyor of Curiosities (Obols)"


def lookup_aspect_source(name: str, explicit_source: str | None = None) -> str:
    """Return Dungeon / Obols / World Drop source for a Legendary Aspect."""
    if explicit_source:
        return explicit_source
    aspects: dict[str, dict[str, str]] = _load_catalog()["aspects"]
    if not name or not aspects:
        return "World Drops / Purveyor of Curiosities (Obols)"

    low_map = {k.lower(): k for k in aspects}
    if name.lower().strip() in low_map:
        return aspects[low_map[name.lower().strip()]]["source"]

    hit = process.extractOne(name.lower().strip(), list(low_map.keys()), scorer=fuzz.WRatio)
    if hit is not None and hit[1] >= 82.0:
        return aspects[low_map[hit[0]]]["source"]

    return "World Drops / Purveyor of Curiosities (Obols)"


def localize_source_text(text: str, lang: str = "en") -> str:
    """Translate common drop-source phrasing into clean natural Turkish while keeping proper nouns intact."""
    if lang != "tr" or not text:
        return text
    s = text
    replacements = (
        ("Lair Bosses / World Drops / Purveyor of Curiosities (Obols)", "Lair Boss'ları / Dünya Düşüşü / Purveyor of Curiosities (Obols)"),
        ("World Drops / Purveyor of Curiosities (Obols)", "Dünya Düşüşü / Purveyor of Curiosities (Obols)"),
        ("Helltide Chests / Purveyor of Curiosities (Obols)", "Helltide Sandıkları / Purveyor of Curiosities (Obols)"),
        ("Purveyor of Curiosities (Obols:", "Purveyor of Curiosities (Obols Çek:"),
        ("or Helltide Tortured Gift of Protection", "veya Helltide Koruma Sandığı"),
        ("or Helltide Tortured Gift of Heavy Weaponry", "veya Helltide Silah Sandığı"),
        ("or Helltide Tortured Gift of Light Weaponry", "veya Helltide Hafif Silah Sandığı"),
        ("or Helltide Tortured Gift of Jewelry", "veya Helltide Takı Sandığı"),
        ("World Drop / Obols (Gamble ", "Dünya Düşüşü / Obols (Çek: "),
        ("Offensive pool)", "Ofansif havuz)"),
        ("Defensive pool)", "Defansif havuz)"),
        ("Resource pool)", "Kaynak havuzu)"),
        ("Utility pool)", "Yardımcı havuz)"),
        ("Mobility pool)", "Hareketlilik havuzu)"),
        ("— unlocks in Codex", "— Codex of Power'da açılır"),
        ("Dungeon:", "Zindan:"),
        ("(Lair Boss)", "(Lair Boss)"),
        ("1H Weapons or Gloves", "Tek El Silah veya Eldiven"),
        ("Boots or Pants", "Bot veya Pantolon"),
        ("Rings", "Yüzük"),
        ("Pants", "Pantolon"),
        ("Gloves", "Eldiven"),
        ("Helm", "Miğfer"),
        ("Chest", "Göğüslük"),
        ("Boots", "Bot"),
        ("Amulet", "Kolye"),
        ("Ring", "Yüzük"),
    )
    for src, dst in replacements:
        s = s.replace(src, dst)
    return s


def lookup_slot_farm_tip(slot: str, lang: str = "en") -> str:
    tips: dict[str, str] = _load_catalog()["slot_obol_tips"]
    raw = tips.get(slot.lower(), "Helltide Chests / Purveyor of Curiosities (Obols)")
    return localize_source_text(raw, lang=lang)
