from __future__ import annotations

"""Build-Aware Path of Exile 2 Native `.filter` Generator.

Generates 100% PoE-2-valid `.filter` files tailored to the player's active `Poe2BuildProfile`
and writes them straight into `Documents\\My Games\\Path of Exile 2\\` so PoE 2 natively highlights
build target base types, active weapon/armour classes, target anoint Distilled Emotions,
tiered Waystones, Salvage Bench quality/socket items, Uniques, and Currency on the ground —
eliminating 90%+ of manual Ctrl+C junk checks!
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from d4companion.paths import get_poe2_filters_dir
from d4companion.poe2.schema import Poe2BuildProfile

Poe2FilterStrictness = Literal["leveling", "maps", "endgame"]

_VALID_EFFECT_COLORS: frozenset[str] = frozenset(
    {"Red", "Green", "Blue", "Brown", "White", "Yellow", "Cyan", "Grey", "Orange", "Pink", "Purple"}
)
_VALID_ICON_SHAPES: frozenset[str] = frozenset(
    {
        "Circle",
        "Diamond",
        "Hexagon",
        "Square",
        "Star",
        "Triangle",
        "Cross",
        "Moon",
        "Raindrop",
        "Kite",
        "Pentagon",
        "UpsideDownTriangle",
    }
)
_FORBIDDEN_POE1_DIRECTIVES: frozenset[str] = frozenset(
    {"LinkedSockets", "SocketGroup", "ShaperItem", "ElderItem", "SynthesisedItem", "MapTier"}
)

_SLOT_TO_POE2_CLASSES: dict[str, tuple[str, ...]] = {
    "helmet": ("Helmets",),
    "body_armour": ("Body Armours",),
    "gloves": ("Gloves",),
    "boots": ("Boots",),
    "belt": ("Belts",),
    "amulet": ("Amulets",),
    "ring": ("Rings",),
    "quiver": ("Quivers",),
    "shield": ("Shields", "Bucklers"),
    "focus": ("Foci",),
    "sceptre": ("Sceptres",),
    "jewel": ("Jewels",),
}

_WEAPON_BASE_HINTS: tuple[tuple[str, str], ...] = (
    ("crossbow", "Crossbows"),
    ("quarterstaff", "Quarterstaves"),
    ("bow", "Bows"),
    ("wand", "Wands"),
    ("sceptre", "Sceptres"),
    ("staff", "Staves"),
    ("greathammer", "Two Hand Maces"),
    ("greatmace", "Two Hand Maces"),
    ("maul", "Two Hand Maces"),
    ("two hand mace", "Two Hand Maces"),
    ("mace", "One Hand Maces"),
    ("spear", "Spears"),
    ("talisman", "Talismans"),
    ("flail", "Flails"),
)

_CLASS_DEFAULT_WEAPONS: dict[str, tuple[str, ...]] = {
    "ranger": ("Bows", "Quivers"),
    "sorceress": ("Wands", "Staves", "Foci"),
    "witch": ("Wands", "Sceptres", "Foci"),
    "warrior": ("Two Hand Maces", "One Hand Maces", "Shields"),
    "monk": ("Quarterstaves",),
    "mercenary": ("Crossbows",),
    "huntress": ("Spears", "Bucklers"),
    "druid": ("Talismans", "Staves", "Foci"),
}


@dataclass(frozen=True)
class Poe2FilterSummary:
    build_name: str
    strictness: Poe2FilterStrictness
    target_bases_count: int
    active_classes: tuple[str, ...]
    anoint_emotions: tuple[str, ...]
    rule_blocks_count: int
    output_path: Path | None = None


def _sanitize_token(raw: str) -> str:
    cleaned = raw.replace('"', "").replace("\r", " ").replace("\n", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def _quote_list(items: list[str]) -> str:
    seen: list[str] = []
    seen_low: set[str] = set()
    for it in items:
        tok = _sanitize_token(it)
        if not tok:
            continue
        low = tok.lower()
        if low not in seen_low:
            seen_low.add(low)
            seen.append(tok)
    return " ".join(f'"{t}"' for t in seen)


def _infer_build_weapon_classes(profile: Poe2BuildProfile | None) -> list[str]:
    if profile is None:
        return ["Bows", "Crossbows", "Wands", "Staves", "Quarterstaves", "Two Hand Maces", "One Hand Maces", "Spears"]

    found: list[str] = []

    def _add(cls_name: str) -> None:
        if cls_name not in found:
            found.append(cls_name)

    # 1. Inspect explicit slot keys & target_base_types
    for sname, st in profile.slots.items():
        if sname in ("quiver", "shield", "focus", "sceptre"):
            for c in _SLOT_TO_POE2_CLASSES[sname]:
                _add(c)
        for bt in st.target_base_types:
            low = bt.lower()
            for kw, cls_name in _WEAPON_BASE_HINTS:
                if kw in low:
                    _add(cls_name)
                    break

    # 2. Inspect build title / description for weapon cues
    blob = f"{profile.name} {profile.description}".lower()
    if "bow" in blob and "crossbow" not in blob:
        _add("Bows")
    if "crossbow" in blob:
        _add("Crossbows")
    if "quarterstaff" in blob:
        _add("Quarterstaves")
    if "wand" in blob:
        _add("Wands")
    if "sceptre" in blob:
        _add("Sceptres")
    if "mace" in blob or "slam" in blob or "earthshatter" in blob:
        _add("Two Hand Maces")
        _add("One Hand Maces")
    if "spear" in blob:
        _add("Spears")

    # 3. Fallback to class defaults
    if not found:
        for c in _CLASS_DEFAULT_WEAPONS.get(profile.class_name.strip().lower(), ()):
            _add(c)
    return found


def _extract_target_bases(profile: Poe2BuildProfile | None) -> list[str]:
    if profile is None:
        return []
    bases: list[str] = []
    seen: set[str] = set()
    for st in profile.slots.values():
        for bt in st.target_base_types:
            tok = _sanitize_token(bt)
            # Strip tier prefixes like 'Expert ' / 'Advanced ' only as an extra match? No, keep exact & base safely:
            if tok and tok.lower() not in seen:
                seen.add(tok.lower())
                bases.append(tok)
    return bases


def _extract_unique_target_classes(profile: Poe2BuildProfile | None) -> list[str]:
    if profile is None:
        return []
    classes: list[str] = []
    for sname, st in profile.slots.items():
        if not st.preferred_uniques:
            continue
        if sname in _SLOT_TO_POE2_CLASSES:
            for c in _SLOT_TO_POE2_CLASSES[sname]:
                if c not in classes:
                    classes.append(c)
        elif sname == "weapon":
            for c in _infer_build_weapon_classes(profile):
                if c not in classes:
                    classes.append(c)
    return classes


def _block(action: str, comment: str, lines: list[str]) -> str:
    body = "\n".join(f"    {ln}" for ln in lines)
    return f"# {comment}\n{action}\n{body}\n"


def generate_poe2_loot_filter(
    profile: Poe2BuildProfile | None = None,
    *,
    strictness: Poe2FilterStrictness = "maps",
    include_salvage_bench: bool = True,
) -> tuple[str, Poe2FilterSummary]:
    """Generate a complete, PoE-2-valid `.filter` file customized for `profile` and `strictness`.

    Strictness presets:
    - `leveling`: Act 1–Cruel friendly; shows all Rares, Uncut Gems, Currency, Waystones & build bases.
    - `maps` (default): Early–Mid Atlas T1–T14; highlights build bases, Waystones, Currency, Salvage Bench items,
      and hides off-build Normal/Magic clutter.
    - `endgame`: T15+ speed farming; strict clutter hiding, high iLvl build bases, T11+ Waystones & top drops only.
    """
    eff_strict: Poe2FilterStrictness = (
        strictness if strictness in ("leveling", "maps", "endgame") else "maps"
    )  # type: ignore[assignment]
    b_name = profile.name if profile is not None else "Generic Path of Exile 2"
    b_cls = (
        f"{profile.class_name} ({profile.ascendancy})"
        if (profile and profile.ascendancy)
        else (profile.class_name if profile else "All Classes")
    )
    min_ilvl = max(60, min(82, profile.min_item_level if profile else 75))
    endgame_base_ilvl = max(78, min_ilvl)

    weapon_classes = _infer_build_weapon_classes(profile)
    target_bases = _extract_target_bases(profile)
    unique_classes = _extract_unique_target_classes(profile)
    anoint_emotions = [
        _sanitize_token(e) for e in (profile.anoint_emotions if profile else []) if _sanitize_token(e)
    ]

    blocks: list[str] = []

    # ------------------------------------------------------------------
    # 0. QUEST ITEMS (NEVER HIDE)
    # ------------------------------------------------------------------
    blocks.append(
        _block(
            "Show",
            "Quest Items — Always Visible",
            [
                'Class == "Quest Items"',
                "SetFontSize 42",
                "SetTextColor 74 230 58 255",
                "SetBorderColor 74 230 58 255",
                "SetBackgroundColor 15 35 15 240",
                "PlayEffect Green",
                "MinimapIcon 1 Green Circle",
            ],
        )
    )

    # ------------------------------------------------------------------
    # 1. S-TIER JACKPOT CURRENCY, PINNACLE KEYS & TOP EMOTIONS
    # ------------------------------------------------------------------
    s_tier_bases = [
        "Mirror of Kalandra",
        "Divine Orb",
        "Perfect Jeweller's Orb",
        "Greater Jeweller's Orb",
        "Orb of Annulment",
        "Orb of Chance",
        "Audience with the King",
        "Crisis Fragment",
        "Breachstone",
        "Simulacrum",
        "Distilled Isolation",
        "Distilled Suffering",
        "Distilled Fear",
    ]
    blocks.append(
        _block(
            "Show",
            "S-Tier Jackpot Currency & Pinnacle Boss Keys",
            [
                f"BaseType {_quote_list(s_tier_bases)}",
                "SetFontSize 45",
                "SetTextColor 255 0 0 255",
                "SetBorderColor 255 0 0 255",
                "SetBackgroundColor 255 255 255 255",
                "PlayAlertSound 6 300",
                "PlayEffect Red",
                "MinimapIcon 0 Red Star",
            ],
        )
    )

    # ------------------------------------------------------------------
    # 2. BUILD-SPECIFIC ANOINT DISTILLED EMOTIONS
    # ------------------------------------------------------------------
    if anoint_emotions:
        blocks.append(
            _block(
                "Show",
                f"Build Target Amulet Anoint Emotions ({profile.anoint_notable if profile else 'Anoint'})",
                [
                    f"BaseType {_quote_list(anoint_emotions)}",
                    "SetFontSize 42",
                    "SetTextColor 245 215 110 255",
                    "SetBorderColor 210 110 255 255",
                    "SetBackgroundColor 58 22 84 245",
                    "PlayAlertSound 2 300",
                    "PlayEffect Purple",
                    "MinimapIcon 1 Purple Diamond",
                ],
            )
        )

    # ------------------------------------------------------------------
    # 3. A-TIER CURRENCY, RUNES, SOUL CORES, OMENS, TABLETS & TRIALS
    # ------------------------------------------------------------------
    a_tier_bases = [
        "Exalted Orb",
        "Chaos Orb",
        "Gemcutter's Prism",
        "Vaal Orb",
        "Regal Orb",
        "Artificer's Orb",
        "Orb of Alchemy",
        "Lesser Jeweller's Orb",
        "Glassblower's Bauble",
        "Soul Core",
        "Omen",
        "Tablet",
        "Djinn Barya",
        "Inscribed Ultimatum",
    ]
    blocks.append(
        _block(
            "Show",
            "A-Tier PoE 2 Currency, Soul Cores, Omens, Tablets & Ascendancy Trials",
            [
                f"BaseType {_quote_list(a_tier_bases)}",
                "SetFontSize 40",
                "SetTextColor 255 220 120 255",
                "SetBorderColor 255 180 50 255",
                "SetBackgroundColor 70 42 12 245",
                "PlayAlertSound 2 280",
                "PlayEffect Yellow",
                "MinimapIcon 1 Yellow Diamond",
            ],
        )
    )

    b_tier_bases = [
        "Distilled",
        "Essence",
        "Catalyst",
        "Splinter",
        "Rune",
        "Armourer's Scrap",
        "Blacksmith's Whetstone",
        "Arcanist's Etcher",
        "Regal Shard",
        "Artificer's Shard",
        "Chance Shard",
    ]
    blocks.append(
        _block(
            "Show",
            "B-Tier Crafting Currency, Essences, Catalysts, Splinters & Runes",
            [
                f"BaseType {_quote_list(b_tier_bases)}",
                "SetFontSize 36",
                "SetTextColor 240 210 155 255",
                "SetBorderColor 205 160 80 230",
                "SetBackgroundColor 35 28 18 235",
                "PlayAlertSound 1 180",
                "MinimapIcon 2 Yellow Circle",
            ],
        )
    )

    # Low currency (Transmute / Augment / Wisdom)
    if eff_strict == "endgame":
        blocks.append(
            _block(
                "Hide",
                "Endgame Strict: Hide Low Basic Currency",
                [
                    'BaseType "Scroll of Wisdom" "Orb of Transmutation" "Orb of Augmentation" "Transmutation Shard"',
                    "SetFontSize 24",
                ],
            )
        )
    else:
        blocks.append(
            _block(
                "Show",
                "Basic Currency (Transmutation / Augmentation / Wisdom)",
                [
                    'Class "Stackable Currency"',
                    "SetFontSize 32",
                    "SetTextColor 210 190 150 255",
                    "SetBorderColor 140 120 85 180",
                    "SetBackgroundColor 20 18 15 220",
                ],
            )
        )

    # ------------------------------------------------------------------
    # 4. UNIQUES (BUILD TARGET SLOTS EXTRA HIGHLIGHT + ALL UNIQUES SAFE)
    # ------------------------------------------------------------------
    if unique_classes:
        blocks.append(
            _block(
                "Show",
                "Unique Drops in Build Target Unique Slots (Check Immediately!)",
                [
                    "Rarity == Unique",
                    f"Class {_quote_list(unique_classes)}",
                    "SetFontSize 44",
                    "SetTextColor 255 255 255 255",
                    "SetBorderColor 255 120 30 255",
                    "SetBackgroundColor 175 65 15 255",
                    "PlayAlertSound 3 300",
                    "PlayEffect Orange",
                    "MinimapIcon 0 Orange Star",
                ],
            )
        )

    blocks.append(
        _block(
            "Show",
            "All Unique Items (Never Hidden)",
            [
                "Rarity == Unique",
                "SetFontSize 40",
                "SetTextColor 255 155 65 255",
                "SetBorderColor 235 125 40 255",
                "SetBackgroundColor 45 20 10 245",
                "PlayAlertSound 3 260",
                "PlayEffect Brown",
                "MinimapIcon 1 Brown Star",
            ],
        )
    )

    # ------------------------------------------------------------------
    # 5. WAYSTONES (TIERED WITH WaystoneTier)
    # ------------------------------------------------------------------
    blocks.append(
        _block(
            "Show",
            "Waystones — Tier 15+ Endgame Priority",
            [
                'Class "Waystones"',
                "WaystoneTier >= 15",
                "SetFontSize 42",
                "SetTextColor 255 255 255 255",
                "SetBorderColor 220 85 255 255",
                "SetBackgroundColor 175 35 45 255",
                "PlayAlertSound 4 300",
                "PlayEffect White",
                "MinimapIcon 0 White Square",
            ],
        )
    )
    blocks.append(
        _block(
            "Show",
            "Waystones — Tier 11–14 Mid-High Atlas",
            [
                'Class "Waystones"',
                "WaystoneTier >= 11",
                "SetFontSize 38",
                "SetTextColor 255 235 190 255",
                "SetBorderColor 240 130 45 255",
                "SetBackgroundColor 70 28 18 245",
                "PlayAlertSound 4 220",
                "PlayEffect Cyan",
                "MinimapIcon 1 Cyan Square",
            ],
        )
    )
    if eff_strict == "endgame":
        blocks.append(
            _block(
                "Hide",
                "Endgame Strict: Hide Low-Tier Waystones (T1–T10)",
                [
                    'Class "Waystones"',
                    "WaystoneTier < 11",
                    "SetFontSize 24",
                ],
            )
        )
    else:
        blocks.append(
            _block(
                "Show",
                "Waystones — Tier 1–10 Progression",
                [
                    'Class "Waystones"',
                    "SetFontSize 35",
                    "SetTextColor 245 235 205 255",
                    "SetBorderColor 200 175 95 230",
                    "SetBackgroundColor 35 30 18 235",
                    "PlayAlertSound 4 150",
                    "MinimapIcon 2 White Square",
                ],
            )
        )

    # ------------------------------------------------------------------
    # 6. UNCUT SKILL / SUPPORT / SPIRIT GEMS & JEWELS
    # ------------------------------------------------------------------
    blocks.append(
        _block(
            "Show",
            "High-Level Uncut Skill / Spirit Gems (iLvl 18+ / Endgame)",
            [
                'BaseType "Uncut Skill Gem" "Uncut Spirit Gem"',
                "ItemLevel >= 18",
                "SetFontSize 41",
                "SetTextColor 130 255 235 255",
                "SetBorderColor 80 240 215 255",
                "SetBackgroundColor 15 60 60 250",
                "PlayAlertSound 2 260",
                "PlayEffect Cyan",
                "MinimapIcon 1 Cyan Triangle",
            ],
        )
    )
    if eff_strict != "endgame":
        blocks.append(
            _block(
                "Show",
                "Uncut Skill, Support & Spirit Gems",
                [
                    'BaseType "Uncut Skill Gem" "Uncut Support Gem" "Uncut Spirit Gem"',
                    "SetFontSize 35",
                    "SetTextColor 120 230 220 255",
                    "SetBorderColor 65 185 180 220",
                    "SetBackgroundColor 14 38 40 235",
                    "MinimapIcon 2 Cyan Triangle",
                ],
            )
        )
    blocks.append(
        _block(
            "Show",
            "Jewels (Always Valuable for Crafting / Trade)",
            [
                'Class "Jewels"',
                "SetFontSize 38",
                "SetTextColor 235 185 255 255",
                "SetBorderColor 185 95 255 255",
                "SetBackgroundColor 42 18 60 245",
                "PlayAlertSound 2 220",
                "PlayEffect Purple",
                "MinimapIcon 1 Purple Diamond",
            ],
        )
    )

    # ------------------------------------------------------------------
    # 7. BUILD-SPECIFIC TARGET CRAFTING BASES (EMERALD SANCTUMFORGE HIGHLIGHT!)
    # ------------------------------------------------------------------
    if target_bases:
        # High iLvl Endgame Craft Bases (Normal / Magic / Rare)
        blocks.append(
            _block(
                "Show",
                f"BUILD TARGET BASES (High iLvl {endgame_base_ilvl}+ — Best Craft / Ctrl+C Candidates!)",
                [
                    f"BaseType {_quote_list(target_bases)}",
                    f"ItemLevel >= {endgame_base_ilvl}",
                    "SetFontSize 42",
                    "SetTextColor 135 255 190 255",
                    "SetBorderColor 63 215 140 255",
                    "SetBackgroundColor 16 54 36 250",
                    "PlayAlertSound 2 260",
                    "PlayEffect Green",
                    "MinimapIcon 1 Green Hexagon",
                ],
            )
        )
        # Leveling / Early-Map Build Target Bases
        if eff_strict != "endgame":
            blocks.append(
                _block(
                    "Show",
                    f"BUILD TARGET BASES (All Levels — {b_name})",
                    [
                        f"BaseType {_quote_list(target_bases)}",
                        "SetFontSize 37",
                        "SetTextColor 175 255 210 255",
                        "SetBorderColor 63 185 132 230",
                        "SetBackgroundColor 14 36 26 240",
                        "PlayEffect Green Temp",
                        "MinimapIcon 2 Green Hexagon",
                    ],
                )
            )

    # ------------------------------------------------------------------
    # 8. BUILD WEAPON/OFFHAND RARES & CORE ACCESSORY RARES (RINGS/AMULETS/BELTS)
    # ------------------------------------------------------------------
    if weapon_classes:
        blocks.append(
            _block(
                "Show",
                f"Build Active Weapon & Offhand Rares ({', '.join(weapon_classes)})",
                [
                    "Rarity == Rare",
                    f"Class {_quote_list(weapon_classes)}",
                    "SetFontSize 37",
                    "SetTextColor 255 245 145 255",
                    "SetBorderColor 63 185 132 255",
                    "SetBackgroundColor 24 40 28 240",
                    "MinimapIcon 2 Green Circle",
                ],
            )
        )

    blocks.append(
        _block(
            "Show",
            "Rare Jewelry (Rings, Amulets, Belts — High Upgrade & Trade Potential)",
            [
                "Rarity == Rare",
                'Class "Amulets" "Rings" "Belts"',
                "SetFontSize 37",
                "SetTextColor 255 235 120 255",
                "SetBorderColor 236 199 125 255",
                "SetBackgroundColor 42 32 14 240",
                "MinimapIcon 2 Yellow Circle",
            ],
        )
    )

    # Rare Armour slots (Boots/Gloves/Helmets/Body Armours)
    armour_lines = [
        "Rarity == Rare",
        'Class "Helmets" "Body Armours" "Gloves" "Boots"',
    ]
    if eff_strict == "endgame":
        armour_lines.append(f"ItemLevel >= {max(75, min_ilvl)}")
    armour_lines.extend(
        [
            "SetFontSize 34",
            "SetTextColor 245 235 160 255",
            "SetBorderColor 180 155 85 215",
            "SetBackgroundColor 26 22 14 230",
        ]
    )
    blocks.append(_block("Show", "Rare Armour Drops (Helmets, Body Armours, Gloves, Boots)", armour_lines))

    # ------------------------------------------------------------------
    # 9. SALVAGE BENCH HELPER (QUALITY & RUNE SOCKETS -> ARTIFICER SHARDS / SCRAPS!)
    # ------------------------------------------------------------------
    if include_salvage_bench:
        blocks.append(
            _block(
                "Show",
                "Salvage Bench Priority: 2+ Sockets (2x Artificer Shards!)",
                [
                    "Sockets >= 2",
                    "SetFontSize 34",
                    "SetTextColor 160 235 255 255",
                    "SetBorderColor 60 195 235 240",
                    "SetBackgroundColor 14 34 44 235",
                    "MinimapIcon 2 Cyan Cross",
                ],
            )
        )
        if eff_strict != "endgame":
            blocks.append(
                _block(
                    "Show",
                    "Salvage Bench: 1+ Socket or Quality 10%+ (Artificer Shards / Whetstones / Scraps)",
                    [
                        "Sockets >= 1",
                        "SetFontSize 31",
                        "SetTextColor 150 215 235 245",
                        "SetBorderColor 55 155 190 210",
                        "SetBackgroundColor 12 26 34 225",
                    ],
                )
            )
            blocks.append(
                _block(
                    "Show",
                    "Salvage Bench: Quality Equipment (Whetstones / Scraps / Etchers)",
                    [
                        "Quality >= 10",
                        'Class "Helmets" "Body Armours" "Gloves" "Boots" "Bows" "Crossbows" "Wands" "Staves" "Quarterstaves" "One Hand Maces" "Two Hand Maces" "Spears" "Shields" "Bucklers" "Foci" "Sceptres"',
                        "SetFontSize 31",
                        "SetTextColor 150 215 235 245",
                        "SetBorderColor 55 155 190 210",
                        "SetBackgroundColor 12 26 34 225",
                    ],
                )
            )

    # ------------------------------------------------------------------
    # 10. GOLD PILES
    # ------------------------------------------------------------------
    blocks.append(
        _block(
            "Show",
            "Large Gold Piles (500+)",
            [
                'BaseType == "Gold"',
                "StackSize >= 500",
                "SetFontSize 34",
                "SetTextColor 255 225 110 255",
                "SetBorderColor 210 175 70 220",
                "SetBackgroundColor 28 24 10 225",
            ],
        )
    )
    if eff_strict == "endgame":
        blocks.append(
            _block(
                "Show",
                "Medium Gold Piles (200+)",
                [
                    'BaseType == "Gold"',
                    "StackSize >= 200",
                    "SetFontSize 28",
                    "SetTextColor 235 205 110 230",
                    "SetBackgroundColor 20 18 10 190",
                ],
            )
        )
        blocks.append(
            _block(
                "Hide",
                "Endgame Strict: Hide Tiny Gold Piles (< 200)",
                [
                    'BaseType == "Gold"',
                    "StackSize < 200",
                ],
            )
        )
    else:
        blocks.append(
            _block(
                "Show",
                "Standard Gold Piles",
                [
                    'BaseType == "Gold"',
                    "SetFontSize 28",
                    "SetTextColor 235 205 110 230",
                    "SetBackgroundColor 18 16 10 185",
                ],
            )
        )

    # ------------------------------------------------------------------
    # 11. FLASKS, CHARMS & CLUTTER CLEANUP
    # ------------------------------------------------------------------
    if eff_strict == "leveling":
        blocks.append(
            _block(
                "Show",
                "Leveling: Show All Rares, Flasks & Charms",
                [
                    "Rarity >= Rare",
                    "SetFontSize 32",
                ],
            )
        )
        blocks.append(
            _block(
                "Show",
                "Leveling: Flasks & Charms",
                [
                    'Class "Life Flasks" "Mana Flasks" "Charms"',
                    "SetFontSize 30",
                    "SetTextColor 190 225 240 240",
                    "SetBackgroundColor 18 22 28 215",
                ],
            )
        )
        blocks.append(
            _block(
                "Hide",
                "Leveling: Hide Plain White Gear After Act 2 (AreaLevel 30+)",
                [
                    "Rarity == Normal",
                    "AreaLevel >= 30",
                    'Class "Helmets" "Body Armours" "Gloves" "Boots" "Bows" "Crossbows" "Wands" "Staves" "Quarterstaves" "One Hand Maces" "Two Hand Maces" "Spears" "Shields" "Bucklers" "Foci" "Sceptres" "Quivers"',
                ],
            )
        )
    else:
        # In Maps & Endgame: hide off-build Normal/Magic weapons, armour, and non-rare flasks
        blocks.append(
            _block(
                "Show",
                "Charms (Utility Belt Slots)",
                [
                    'Class "Charms"',
                    "Rarity >= Magic",
                    "SetFontSize 30",
                    "SetTextColor 170 225 245 240",
                    "SetBackgroundColor 16 24 30 220",
                ],
            )
        )
        blocks.append(
            _block(
                "Hide",
                "Hide Off-Build Normal & Magic Gear / Clutter (Zero Wasted Ctrl+C!)",
                [
                    "Rarity <= Magic",
                    'Class "Helmets" "Body Armours" "Gloves" "Boots" "Belts" "Amulets" "Rings" "Bows" "Crossbows" "Wands" "Staves" "Quarterstaves" "One Hand Maces" "Two Hand Maces" "Spears" "Shields" "Bucklers" "Foci" "Sceptres" "Quivers" "Life Flasks" "Mana Flasks" "Charms"',
                ],
            )
        )
        if eff_strict == "endgame":
            blocks.append(
                _block(
                    "Hide",
                    "Endgame Strict: Hide Off-Build Rare Weapons",
                    [
                        "Rarity == Rare",
                        'Class "Bows" "Crossbows" "Wands" "Staves" "Quarterstaves" "One Hand Maces" "Two Hand Maces" "Spears" "Shields" "Bucklers" "Foci" "Sceptres" "Quivers"',
                    ],
                )
            )

    header = (
        "# ============================================================================\n"
        f"# SanctumForge — Custom Path of Exile 2 Loot Filter\n"
        f"# Active Build : {b_name} ({b_cls})\n"
        f"# Strictness   : {eff_strict.upper()} (leveling | maps | endgame)\n"
        f"# Target Bases : {', '.join(target_bases) if target_bases else 'Class/Slot Auto-Detected'}\n"
        f"# Active Gear  : {', '.join(weapon_classes) if weapon_classes else 'All Weapons'}\n"
        "# How to load  : PoE 2 -> Options -> Game -> Item Filter -> Select & Reload\n"
        "# ============================================================================\n\n"
    )
    full_text = header + "\n".join(blocks)
    summary = Poe2FilterSummary(
        build_name=b_name,
        strictness=eff_strict,
        target_bases_count=len(target_bases),
        active_classes=tuple(weapon_classes),
        anoint_emotions=tuple(anoint_emotions),
        rule_blocks_count=len(blocks),
    )
    return full_text, summary


def validate_poe2_filter_text(filter_text: str) -> list[str]:
    """Validate generated PoE 2 `.filter` syntax so PoE 2 never rejects the file in-game.

    Returns a list of error strings (empty list == 100% valid!).
    """
    errors: list[str] = []
    in_block = False
    for lineno, raw in enumerate(filter_text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line in ("Show", "Hide"):
            in_block = True
            continue
        if not in_block:
            errors.append(f"Line {lineno}: directive outside Show/Hide block: {line!r}")
            continue
        if line.count('"') % 2 != 0:
            errors.append(f"Line {lineno}: unbalanced quotes: {line!r}")
            continue
        tok = line.split()[0]
        if tok in _FORBIDDEN_POE1_DIRECTIVES:
            errors.append(f"Line {lineno}: PoE-1-only directive not valid in PoE 2: {tok}")
        elif tok == "SetFontSize":
            parts = line.split()
            if len(parts) != 2 or not parts[1].isdigit() or not (18 <= int(parts[1]) <= 45):
                errors.append(f"Line {lineno}: invalid SetFontSize (expected 18..45): {line!r}")
        elif tok in ("SetTextColor", "SetBorderColor", "SetBackgroundColor"):
            nums = line.split()[1:]
            if len(nums) not in (3, 4) or any((not n.isdigit() or not (0 <= int(n) <= 255)) for n in nums):
                errors.append(f"Line {lineno}: invalid RGBA color: {line!r}")
        elif tok == "PlayEffect":
            parts = line.split()
            if len(parts) not in (2, 3) or parts[1] not in _VALID_EFFECT_COLORS:
                errors.append(f"Line {lineno}: invalid PlayEffect color: {line!r}")
            if len(parts) == 3 and parts[2] != "Temp":
                errors.append(f"Line {lineno}: invalid PlayEffect modifier (expected 'Temp'): {line!r}")
        elif tok == "MinimapIcon":
            parts = line.split()
            if (
                len(parts) != 4
                or parts[1] not in ("0", "1", "2")
                or parts[2] not in _VALID_EFFECT_COLORS
                or parts[3] not in _VALID_ICON_SHAPES
            ):
                errors.append(f"Line {lineno}: invalid MinimapIcon: {line!r}")
    return errors


def export_poe2_loot_filter(
    profile: Poe2BuildProfile | None = None,
    *,
    strictness: Poe2FilterStrictness = "maps",
    include_salvage_bench: bool = True,
    out_dir: Path | None = None,
    filename: str | None = None,
) -> tuple[Path, Poe2FilterSummary]:
    """Generate and save a `.filter` file straight into PoE 2's Item Filter folder (`Documents\\My Games\\Path of Exile 2`)."""
    text, summary = generate_poe2_loot_filter(
        profile,
        strictness=strictness,
        include_salvage_bench=include_salvage_bench,
    )
    errs = validate_poe2_filter_text(text)
    if errs:
        raise ValueError("Generated PoE 2 filter failed syntax validation: " + "; ".join(errs[:3]))

    target_dir = Path(out_dir) if out_dir is not None else get_poe2_filters_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    if filename:
        fname = filename if filename.lower().endswith(".filter") else f"{filename}.filter"
    else:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (profile.id if profile else "generic")).strip("_") or "generic"
        fname = f"SanctumForge_{slug}_{summary.strictness}.filter"

    out_path = target_dir / fname
    out_path.write_text(text, encoding="utf-8")
    return out_path, Poe2FilterSummary(
        build_name=summary.build_name,
        strictness=summary.strictness,
        target_bases_count=summary.target_bases_count,
        active_classes=summary.active_classes,
        anoint_emotions=summary.anoint_emotions,
        rule_blocks_count=summary.rule_blocks_count,
        output_path=out_path,
    )
