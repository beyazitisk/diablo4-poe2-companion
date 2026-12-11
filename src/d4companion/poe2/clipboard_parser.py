from __future__ import annotations

import re

from d4companion.poe2.models import Poe2Item, Poe2Mod

_SEPARATOR = "--------"

_ITEM_CLASS_TO_SLOT: dict[str, str] = {
    "helmets": "helmet",
    "body armours": "body_armour",
    "gloves": "gloves",
    "boots": "boots",
    "belts": "belt",
    "amulets": "amulet",
    "rings": "ring",
    "quivers": "quiver",
    "shields": "shield",
    "bucklers": "shield",
    "foci": "focus",
    "sceptres": "sceptre",
    "bows": "weapon",
    "crossbows": "weapon",
    "wands": "weapon",
    "staves": "weapon",
    "quarterstaves": "weapon",
    "one hand maces": "weapon",
    "two hand maces": "weapon",
    "one hand swords": "weapon",
    "two hand swords": "weapon",
    "one hand axes": "weapon",
    "two hand axes": "weapon",
    "daggers": "weapon",
    "claws": "weapon",
    "spears": "weapon",
    "flails": "weapon",
    "talismans": "weapon",
    "talisman": "weapon",
    "jewels": "jewel",
    "waystones": "waystone",
    "life flasks": "flask",
    "mana flasks": "flask",
    "charms": "charm",
    "skill gems": "gem",
    "support gems": "gem",
    "spirit gems": "gem",
    "uncut skill gems": "gem",
    "uncut support gems": "gem",
    "uncut spirit gems": "gem",
    "stackable currency": "currency",
    "omen": "currency",
    "omens": "currency",
    "socketable": "currency",
    "runes": "currency",
    "soul cores": "currency",
    "tablet": "tablet",
    "tablets": "tablet",
    "relics": "relic",
}

# Advanced Ctrl+Alt+C header line:
# { Prefix Modifier "Rogue's" (Tier: 3) — Life, Defences }
# { Fractured Prefix Modifier "Tyrannical" (Tier: 1) — Damage, Physical }
# { Desecrated Suffix Modifier "of Mastery" (Tier: 2) — Attack, Speed }
# { Implicit Modifier — Defense }
_ADV_HEADER_RE = re.compile(
    r"^\{\s*(?:(Fractured|Desecrated|Corrupted)\s+)?"
    r"(Prefix|Suffix|Implicit|Enchant|Rune|Corrupted|Fractured|Desecrated)?\s*"
    r"(?:Modifier)?\s*(?:\"([^\"]+)\")?\s*"
    r"(?:\(Tier:\s*(\d+)\))?\s*"
    r"(?:[—–-]\s*(.+?))?\s*\}$",
    re.I,
)

