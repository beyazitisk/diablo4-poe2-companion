from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process


@dataclass(frozen=True)
class CanonicalAffix:
    key: str
    display: str
    aliases: tuple[str, ...] = ()


# Curated Diablo IV affix catalog (modern + legacy common affixes)
AFFIX_CATALOG: tuple[CanonicalAffix, ...] = (
    # Core attributes
    CanonicalAffix("strength", "Strength"),
    CanonicalAffix("intelligence", "Intelligence"),
    CanonicalAffix("willpower", "Willpower"),
    CanonicalAffix("dexterity", "Dexterity"),
    CanonicalAffix("all_stats", "All Stats", ("Ali Stats",)),
    # Defensive
    CanonicalAffix("maximum_life", "Maximum Life", ("Max Life",)),
    CanonicalAffix("armor", "Armor"),
    CanonicalAffix("total_armor", "Total Armor"),
    CanonicalAffix("life_on_hit", "Life On Hit", ("Life on Hit",)),
    CanonicalAffix("life_regeneration", "Life Regeneration"),
    CanonicalAffix("life_per_second", "Life per Second"),
    CanonicalAffix("life_on_kill", "Life on Kill"),
    CanonicalAffix("barrier_generation", "Barrier Generation"),
    CanonicalAffix("fortify_generation", "Fortify Generation"),
    CanonicalAffix("dodge_chance", "Dodge Chance"),
    CanonicalAffix("healing_received", "Healing Received"),
    CanonicalAffix("potion_capacity", "Potion Capacity"),
    CanonicalAffix("maximum_resistance_to_all_elements", "Maximum Resistance to All Elements"),
    CanonicalAffix("resistance_to_all_elements", "Resistance to All Elements", ("All Resist", "All Resistance")),
    CanonicalAffix("fire_resistance", "Fire Resistance"),
    CanonicalAffix("cold_resistance", "Cold Resistance"),
    CanonicalAffix("lightning_resistance", "Lightning Resistance"),
    CanonicalAffix("poison_resistance", "Poison Resistance"),
    CanonicalAffix("shadow_resistance", "Shadow Resistance"),
    CanonicalAffix("damage_reduction", "Damage Reduction"),
    CanonicalAffix("damage_reduction_from_close_enemies", "Damage Reduction from Close Enemies"),
    CanonicalAffix("damage_reduction_from_distant_enemies", "Damage Reduction from Distant Enemies"),
    CanonicalAffix("damage_reduction_while_fortified", "Damage Reduction while Fortified"),
    CanonicalAffix("damage_reduction_while_injured", "Damage Reduction while Injured"),
    CanonicalAffix("thorns", "Thorns"),
    # Offensive
    CanonicalAffix("weapon_damage", "Weapon Damage"),
    CanonicalAffix("damage", "Damage"),
    CanonicalAffix("all_damage_multiplier", "All Damage Multiplier"),
    CanonicalAffix("physical_damage_multiplier", "Physical Damage Multiplier"),
    CanonicalAffix("fire_damage_multiplier", "Fire Damage Multiplier"),
    CanonicalAffix("cold_damage_multiplier", "Cold Damage Multiplier"),
    CanonicalAffix("lightning_damage_multiplier", "Lightning Damage Multiplier"),
    CanonicalAffix("poison_damage_multiplier", "Poison Damage Multiplier"),
    CanonicalAffix("shadow_damage_multiplier", "Shadow Damage Multiplier"),
    CanonicalAffix("attack_speed", "Attack Speed"),
    CanonicalAffix("critical_strike_chance", "Critical Strike Chance"),
    CanonicalAffix("critical_strike_damage", "Critical Strike Damage", ("Critical Strike Damage Multiplier",)),
    CanonicalAffix("critical_strike_damage_with_earth_skills", "Critical Strike Damage with Earth Skills"),
    CanonicalAffix("vulnerable_damage", "Vulnerable Damage", ("Vulnerable Damage Multiplier",)),
    CanonicalAffix("overpower_damage", "Overpower Damage", ("Overpower Damage Multiplier",)),
    CanonicalAffix("damage_over_time", "Damage Over Time", ("Damage Over Time Multiplier",)),
    CanonicalAffix("lucky_hit_chance", "Lucky Hit Chance"),
    CanonicalAffix("lucky_hit_deal_fire_damage", "Lucky Hit: Chance to Deal Fire Damage", ("Lucky Hit: Up to a % Chance to Deal Fire Damage",)),
    CanonicalAffix("lucky_hit_deal_cold_damage", "Lucky Hit: Chance to Deal Cold Damage", ("Lucky Hit: Up to a % Chance to Deal Cold Damage",)),
    CanonicalAffix("lucky_hit_deal_lightning_damage", "Lucky Hit: Chance to Deal Lightning Damage", ("Lucky Hit: Up to a % Chance to Deal Lightning Damage",)),
    CanonicalAffix("lucky_hit_deal_poison_damage", "Lucky Hit: Chance to Deal Poison Damage", ("Lucky Hit: Up to a % Chance to Deal Poison Damage",)),
    CanonicalAffix("lucky_hit_deal_shadow_damage", "Lucky Hit: Chance to Deal Shadow Damage", ("Lucky Hit: Up to a % Chance to Deal Shadow Damage",)),
    CanonicalAffix("lucky_hit_deal_physical_damage", "Lucky Hit: Chance to Deal Physical Damage", ("Lucky Hit: Up to a % Chance to Deal Physical Damage",)),
    CanonicalAffix("lucky_hit_restore_resource", "Lucky Hit: Chance to Restore Primary Resource"),
    CanonicalAffix("lucky_hit_make_enemies_vulnerable", "Lucky Hit: Chance to Make Enemies Vulnerable"),
    CanonicalAffix("damage_to_close_enemies", "Damage to Close Enemies"),
    CanonicalAffix("damage_to_distant_enemies", "Damage to Distant Enemies"),
    CanonicalAffix("damage_to_healthy_enemies", "Damage to Healthy Enemies"),
    CanonicalAffix("damage_to_injured_enemies", "Damage to Injured Enemies"),
    CanonicalAffix("damage_to_crowd_controlled_enemies", "Damage to Crowd Controlled Enemies"),
    CanonicalAffix("damage_while_berserking", "Damage while Berserking"),
    CanonicalAffix("damage_to_bleeding_enemies", "Damage to Bleeding Enemies"),
    CanonicalAffix("damage_to_elites", "Damage to Elites"),
    CanonicalAffix("core_skill_damage", "Core Skill Damage"),
    CanonicalAffix("basic_skill_damage", "Basic Skill Damage"),
    CanonicalAffix("ultimate_skill_damage", "Ultimate Skill Damage"),
    CanonicalAffix("earth_skill_damage", "Earth Skill Damage"),
    CanonicalAffix("physical_damage", "Physical Damage"),
    CanonicalAffix("fire_damage", "Fire Damage"),
    CanonicalAffix("cold_damage", "Cold Damage"),
    CanonicalAffix("lightning_damage", "Lightning Damage"),
    CanonicalAffix("poison_damage", "Poison Damage"),
    CanonicalAffix("shadow_damage", "Shadow Damage"),
    # Utility & Resource
    CanonicalAffix("cooldown_reduction", "Cooldown Reduction"),
    CanonicalAffix("resource_cost_reduction", "Resource Cost Reduction"),
    CanonicalAffix("fury_cost_reduction", "Fury Cost Reduction"),
    CanonicalAffix("mana_cost_reduction", "Mana Cost Reduction"),
    CanonicalAffix("spirit_cost_reduction", "Spirit Cost Reduction"),
    CanonicalAffix("energy_cost_reduction", "Energy Cost Reduction"),
    CanonicalAffix("essence_cost_reduction", "Essence Cost Reduction"),
    CanonicalAffix("maximum_resource", "Maximum Resource"),
    CanonicalAffix("maximum_fury", "Maximum Fury"),
    CanonicalAffix("maximum_mana", "Maximum Mana"),
    CanonicalAffix("maximum_spirit", "Maximum Spirit"),
    CanonicalAffix("maximum_energy", "Maximum Energy"),
    CanonicalAffix("maximum_essence", "Maximum Essence"),
    CanonicalAffix("fury_per_second", "Fury per Second"),
    CanonicalAffix("fury_on_kill", "Fury on Kill"),
    CanonicalAffix("mana_per_second", "Mana per Second"),
    CanonicalAffix("resource_generation", "Resource Generation"),
    CanonicalAffix("energy_regeneration", "Energy Regeneration"),
    CanonicalAffix("impairment_reduction", "Impairment Reduction"),
    CanonicalAffix("to_all_skills", "to All Skills", ("All Skills",)),
    CanonicalAffix("movement_speed", "Movement Speed"),
    CanonicalAffix("evade_cooldown_reduction", "Evade Cooldown Reduction"),
    CanonicalAffix("maximum_evade_charges", "Maximum Evade Charges"),
)

