from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from rapidfuzz import fuzz

from d4companion.pipeline import TooltipScanner

ROOT = Path(__file__).resolve().parents[1]
TEST_IMAGES = ROOT / "test-images"
GT_PATH = ROOT / "tests" / "data" / "ground_truth.json"


# Structured expectations for all 11 real items in test-images/
EXPECTED_ITEMS = [
    {
        "file": "item-01 (1).png",
        "name": "FIST STAR",
        "rarity": "rare",
        "slot": "gloves",
        "item_power": 850,
        "armor": 638.0,
        "affixes": [
            ("strength", 141.0, False, False),
            ("barrier_generation", 14.0, True, False),
            ("fire_resistance", 2130.0, False, False),
        ],
        "has_aspect": False,
        "sockets": [],
        "tempers": (1, 1),
    },
    {
        "file": "item-01 (8).png",
        "name": "KEEN STRIDER'S HANDWRAPS OF CARNAGE",
        "rarity": "magic",
        "slot": "gloves",
        "item_power": 850,
        "armor": 638.0,
        "affixes": [
            ("life_on_hit", 245.0, False, False),
            ("attack_speed", 7.1, True, False),
        ],
        "has_aspect": False,
        "sockets": [],
    },
    {
        "file": "item-01 (9).png",
        "name": "BLOOD CLASP",
        "rarity": "rare",
        "slot": "gloves",
        "item_power": 850,
        "armor": 638.0,
        "affixes": [
            ("strength", 130.0, False, False),
            ("life_regeneration", 220.0, False, False),
            ("resource_cost_reduction", 5.8, True, False),
        ],
        "has_aspect": False,
        "sockets": [],
        "tempers": (1, 1),
    },
    {
        "file": "item-01 (10).png",
        "name": "FLAWLESS DIAMOND (2)",
        "rarity": "gem",
        "slot": "gem",
        "item_power": None,
        "affixes": [
            ("all_damage_multiplier", 16.0, True, True),
            ("all_stats", 13.0, False, False),
            ("resistance_to_all_elements", 125.0, False, False),
        ],
        "has_aspect": False,
        "sockets": [],
    },
    {
        "file": "item-01 (11).png",
        "name": "SERPENT'S BITE OF LIMITLESS RAGE",
        "rarity": "legendary",
        "slot": "one_handed_weapon",
        "item_power": 850,
        "dps": 1544.0,
        "is_equipped": True,
        "affixes": [
            ("weapon_damage", 125.0, False, False),
            ("strength", 130.0, False, False),
            ("maximum_life", 1560.0, False, False),
            ("all_damage_multiplier", 8.0, True, True),
        ],
        "has_aspect": True,
        "is_imprinted": True,
        "aspect_values": [0.17, 350.0, 4.0],
        "sockets": [],
        "tempers": (3, 3),
    },
    {
        "file": "item-01 (12).png",
        "name": "VIGOROUS STUDDED AXE",
        "rarity": "magic",
        "slot": "one_handed_weapon",
        "item_power": 850,
        "dps": 1406.0,
        "affixes": [
            ("maximum_life", 1701.0, False, False),
        ],
        "has_aspect": False,
        "sockets": [],
    },
    {
        "file": "item-01 (13).png",
        "name": "THE FURNACE",
        "rarity": "unique",
        "slot": "two_handed_weapon",
        "item_power": 850,
        "quality": 25,
        "dps": 3591.0,
        "is_equipped": True,
        "affixes": [
            ("weapon_damage", 238.0, False, False),
            ("strength", 348.0, False, False),
            ("all_damage_multiplier", 20.0, True, True),
            ("lucky_hit_deal_fire_damage", 3000.0, False, False),
        ],
        "has_aspect": True,
        "is_unique_power": True,
        "aspect_values": [155.0],
        "sockets": [
            ("physical_damage_multiplier", 22.0),
            ("physical_damage_multiplier", 20.0),
        ],
        "tempers": (1, 1),
    },
    {
        "file": "item-01 (1).jpg",
        "name": "SHOCKWAVE SERRATED CLEAVER",
        "rarity": "legendary",
        "slot": "two_handed_weapon",
        "item_power": 710,
        "item_power_bonus": 20,
        "upgrades": (4, 5),
        "dps": 1745.0,
        "affixes": [
            ("damage_to_healthy_enemies", 78.4, True, False),
            ("damage_to_close_enemies", 63.0, True, False),
            ("critical_strike_damage_with_earth_skills", 57.4, True, False),
            ("overpower_damage", 100.8, True, False),
        ],
        "has_aspect": True,
        "is_imprinted": True,
        "aspect_values": [120.0],
        "sockets": [],
    },
    {
        "file": "item-01 (3).png",
        "name": "TUSKHELM OF JORITZ THE MIGHTY",
        "rarity": "unique",
        "slot": "helm",
        "item_power": 850,
        "quality": 2,
        "armor": 1300.0,
        "is_equipped": True,
        "affixes": [
            ("strength", 89.0, False, False),
            ("maximum_life", 1112.0, False, False),
            ("lucky_hit_chance", 6.2, True, False),
            ("poison_resistance", 2105.0, False, False),
        ],
        "has_aspect": True,
        "is_unique_power": True,
        "aspect_values": [41.0, 6.0, 10.0],
        "sockets": [
            ("strength", 60.0),
            ("strength", 60.0),
        ],
    },
    {
        "file": "item-01 (5).png",
        "name": "JUGGERNAUT'S ARCHON FAULDS",
        "rarity": "legendary",
        "slot": "pants",
        "item_power": 850,
        "quality": 10,
        "armor": 1753.0,
        "is_equipped": True,
        "affixes": [
            ("strength", 101.0, False, False),
            ("maximum_life", 1257.0, False, False),
            ("potion_capacity", 1.0, False, False),
            ("poison_resistance", 2422.0, False, False),
        ],
        "has_aspect": True,
        "is_imprinted": True,
        "aspect_values": [121.0, 100.0],
        "sockets": [
            ("strength", 40.0),
            ("strength", 40.0),
        ],
        "tempers": (3, 3),
    },
    {
        "file": "item-01 (6).png",
        "name": "HEAVY HITTING ROOTFIST",
        "rarity": "legendary",
        "slot": "one_handed_weapon",
        "item_power": 850,
        "dps": 1494.0,
        "is_equipped": True,
        "affixes": [
            ("weapon_damage", 80.0, False, False),
            ("strength", 143.0, False, False),
            ("life_on_hit", 483.0, False, False),
            ("fire_damage_multiplier", 9.0, True, True),
        ],
        "has_aspect": True,
        "is_imprinted": True,
        "aspect_values": [41.0],
        "sockets": [],
    },
]