# Canonical PoE 2 modifier regex catalog: (canonical_key, display_name, likely_kind, pattern)
_MOD_CATALOG: tuple[tuple[str, str, str | None, re.Pattern[str]], ...] = (
    ("level_all_spell_skills", "+Level to All Spell Skills", "prefix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+spell\s+skills", re.I)),
    ("level_all_minion_skills", "+Level to All Minion Skills", "prefix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+minion\s+skills", re.I)),
    ("level_all_projectile_skills", "+Level to All Projectile Skills", "suffix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+projectile\s+skills", re.I)),
    ("level_all_melee_skills", "+Level to All Melee Skills", "suffix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+melee\s+skills", re.I)),
    ("level_elemental_skills", "+Level to Elemental Spell Skills", "prefix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+(?:lightning|cold|fire|chaos|physical)\s+(?:spell\s+)?skills", re.I)),
    ("level_all_skills", "+Level to All Skills", "prefix", re.compile(r"\+\d+\s+to\s+level\s+of\s+all\s+skills", re.I)),
    ("movement_speed", "Movement Speed", "prefix", re.compile(r"\d+%?\s+increased\s+movement\s+speed", re.I)),
    ("spirit", "Spirit", "prefix", re.compile(r"\+\d+\s+to\s+spirit|\d+%\s+increased\s+spirit", re.I)),
    ("maximum_life", "Maximum Life", "prefix", re.compile(r"\+\d+\s+to\s+maximum\s+life|\d+%\s+increased\s+maximum\s+life", re.I)),
    ("maximum_mana", "Maximum Mana", "prefix", re.compile(r"\+\d+\s+to\s+maximum\s+mana|\d+%\s+increased\s+maximum\s+mana", re.I)),
    ("maximum_energy_shield", "Maximum Energy Shield", "prefix", re.compile(r"(?:\+\d+\s+to\s+maximum\s+energy\s+shield|\d+%\s+increased\s+energy\s+shield)", re.I)),
    ("all_elemental_resistances", "All Elemental Resistances", "suffix", re.compile(r"\+?\d+%\s+to\s+all\s+elemental\s+resistances", re.I)),
    ("fire_resistance", "Fire Resistance", "suffix", re.compile(r"\+?\d+%\s+to\s+fire\s+resistance", re.I)),
    ("cold_resistance", "Cold Resistance", "suffix", re.compile(r"\+?\d+%\s+to\s+cold\s+resistance", re.I)),
    ("lightning_resistance", "Lightning Resistance", "suffix", re.compile(r"\+?\d+%\s+to\s+lightning\s+resistance", re.I)),
    ("chaos_resistance", "Chaos Resistance", "suffix", re.compile(r"\+?\d+%\s+to\s+chaos\s+resistance", re.I)),
    ("all_attributes", "All Attributes", "suffix", re.compile(r"\+\d+\s+to\s+all\s+attributes", re.I)),
    ("strength", "Strength", "suffix", re.compile(r"\+\d+\s+to\s+strength", re.I)),
    ("dexterity", "Dexterity", "suffix", re.compile(r"\+\d+\s+to\s+dexterity", re.I)),
    ("intelligence", "Intelligence", "suffix", re.compile(r"\+\d+\s+to\s+intelligence", re.I)),
    ("attack_speed", "Attack Speed", "suffix", re.compile(r"\d+%\s+increased\s+attack\s+speed", re.I)),
    ("cast_speed", "Cast Speed", "suffix", re.compile(r"\d+%\s+increased\s+cast\s+speed", re.I)),
    ("critical_hit_chance", "Critical Hit Chance", "suffix", re.compile(r"\d+%?\s+increased\s+critical\s+(?:hit|strike)\s+chance|\+\d+(?:\.\d+)?%\s+to\s+critical\s+hit\s+chance", re.I)),
    ("critical_damage_bonus", "Critical Damage Bonus", "suffix", re.compile(r"\+?\d+%?\s+(?:to\s+)?critical\s+(?:damage\s+bonus|strike\s+multiplier)", re.I)),
    ("spell_damage", "Spell Damage", "prefix", re.compile(r"\d+%\s+increased\s+spell\s+damage", re.I)),
    ("lightning_damage", "Lightning Damage", "prefix", re.compile(r"adds\s+\d+\s+to\s+\d+\s+lightning\s+damage|\d+%\s+increased\s+lightning\s+damage|gain\s+\d+%\s+of\s+damage\s+as\s+extra\s+lightning", re.I)),
    ("cold_damage", "Cold Damage", "prefix", re.compile(r"adds\s+\d+\s+to\s+\d+\s+cold\s+damage|\d+%\s+increased\s+cold\s+damage|gain\s+\d+%\s+of\s+damage\s+as\s+extra\s+cold", re.I)),
    ("fire_damage", "Fire Damage", "prefix", re.compile(r"adds\s+\d+\s+to\s+\d+\s+fire\s+damage|\d+%\s+increased\s+fire\s+damage|gain\s+\d+%\s+of\s+damage\s+as\s+extra\s+fire", re.I)),
    ("physical_damage", "Physical Damage", "prefix", re.compile(r"adds\s+\d+\s+to\s+\d+\s+physical\s+damage|\d+%\s+increased\s+physical\s+damage", re.I)),
    ("elemental_damage_attacks", "Elemental Damage with Attacks", "prefix", re.compile(r"\d+%\s+increased\s+elemental\s+damage\s+with\s+attacks", re.I)),
    ("bow_damage", "Damage with Bow Skills", "prefix", re.compile(r"\d+%\s+increased\s+damage\s+with\s+bow\s+skills", re.I)),
    ("projectile_speed", "Projectile Speed", "suffix", re.compile(r"\d+%\s+increased\s+projectile\s+speed", re.I)),
    ("area_of_effect", "Area of Effect", "suffix", re.compile(r"\d+%\s+increased\s+area\s+of\s+effect", re.I)),
    ("minion_damage", "Minion Damage", "prefix", re.compile(r"minions?\s+(?:deal|have)\s+\d+%\s+increased\s+damage", re.I)),
    ("armour", "Armour", "prefix", re.compile(r"\+\d+\s+to\s+armour|\d+%\s+increased\s+armour", re.I)),
    ("evasion", "Evasion Rating", "prefix", re.compile(r"\+\d+\s+to\s+evasion|\d+%\s+increased\s+evasion", re.I)),
    ("rarity_of_items", "Item Rarity", "suffix", re.compile(r"\d+%\s+increased\s+rarity\s+of\s+items\s+found", re.I)),
    ("mana_regeneration", "Mana Regeneration", "suffix", re.compile(r"\d+%\s+increased\s+mana\s+regeneration", re.I)),
    ("life_regeneration", "Life Regeneration", "suffix", re.compile(r"regenerate\s+[\d\.]+\s+life\s+per\s+second", re.I)),
    ("life_leech", "Life Leech", "suffix", re.compile(r"leech\s+[\d\.]+%\s+of\s+.*damage\s+as\s+life", re.I)),
    ("mana_leech", "Mana Leech", "suffix", re.compile(r"leech\s+[\d\.]+%\s+of\s+.*damage\s+as\s+mana", re.I)),
    ("accuracy", "Accuracy Rating", "suffix", re.compile(r"\+\d+\s+to\s+accuracy\s+rating", re.I)),
    ("stun_threshold", "Stun Threshold", "suffix", re.compile(r"stun\s+threshold", re.I)),
    ("block_chance", "Block Chance", "prefix", re.compile(r"increased\s+block\s+chance|\+\d+%\s+to\s+block\s+chance", re.I)),
    ("charm_slots", "Charm Slots", "suffix", re.compile(r"\+\d+\s+charm\s+slots?", re.I)),
    ("anointed_passive", "Anointed Notable", "enchant", re.compile(r"^allocates\s+.+", re.I)),
)

