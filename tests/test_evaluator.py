from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from d4companion.builds import BuildProfile, SlotRules, evaluate_item, load_build_profile
from d4companion.models import Affix, Aspect, Item
from d4companion.pipeline import TooltipScanner

ROOT = Path(__file__).resolve().parents[1]
BUILDS_DIR = ROOT / "builds"
TEST_IMAGES = ROOT / "test-images"


def test_load_both_barbarian_profiles():
    eq = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    ww = load_build_profile(BUILDS_DIR / "barbarian_whirlwind_bleed.yaml")
    assert eq.id == "barbarian_earthquake_berserker"
    assert eq.class_name == "Barbarian"
    assert "helm" in eq.slots and "gloves" in eq.slots
    assert ww.id == "barbarian_whirlwind_bleed"
    assert ww.min_item_power == 800


def test_unknown_slot_refuses_to_guess():
    build = BuildProfile(id="minimal", name="Minimal Build", class_name="Barbarian", slots={})
    item = Item(name="TEST RING", rarity="legendary", slot="ring", item_type="Legendary Ring", item_power=850)
    ev = evaluate_item(item, build)
    assert ev.verdict == "UNKNOWN"
    assert "ring" in ev.headline.lower()


def test_aspect_only_verdict_for_codex_extraction():
    eq = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    item = Item(
        name="BAD AFFIX MACE",
        rarity="legendary",
        slot="one_handed_weapon",
        item_type="Legendary Mace",
        item_power=850,
        affixes=[
            Affix("life_on_hit", "Life On Hit", "+200 Life On Hit", value=200.0),
            Affix("life_regeneration", "Life Regeneration", "+150 Life Regeneration", value=150.0),
            Affix("fire_resistance", "Fire Resistance", "+500 Fire Resistance", value=500.0),
        ],
        aspect=Aspect(
            text="Imprinted: Your skills that create Iron Shrapnel, Earthquakes, or Dust Devils deal 45% increased damage.",
            is_imprinted=True,
            values=[45.0],
        ),
    )
    ev = evaluate_item(item, eq)
    assert ev.verdict == "ASPECT"
    assert ev.aspect_match is not None
    assert "Earthquake" in ev.aspect_match


@pytest.fixture(scope="module")
def scanner():
    return TooltipScanner(engine="winrt")


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT OCR requires Windows")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize(
    "fname,expected_verdict",
    [
        ("item-01 (3).png", "KEEP"),      # Tuskhelm of Joritz the Mighty (target Unique)
        ("item-01 (13).png", "KEEP"),     # The Furnace (target Unique)
        ("item-01 (5).png", "KEEP"),      # Juggernaut's Archon Faulds (2 matches + target aspect)
        ("item-01 (11).png", "KEEP"),     # Serpent's Bite of Limitless Rage (4/4 + target aspect)
        ("item-01 (6).png", "KEEP"),      # Heavy Hitting Rootfist (3/4 + target aspect)
        ("item-01 (9).png", "KEEP"),      # Blood Clasp (Rare Gloves: Strength + RCR = 2/3)
        ("item-01 (1).png", "ENCHANT"),   # Fist Star (Rare Gloves: Strength only -> 1 away!)
        ("item-01 (8).png", "SALVAGE"),   # Magic Gloves (below rare)
        ("item-01 (12).png", "SALVAGE"),  # Magic Axe (below rare)
        ("item-01 (10).png", "IGNORE"),   # Flawless Diamond (Gem)
        ("item-01 (1).jpg", "SALVAGE"),   # Legacy Druid 2H Axe (IP 710 < 750)
    ],
)
def test_evaluate_all_real_items_against_earthquake_build(
    scanner: TooltipScanner, fname: str, expected_verdict: str
):
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    res = scanner.scan_file(TEST_IMAGES / fname, build=build)
    assert res.found and res.primary_evaluation is not None
    ev = res.primary_evaluation
    assert ev.verdict == expected_verdict, f"{fname}:\n{ev.format_summary()}"
    if expected_verdict == "ENCHANT":
        assert ev.reroll_suggestion is not None and "Reroll" in ev.reroll_suggestion
    # Verify JSON serialization
    assert json.loads(ev.to_json())["verdict"] == expected_verdict


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT OCR requires Windows")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize(
    "fname,expected_verdict",
    [
        ("item-01 (3).png", "SALVAGE"),   # Tuskhelm -> off-build Unique (WW wants Harlequin Crest)
        ("item-01 (13).png", "SALVAGE"),  # The Furnace -> off-build Unique (WW wants The Grandfather)
        ("item-01 (5).png", "ENCHANT"),   # Juggernaut Pants -> 2/4 matches, 1 away from 3 -> Enchant!
        ("item-01 (1).png", "SALVAGE"),   # Rare Gloves -> WW requires Legendary
    ],
)
def test_same_items_get_different_verdicts_in_whirlwind_build(
    scanner: TooltipScanner, fname: str, expected_verdict: str
):
    build = load_build_profile(BUILDS_DIR / "barbarian_whirlwind_bleed.yaml")
    res = scanner.scan_file(TEST_IMAGES / fname, build=build)
    assert res.found and res.primary_evaluation is not None
    ev = res.primary_evaluation
    assert ev.verdict == expected_verdict, f"{fname}:\n{ev.format_summary()}"