@pytest.fixture(scope="module")
def winrt_scanner():
    return TooltipScanner(engine="winrt")


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT OCR requires Windows")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize("exp", EXPECTED_ITEMS, ids=lambda e: e["file"])
def test_parse_all_real_items_with_winrt(winrt_scanner: TooltipScanner, exp: dict):
    res = winrt_scanner.scan_file(TEST_IMAGES / exp["file"])
    assert res.found and res.primary is not None, f"Scan failed for {exp['file']}: {res.error}"
    item = res.primary

    # Name (allow tiny Exocet stylized-O tolerance, e.g. >= 88%)
    assert fuzz.ratio(exp["name"], item.name) >= 88.0, f"Name mismatch: got {item.name!r}, expected {exp['name']!r}"
    assert item.rarity == exp["rarity"], f"Rarity mismatch: got {item.rarity}, expected {exp['rarity']}"
    assert item.slot == exp["slot"], f"Slot mismatch: got {item.slot}, expected {exp['slot']}"
    assert item.item_power == exp["item_power"]

    if "item_power_bonus" in exp:
        assert item.item_power_bonus == exp["item_power_bonus"]
    if "quality" in exp:
        assert item.quality == exp["quality"]
    if "upgrades" in exp:
        assert (item.upgrades_current, item.upgrades_max) == exp["upgrades"]
    if "tempers" in exp:
        assert (item.tempers_current, item.tempers_max) == exp["tempers"]
    if "is_equipped" in exp:
        assert item.is_equipped == exp["is_equipped"]

    if "armor" in exp:
        armor_stats = [s for s in item.stats if s.kind == "armor"]
        assert armor_stats and armor_stats[0].value == pytest.approx(exp["armor"])
    if "dps" in exp:
        dps_stats = [s for s in item.stats if s.kind == "dps"]
        assert dps_stats and dps_stats[0].value == pytest.approx(exp["dps"])

    # Affixes: exact count, canonical names, values, percent, multiplicative flags
    got_affixes = [
        (a.canonical_name, a.value, a.is_percent, a.is_multiplicative) for a in item.affixes
    ]
    assert got_affixes == exp["affixes"], f"Affixes mismatch for {exp['file']}:\n  got: {got_affixes}\n  exp: {exp['affixes']}"

    # Aspect / Unique power
    if exp["has_aspect"]:
        assert item.aspect is not None, f"Expected aspect on {exp['file']}"
        if "is_imprinted" in exp:
            assert item.aspect.is_imprinted == exp["is_imprinted"]
        if "is_unique_power" in exp:
            assert item.aspect.is_unique_power == exp["is_unique_power"]
        for v in exp["aspect_values"]:
            assert v in item.aspect.values, f"Missing aspect value {v} in {item.aspect.values} ({item.aspect.text!r})"
    else:
        assert item.aspect is None, f"Unexpected aspect on {exp['file']}: {item.aspect}"

    # Sockets
    got_sockets = [(s.canonical_name, s.value) for s in item.sockets]
    assert got_sockets == exp["sockets"], f"Sockets mismatch for {exp['file']}: got {got_sockets}, exp {exp['sockets']}"

    # JSON serialization round-trip
    parsed_json = json.loads(item.to_json())
    assert parsed_json["schema_version"] == "1.0"
    assert len(parsed_json["raw_ocr_lines"]) > 0