_NUM_RE = re.compile(r"[+-]?\d+(?:\.\d+)?")
_RANGE_RE = re.compile(r"(\d+)\s*-\s*(\d+)")


def is_poe2_clipboard_text(text: str) -> bool:
    """Fast check returning True if clipboard text is a native Path of Exile 2 Ctrl+C item."""
    if not text or len(text) < 25:
        return False
    head = "\n".join(text.strip().splitlines()[:12])
    return "Item Class:" in head and "Rarity:" in head


def _classify_mod_line(
    raw_line: str,
    section: str = "explicit",
    adv_kind: str | None = None,
    adv_name: str | None = None,
    adv_tier: int | None = None,
    adv_tags: list[str] | None = None,
    adv_fractured: bool = False,
) -> Poe2Mod:
    line = raw_line.strip()
    is_fractured = adv_fractured or ("(fractured)" in line.lower())
    if "(implicit)" in line.lower():
        section = "implicit"
    elif "(rune)" in line.lower():
        section = "rune"
    elif "(enchant)" in line.lower():
        section = "enchant"

    clean = re.sub(r"\s*\((?:implicit|rune|enchant|fractured|augmented|desecrated)\)\s*", "", line, flags=re.I).strip()
    # Strip inline roll range brackets e.g. "+62(50-69) to maximum Life" -> "+62 to maximum Life"
    clean_no_ranges = re.sub(r"\(\s*\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?\s*\)", "", clean)

    vals = [float(x) for x in _NUM_RE.findall(clean_no_ranges)]
    is_pct = "%" in clean_no_ranges

    for key, disp, likely_kind, pat in _MOD_CATALOG:
        if pat.search(clean_no_ranges):
            eff_kind = adv_kind or (likely_kind if section == "explicit" else section)
            return Poe2Mod(
                raw_text=clean,
                canonical_key=key,
                display_name=disp,
                section=section,
                affix_kind=eff_kind,
                mod_name=adv_name,
                tier=adv_tier,
                tags=list(adv_tags or []),
                values=vals,
                is_percent=is_pct,
                is_fractured=is_fractured,
            )

    slug = re.sub(r"[^a-z0-9]+", "_", clean_no_ranges.lower()).strip("_")[:48] or "other_mod"
    return Poe2Mod(
        raw_text=clean,
        canonical_key=slug,
        display_name=clean[:54],
        section=section,
        affix_kind=adv_kind,
        mod_name=adv_name,
        tier=adv_tier,
        tags=list(adv_tags or []),
        values=vals,
        is_percent=is_pct,
        is_fractured=is_fractured,
    )


def _first_int(line: str) -> int | None:
    m = re.search(r"(\d[\d,]*)", line)
    return int(m.group(1).replace(",", "")) if m else None


def _first_float(line: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)", line)
    return float(m.group(1)) if m else None