# Build lookup tables for fast fuzzy matching
_CHOICE_TO_CANONICAL: dict[str, CanonicalAffix] = {}
for _aff in AFFIX_CATALOG:
    _CHOICE_TO_CANONICAL[_aff.display.lower()] = _aff
    for _alias in _aff.aliases:
        _CHOICE_TO_CANONICAL[_alias.lower()] = _aff
_CHOICES = list(_CHOICE_TO_CANONICAL.keys())


GEM_NAMES: tuple[str, ...] = (
    "Crude Ruby", "Chipped Ruby", "Ruby", "Flawless Ruby", "Royal Ruby", "Grand Ruby",
    "Crude Diamond", "Chipped Diamond", "Diamond", "Flawless Diamond", "Royal Diamond", "Grand Diamond",
    "Crude Emerald", "Chipped Emerald", "Emerald", "Flawless Emerald", "Royal Emerald", "Grand Emerald",
    "Crude Topaz", "Chipped Topaz", "Topaz", "Flawless Topaz", "Royal Topaz", "Grand Topaz",
    "Crude Amethyst", "Chipped Amethyst", "Amethyst", "Flawless Amethyst", "Royal Amethyst", "Grand Amethyst",
    "Crude Sapphire", "Chipped Sapphire", "Sapphire", "Flawless Sapphire", "Royal Sapphire", "Grand Sapphire",
    "Crude Skull", "Chipped Skull", "Skull", "Flawless Skull", "Royal Skull", "Grand Skull",
)