def test_unique_winrt_quirks_bullets_wrapped_multipliers_lucky_hit_power_and_properties_lost():
    """Regression suite built directly from real WinRT Unique debug captures (SOJ, In-Geom, Cowl, Revenant Bow)."""
    from d4companion.ocr.base import BBox, OcrLine, OcrResult
    from d4companion.ocr.winrt_backend import _needs_dropped_word_retry
    from d4companion.parsing.tooltip_parser import parse_tooltip

    def _ocr(lines_txt: list[str]) -> OcrResult:
        return OcrResult(
            lines=[
                OcrLine(text=t, raw_text=t, confidence=1.0, bbox=BBox(40.0, 20.0 + i * 24.0, 360.0, 40.0 + i * 24.0))
                for i, t in enumerate(lines_txt)
            ],
            engine="winrt",
            elapsed_ms=20.0,
            language="tr",
        )

    # 1. Stone of Jordan: garbled diamond bullet "'Q +92", glued "MaximumLife", "toA11 Skilis", socket after Unique power
    soj = parse_tooltip(
        _ocr(
            [
                "EQUIPPED",
                "STONE OF JORDAN",
                "Unique Ring",
                "850 item Power",
                "118 All Resist",
                "'Q +92 Dexterity +[83 - 99]",
                "• +1,104 MaximumLife [1,016-1,225]",
                "• x13% Vulnerable Damage Multiplier",
                "[8 - 14]%",
                "• +2 toA11 Skilis [1-2]",
                "+ Your Resistances are each equal to",
                "your highest, and you deal 19%[x] [15 - 25]% more damage of that Element.",
                "+450 Lightning Resistance",
                "Requires Level 70",
            ]
        ),
        rarity_hint="unique",
    )
    assert soj.name == "STONE OF JORDAN"
    assert [a.canonical_name for a in soj.affixes] == [
        "resistance_to_all_elements",
        "dexterity",
        "maximum_life",
        "vulnerable_damage",
        "to_all_skills",
    ]
    assert soj.aspect is not None and soj.aspect.is_unique_power is True
    assert soj.aspect.text.startswith("Your Resistances")
    assert [(s.canonical_name, s.value) for s in soj.sockets] == [("lightning_resistance", 450.0)]

    # 2. In-Geom: wrapped "Multiplier [13 - (+2196)", stylized crossed-O name "IN-GEem", comparison "Properties lost when equipped:"
    ingeom = parse_tooltip(
        _ocr(
            [
                "IN-GEem",
                "Ancestral Unique Sword",
                "900 item Power",
                "1,837 Damage Per Second (+338)",
                "[1,356 - 1,984] Damage per Hit",
                "1.10 Attacks per Second (Fast)",
                "• +100 Weapon Damage [94-157] (+16)",
                "• x21% Critical Strike Damage",
                "Multiplier [13 - (+2196)",
                "x8% Shadow Damage Multiplier [7 -",
                "• 5.0% Cooldown Reduction [5.0 -",
                "(+5.096)",
                "+ Defeating an Elite pack reduces your",
                "Skili Cooldowns by 8 [8 - 10] seconds",
                "for 15 seconds.",
                "Empty Socket",
                "Properties lost when equipped:",
                "• x9% Cold Damage Multiplier",
                "• +463 Life on Kili",
            ]
        ),
        rarity_hint="unique",
    )
    assert ingeom.name == "IN-GEOM"
    assert [a.canonical_name for a in ingeom.affixes] == [
        "weapon_damage",
        "critical_strike_damage",
        "shadow_damage_multiplier",
        "cooldown_reduction",
    ]
    assert ingeom.sockets == []
    assert ingeom.aspect is not None and "Defeating an Elite pack" in ingeom.aspect.text

    # 3. Cowl of the Nameless: Unique Power starting with "Lucky Hit: Imbued Skills have up to a 40% chance..."
    cowl = parse_tooltip(
        _ocr(
            [
                "EQUIPPED",
                "COWL OF THE",
                "NAmELESS",
                "Unique Helm",
                "850 item Power",
                "1,275 Armor",
                "+90 Dexterity +[83 - 99]",
                "+1,040 Maximum Life [1,016 - 1,225]",
                "+15.0% Fortify Generation [10.0 -",
                "+1 to Imbuement Skilis [1 - 2]",
                "Lucky Hit: Imbued Skilis have up to a",
                "40% chance to trigger a large",
                "explosion, dealing 75% of the damage",
                "Requires Level 70",
            ]
        ),
        rarity_hint="unique",
    )
    assert cowl.name == "COWL OF THE NAMELESS"
    assert [a.canonical_name for a in cowl.affixes] == [
        "dexterity",
        "maximum_life",
        "fortify_generation",
        "to_imbuement_skills",
    ]
    assert cowl.aspect is not None and cowl.aspect.text.startswith("Lucky Hit: Imbued Skills")

    # 4. WinRT dropped-word retry detector triggers ONLY on truncated affix lines, never deltas/ranges/border digits
    def _mk(txt: str) -> OcrLine:
        return OcrLine(text=txt, raw_text=txt, confidence=1.0, bbox=BBox(30.0, 200.0, 220.0, 224.0))

    assert _needs_dropped_word_retry(_mk("• +174 [153-255]"), 400) is True
    assert _needs_dropped_word_retry(_mk("• +87 +[83 - 99]"), 400) is True
    assert _needs_dropped_word_retry(_mk("+1,591"), 400) is True
    assert _needs_dropped_word_retry(_mk("+90 Dexterity +[83 - 99]"), 400) is False
    assert _needs_dropped_word_retry(_mk("(+5.096)"), 400) is False
    assert _needs_dropped_word_retry(_mk("[30 -"), 400) is False
    assert _needs_dropped_word_retry(_mk("3"), 400) is False