def parse_poe2_clipboard(text: str) -> Poe2Item:
    """Parse native Path of Exile 2 Ctrl+C or Ctrl+Alt+C clipboard text into a structured Poe2Item."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    sections = [
        [ln.strip() for ln in blk.splitlines() if ln.strip()]
        for blk in norm.split(_SEPARATOR)
    ]
    sections = [s for s in sections if s]

    item_class = "Unknown"
    rarity = "unknown"
    name = "Unknown Item"
    base_type = ""

    # Section 0: Header (Item Class, Rarity, Name, Base Type)
    if sections:
        hdr = sections[0]
        name_lines: list[str] = []
        for ln in hdr:
            if ln.lower().startswith("item class:"):
                item_class = ln.split(":", 1)[1].strip()
            elif ln.lower().startswith("rarity:"):
                rarity = ln.split(":", 1)[1].strip().lower()
            else:
                name_lines.append(ln)
        if len(name_lines) >= 2:
            name = name_lines[0]
            base_type = name_lines[1]
        elif len(name_lines) == 1:
            name = name_lines[0]
            base_type = name_lines[0]

    slot = _ITEM_CLASS_TO_SLOT.get(item_class.lower(), "unknown")
    item = Poe2Item(
        item_class=item_class,
        slot=slot,
        rarity=rarity,
        name=name,
        base_type=base_type,
        raw_text=norm,
    )

    phys_avg = 0.0
    elem_avg = 0.0
    seen_ilvl = False
    has_adv = False
    prefix_cnt = 0
    suffix_cnt = 0

    for sec in sections[1:]:
        first = sec[0]
        low0 = first.lower()

        # Single-word status sections
        if len(sec) == 1 and low0 == "corrupted":
            item.is_corrupted = True
            continue
        if len(sec) == 1 and low0 == "mirrored":
            item.is_mirrored = True
            continue
        if len(sec) == 1 and low0 == "unidentified":
            item.is_unidentified = True
            continue
        if len(sec) == 1 and low0 in ("split", "sanctified", "desecrated"):
            continue

        # Requirements section
        if low0.startswith("requirements:"):
            for ln in sec[1:]:
                ll = ln.lower()
                if ll.startswith("level:"):
                    item.req_level = _first_int(ln)
                elif ll.startswith("str"):
                    item.req_str = _first_int(ln)
                elif ll.startswith("dex"):
                    item.req_dex = _first_int(ln)
                elif ll.startswith("int"):
                    item.req_int = _first_int(ln)
            continue

        # Item Level section
        if any(ln.lower().startswith("item level:") for ln in sec):
            for ln in sec:
                if ln.lower().startswith("item level:"):
                    item.item_level = _first_int(ln)
                    seen_ilvl = True
            continue

        # Sockets section
        if any(ln.lower().startswith("sockets:") for ln in sec):
            for ln in sec:
                if ln.lower().startswith("sockets:"):
                    rhs = ln.split(":", 1)[1].strip()
                    tokens = [t for t in rhs.split() if t]
                    item.sockets_total = len(tokens)
            continue

        # Properties section (before Item Level): Quality, Armour, Evasion, ES, Weapon Damage, Waystone Tier
        if not seen_ilvl and any(
            ln.lower().startswith(
                (
                    "quality:",
                    "armour:",
                    "evasion rating:",
                    "energy shield:",
                    "block chance:",
                    "spirit:",
                    "physical damage:",
                    "elemental damage:",
                    "chaos damage:",
                    "critical hit chance:",
                    "attacks per second:",
                    "waystone tier:",
                    "waystone drop chance:",
                    "waystone area level:",
                    "monster level:",
                    "revives available:",
                    "item rarity:",
                    "monster pack size:",
                    "magic monsters:",
                    "rare monsters:",
                    "charm slots:",
                )
            )
            for ln in sec
        ):
            for ln in sec:
                ll = ln.lower()
                if ll.startswith("quality:"):
                    item.quality = _first_int(ln) or 0
                elif ll.startswith("armour:"):
                    item.armour = _first_int(ln)
                elif ll.startswith("evasion rating:"):
                    item.evasion = _first_int(ln)
                elif ll.startswith("energy shield:"):
                    item.energy_shield = _first_int(ln)
                elif ll.startswith("block chance:"):
                    item.block_chance = _first_float(ln)
                elif ll.startswith("spirit:"):
                    item.spirit_base = _first_int(ln)
                elif ll.startswith("critical hit chance:"):
                    item.crit_chance = _first_float(ln)
                elif ll.startswith("attacks per second:"):
                    item.aps = _first_float(ln)
                elif ll.startswith("physical damage:"):
                    for lo, hi in _RANGE_RE.findall(ln):
                        phys_avg += (float(lo) + float(hi)) * 0.5
                elif ll.startswith(("elemental damage:", "chaos damage:")):
                    for lo, hi in _RANGE_RE.findall(ln):
                        elem_avg += (float(lo) + float(hi)) * 0.5
                elif ll.startswith("waystone tier:"):
                    item.waystone_tier = _first_int(ln)
                elif ll.startswith("waystone drop chance:"):
                    item.waystone_drop_chance = _first_int(ln)
            continue

        # Flavor text / help text / note sections (skip gracefully)
        if any(
            ll.startswith(("place into ", "right click ", "can be used ", "note:", "price:", "~b/o", "~price"))
            for ll in (s.lower() for s in sec)
        ):
            continue

        # Modifier section (Implicit / Rune / Enchant / Explicit / Waystone mods)
        # Check if this section is explicitly rune, enchant, or implicit
        cur_kind: str | None = None
        cur_name: str | None = None
        cur_tier: int | None = None
        cur_tags: list[str] = []
        cur_fractured = False
        adv_mod_counted = False

        for ln in sec:
            m_adv = _ADV_HEADER_RE.match(ln)
            if m_adv:
                has_adv = True
                qual_raw = (m_adv.group(1) or "").strip().lower()
                kind_raw = (m_adv.group(2) or "").strip().lower()
                cur_fractured = qual_raw == "fractured" or kind_raw == "fractured"
                cur_kind = kind_raw if kind_raw in ("prefix", "suffix", "implicit", "enchant", "rune") else None
                cur_name = m_adv.group(3)
                cur_tier = int(m_adv.group(4)) if m_adv.group(4) else None
                cur_tags = [t.strip() for t in (m_adv.group(5) or "").split(",") if t.strip()]
                adv_mod_counted = False
                continue

            # Ignore pure flavor quotes on Uniques (heuristic: no digits, no %, no "Allocates", no PoE keywords)
            if (
                rarity == "unique"
                and not re.search(r"\d|%|allocates|cannot|always|never|trigger|skills|grants|socket", ln, re.I)
                and not ln.startswith("{")
            ):
                continue

            sec_kind = "waystone" if item.is_waystone else "explicit"
            if "(implicit)" in ln.lower() or cur_kind == "implicit":
                sec_kind = "implicit"
            elif "(rune)" in ln.lower() or cur_kind == "rune":
                sec_kind = "rune"
            elif "(enchant)" in ln.lower() or cur_kind == "enchant" or ln.lower().startswith("allocates "):
                sec_kind = "enchant"

            mod = _classify_mod_line(
                ln,
                section=sec_kind,
                adv_kind=cur_kind,
                adv_name=cur_name,
                adv_tier=cur_tier,
                adv_tags=cur_tags,
                adv_fractured=cur_fractured,
            )

            if mod.section == "implicit":
                item.implicits.append(mod)
            elif mod.section == "rune":
                item.rune_mods.append(mod)
                item.sockets_filled = min(max(item.sockets_total, item.sockets_filled + 1), item.sockets_filled + 1)
            elif mod.section == "enchant":
                item.enchants.append(mod)
            else:
                item.explicits.append(mod)
                if has_adv and cur_kind in ("prefix", "suffix") and not adv_mod_counted:
                    if cur_kind == "prefix":
                        prefix_cnt += 1
                    else:
                        suffix_cnt += 1
                    adv_mod_counted = True

    # Compute Weapon DPS if weapon damage + APS present
    if item.aps and (phys_avg > 0 or elem_avg > 0):
        item.pdps = round(phys_avg * item.aps, 1) if phys_avg > 0 else 0.0
        item.edps = round(elem_avg * item.aps, 1) if elem_avg > 0 else 0.0
        item.total_dps = round((phys_avg + elem_avg) * item.aps, 1)

    item.has_advanced_info = has_adv
    if has_adv:
        item.prefixes_count = prefix_cnt
        item.suffixes_count = suffix_cnt
    elif item.rarity in ("magic", "rare") and not item.is_waystone:
        # Estimate prefix/suffix counts from canonical affix kinds when user used plain Ctrl+C
        p_est = sum(1 for m in item.explicits if m.affix_kind == "prefix")
        s_est = sum(1 for m in item.explicits if m.affix_kind == "suffix")
        cap = item.max_affixes_per_side
        item.prefixes_count = min(cap, p_est)
        item.suffixes_count = min(cap, s_est)

    return item