SLOT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("two-handed", "two_handed_weapon"),
    ("two handed", "two_handed_weapon"),
    ("polearm", "two_handed_weapon"),
    ("staff", "two_handed_weapon"),
    ("bow", "two_handed_weapon"),
    ("crossbow", "two_handed_weapon"),
    ("glaive", "two_handed_weapon"),
    ("quarterstaff", "two_handed_weapon"),
    ("helm", "helm"),
    ("chest armor", "chest"),
    ("chest", "chest"),
    ("gloves", "gloves"),
    ("pants", "pants"),
    ("boots", "boots"),
    ("amulet", "amulet"),
    ("ring", "ring"),
    ("shield", "offhand"),
    ("focus", "offhand"),
    ("totem", "offhand"),
    ("sword", "one_handed_weapon"),
    ("axe", "one_handed_weapon"),
    ("mace", "one_handed_weapon"),
    ("dagger", "one_handed_weapon"),
    ("wand", "one_handed_weapon"),
    ("scythe", "one_handed_weapon"),
    ("nightmare sigil", "nightmare_sigil"),
    ("sigil", "nightmare_sigil"),
    ("gem", "gem"),
    ("talisman", "talisman"),
    ("seal", "seal"),
    ("charm", "charm"),
)


RARITY_KEYWORDS: tuple[str, ...] = (
    "mythic",
    "unique",
    "legendary",
    "rare",
    "magic",
    "common",
    "gem",
)


def fix_common_ocr_typos(text: str) -> str:
    """Clean common OCR spacing & letter confusions without altering numeric values."""
    s = text.strip()
    # Strip leading bullet / icon OCR glyphs before +, x, or word
    s = re.sub(r"^[\u2022\u25c6\u25c7\u25ca\u2295\ufffd*@©®•·▪▫◦\-–—'\"`]+\s*", "", s)
    # Strip garbled 1-2 char bullet/diamond/gem icon OCR artifacts like "'Q +92", "Q x8%", "3 x20%", "i +174"
    s = re.sub(r"^(?:[oO0@qQiIlL•]|I-•|['\"`][A-Za-z])\s*(?=[+xX]?\d[\d,\.]*%?\s|[+xX]\d|\[)", "", s)
    s = re.sub(r"^[^\s+xX\(\[]\s+(?=[+xX]\d[\d,\.]*%?\s+[A-Za-z])", "", s)
    # Fix space after leading '+' or '-' before digit: '+ 125' -> '+125'
    s = re.sub(r"^([+-])\s+(?=\d)", r"\1", s)
    # Fix OCR reading '%' as '96' or '0/0' after percentages (e.g. '+2.096', '(+2196)', '(+5.096)', '139968]')
    s = re.sub(r"(?<=\d\.\d)96(?=\s*[A-Za-z\)\]])", "%", s)
    s = re.sub(r"(\([+-]?\d+(?:\.\d+)?)96\)", r"\1%)", s)
    s = re.sub(r"(?<=\d)0/0", "%", s)
    s = re.sub(r"(?<=\d)968\]", "%[x]", s)
    # Insert space in concatenated camelCase tokens: '+245LifeOnHit' -> '+245 Life On Hit'
    s = re.sub(r"(?<=[0-9%])(?=[A-Za-z])", " ", s)
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    # Fix missing space after 'with' / 'to' / 'per' when glued
    s = re.sub(r"\bDamagewith\b", "Damage with", s, flags=re.I)
    s = re.sub(r"\bDamageper\b", "Damage per", s, flags=re.I)
    s = re.sub(r"\bperHit\b", "per Hit", s, flags=re.I)
    s = re.sub(r"\btoHealthy\b", "to Healthy", s, flags=re.I)
    s = re.sub(r"\bover\s*you\b", "over you", s, flags=re.I)
    s = re.sub(r"\bMarkas\b", "Mark as", s, flags=re.I)
    # Fix common Turkish-WinRT i/l/1 OCR swaps in English words
    s = re.sub(r"\bAli\s+(Stats|Skills|Resist|Damage)\b", r"All \1", s, flags=re.I)
    s = re.sub(r"\bto\s*A11\b", "to All", s, flags=re.I)
    s = re.sub(r"\bA11\s+(Skills|Stats|Resist|Damage)\b", r"All \1", s, flags=re.I)
    s = re.sub(r"\bSkilis\b", "Skills", s)
    s = re.sub(r"\bskilis\b", "skills", s)
    s = re.sub(r"\bSkili\b", "Skill", s)
    s = re.sub(r"\bskili\b", "skill", s)
    s = re.sub(r"\bLife\s*on\s*Ki[l1i]{2}\b", "Life on Kill", s, flags=re.I)
    s = re.sub(r"\bDexterit\s*Y\b", "Dexterity", s, flags=re.I)
    s = re.sub(r"\bSeli\s+Value\b", "Sell Value", s)
    s = re.sub(r"\bitem\s+Power\b", "Item Power", s)
    s = re.sub(r"\biron\s+Shrapnel\b", "Iron Shrapnel", s)
    s = re.sub(r"\b0verpower\b", "Overpower", s)
    # Fix O.90 / I.10 leading decimals
    s = re.sub(r"\b[Oo]\.(\d)", r"0.\1", s)
    s = re.sub(r"\b[Il]\.(\d)", r"1.\1", s)
    # Normalize spaces around hyphens in words ('Two- Handed' -> 'Two-Handed')
    s = re.sub(r"(?<=[A-Za-z])-\s+(?=[A-Za-z])", "-", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def slugify_affix(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return slug or "unknown_affix"


def match_affix_label(label: str, score_cutoff: float = 82.0) -> tuple[str, str, float]:
    """Match an extracted affix label against the D4 catalog using rapidfuzz.

    Returns (canonical_key, display_name, match_score).
    """
    cleaned = re.sub(r"\s+", " ", label).strip()
    if not cleaned:
        return "unknown_affix", "", 0.0

    # Handle "+N to <Skill> (Class Only)" or "Ranks to <Skill>" directly so we don't mis-map skill ranks
    if re.match(r"^(?:to|ranks?\s+to)\s+", cleaned, flags=re.I):
        return slugify_affix(cleaned), cleaned, 95.0

    # Strip numbers inside Lucky Hit procs for matching (e.g. "Lucky Hit: Up to a 40% Chance to Deal +3,000 Fire Damage")
    probe = cleaned.lower()
    if probe.startswith("lucky hit:"):
        probe = re.sub(r"\+?\d[\d,\.]*%?", "", probe)
        probe = re.sub(r"\s+", " ", probe).strip()

    if probe in _CHOICE_TO_CANONICAL:
        hit = _CHOICE_TO_CANONICAL[probe]
        return hit.key, hit.display, 100.0

    res = process.extractOne(probe, _CHOICES, scorer=fuzz.WRatio)
    if res is not None:
        matched_str, score, _ = res
        if score >= score_cutoff:
            hit = _CHOICE_TO_CANONICAL[matched_str]
            return hit.key, hit.display, round(float(score), 1)

    return slugify_affix(cleaned), cleaned, 0.0


def infer_slot(item_type: str) -> str:
    low = item_type.lower()
    for kw, slot in SLOT_KEYWORDS:
        if kw in low:
            return slot
    return "unknown"


def infer_rarity(item_type: str, rarity_hint: str | None = None) -> str:
    low = item_type.lower()
    for kw in RARITY_KEYWORDS:
        if re.search(rf"\b{kw}\b", low):
            return kw
    if rarity_hint and rarity_hint != "common_or_gem":
        return rarity_hint
    return "unknown"


_KNOWN_UNIQUE_NAMES_CACHE: list[str] | None = None


def _get_known_unique_names() -> list[str]:
    global _KNOWN_UNIQUE_NAMES_CACHE
    if _KNOWN_UNIQUE_NAMES_CACHE is not None:
        return _KNOWN_UNIQUE_NAMES_CACHE
    names: set[str] = set()
    try:
        from d4companion.data.drop_sources import _load_catalog

        cat = _load_catalog()
        for u in (cat.get("uniques") or {}).keys():
            if u:
                names.add(str(u).strip().upper())
    except Exception:
        pass
    try:
        import json
        from d4companion.paths import _default_persistent_user_dir, get_runtime_root

        for cp in (
            get_runtime_root() / ".cache" / "maxroll_d4_lookup.json",
            _default_persistent_user_dir() / ".cache" / "maxroll_d4_lookup.json",
        ):
            if cp.is_file():
                raw = json.loads(cp.read_text(encoding="utf-8"))
                for it in (raw.get("items") or {}).values():
                    if isinstance(it, dict) and it.get("is_unique") and it.get("name"):
                        names.add(str(it["name"]).strip().upper())
                break
    except Exception:
        pass
    _KNOWN_UNIQUE_NAMES_CACHE = sorted(names)
    return _KNOWN_UNIQUE_NAMES_CACHE


def normalize_item_name(raw_name: str, is_gem: bool = False, rarity: str = "") -> str:
    """Clean OCR artifacts in uppercase Diablo Exocet item titles (including stylized crossed-O glyphs)."""
    name = raw_name.strip()
    # Remove leading stray quotes/punctuation from decorative tooltip corners
    name = re.sub(r"^['\"`.,:;|\-•·\u25c6\u25c7]+", "", name).strip()
    name = re.sub(r"\s+", " ", name).upper()
    # Fix stylized crossed-O read as Q / 0 in Exocet font ('QF' -> 'OF', 'WARLQRD' -> 'WARLORD')
    name = re.sub(r"\bQF\b", "OF", name)
    name = re.sub(r"\b0F\b", "OF", name)
    name = re.sub(r"(?<=[A-Z])Q(?=[A-Z])", "O", name)
    name = re.sub(r"\bB\s+LADES\b", "BLADES", name)

    if is_gem:
        # Preserve optional stack count like '(2)'
        m_stack = re.search(r"(\(\d+\))$", name)
        stack_suffix = f" {m_stack.group(1)}" if m_stack else ""
        base = name[: m_stack.start()].strip() if m_stack else name
        res = process.extractOne(base, [g.upper() for g in GEM_NAMES], scorer=fuzz.WRatio)
        if res is not None and res[1] >= 72.0:
            return f"{res[0]}{stack_suffix}"

    # Snap known Unique / Mythic titles against the D4 catalog (fixes stylized crossed-O like IN-GEEM -> IN-GEOM)
    if rarity in ("unique", "mythic") and len(name) >= 4:
        uniques = _get_known_unique_names()
        if uniques and name not in uniques:
            res = process.extractOne(name, uniques, scorer=fuzz.ratio)
            if res is not None and res[1] >= 83.0 and abs(len(res[0]) - len(name)) <= 2:
                return res[0]
    return name
