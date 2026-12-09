from __future__ import annotations

import sys
from pathlib import Path

import cv2
import pytest

from d4companion.builds import (
    audit_character,
    compare_items,
    evaluate_item,
    import_build,
    load_build_profile,
)
from d4companion.builds.importer import _extract_from_html_or_next_data
from d4companion.cli import main as cli_main
from d4companion.data import lookup_aspect_source, lookup_unique_source
from d4companion.live import HoverIdleWatcher, compute_crop_fingerprint
from d4companion.models import Affix, Item
from d4companion.pipeline import TooltipScanner
from d4companion.state import GearLedger

ROOT = Path(__file__).resolve().parents[1]
BUILDS_DIR = ROOT / "builds"
TEST_IMAGES = ROOT / "test-images"


# --- Task 1: Drop Sources, Slot Suggestions & Crafting Coach ---


def test_drop_source_catalog_lookup():
    assert "Duriel" in lookup_unique_source("Tuskhelm of Joritz the Mighty")
    assert "Mythic" in lookup_unique_source("Harlequin Crest")
    assert "Grigoire" in lookup_unique_source("Ramaladni's Magnum Opus")
    assert "Mournfield" in lookup_aspect_source("Aspect of Berserk Ripping")
    assert "Pants" in lookup_aspect_source("Juggernaut's Aspect")
    assert "Rings" in lookup_aspect_source("Bold Chieftain's Aspect")
    assert lookup_unique_source("Custom Item", explicit_source="Custom Boss") == "Custom Boss"


def test_slot_recommendation_and_safe_crafting_order():
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")

    # Rare Gloves (1/3 core match -> ENCHANT, untouched tempers 1/1)
    gloves = Item(
        name="FIST STAR",
        rarity="rare",
        slot="gloves",
        item_type="Rare Gloves",
        item_power=850,
        tempers_current=1,
        tempers_max=1,
        affixes=[
            Affix("strength", "Strength", "+141 Strength", value=141.0),
            Affix("barrier_generation", "Barrier Generation", "+14% Barrier Generation", value=14.0, is_percent=True),
            Affix("fire_resistance", "Fire Resistance", "+2,130 Fire Resistance", value=2130.0),
        ],
    )
    ev = evaluate_item(gloves, build)
    assert ev.verdict == "ENCHANT"
    assert ev.slot_recommendation is not None
    assert "Strength" in ev.slot_recommendation.top_affixes
    assert len(ev.slot_recommendation.recommended_tempers) >= 1
    assert len(ev.slot_recommendation.target_aspects) >= 1
    assert ev.slot_recommendation.target_aspects[0]["source"]

    # Crafting Coach MUST put TEMPER before ENCHANT to avoid bricking after spending gold!
    actions = [s.action for s in ev.crafting_plan]
    assert actions[0] == "TEMPER"
    assert actions[1] == "ENCHANT"
    assert "IMPRINT" in actions
    assert actions[-1] == "MASTERWORK"

    # Verify explicit Town NPC + Shop Tab instructions in Crafting Coach
    by_action = {s.action: s.detail for s in ev.crafting_plan}
    assert "Blacksmith -> Tempering tab" in by_action["TEMPER"]
    assert "Occultist -> Enchant Item tab" in by_action["ENCHANT"]
    assert "Occultist -> Imprint Aspect tab" in by_action["IMPRINT"]
    assert "Blacksmith -> Masterworking tab" in by_action["MASTERWORK"]

    # Even a SALVAGE Magic item still returns the Build Target suggestion for that slot
    magic_gloves = Item(name="WEAK GLOVES", rarity="magic", slot="gloves", item_type="Magic Gloves", item_power=850)
    ev_salv = evaluate_item(magic_gloves, build)
    assert ev_salv.verdict == "SALVAGE"
    assert ev_salv.slot_recommendation is not None
    assert ev_salv.crafting_plan == []

    # Target Unique never suggests TEMPER or ENCHANT
    unique_helm = Item(
        name="TUSKHELM OF JORITZ THE MIGHTY",
        rarity="unique",
        slot="helm",
        item_type="Unique Helm",
        item_power=850,
        quality=2,
        quality_max=25,
    )
    ev_uniq = evaluate_item(unique_helm, build)
    assert ev_uniq.verdict == "KEEP"
    u_actions = [s.action for s in ev_uniq.crafting_plan]
    assert "TEMPER" not in u_actions
    assert "ENCHANT" not in u_actions
    assert "IMPRINT" not in u_actions
    assert "MASTERWORK" in u_actions


def test_no_dlc_rune_fallback_and_jeweler_socket_coach():
    from d4companion.data import is_dlc_rune, resolve_socket_recommendations

    assert is_dlc_rune("Igni")
    assert is_dlc_rune("Bac+Tec")
    assert is_dlc_rune("Cir")
    assert not is_dlc_rune("Ruby")
    assert not is_dlc_rune("Grand Emerald")

    # Base-game mode substitutes Runes by class & slot
    barb_gems, barb_note = resolve_socket_recommendations(["Igni", "Gar"], slot="helm", class_name="Barbarian", owns_dlc=False)
    assert barb_gems == ["Ruby (+Strength)"]
    assert barb_note is not None and "Vessel of Hatred" in barb_note

    sorc_gems, _ = resolve_socket_recommendations(["Cir", "Mot"], slot="chest", class_name="Sorcerer", owns_dlc=False)
    assert sorc_gems == ["Topaz (+Intelligence)"]

    ring_gems, _ = resolve_socket_recommendations(["Bac", "Tec"], slot="ring", class_name="Barbarian", owns_dlc=False)
    assert any("Diamond" in g for g in ring_gems)

    # Expansion DLC mode preserves original Runes untouched
    dlc_gems, dlc_note = resolve_socket_recommendations(["Igni", "Gar"], slot="helm", class_name="Barbarian", owns_dlc=True)
    assert dlc_gems == ["Igni", "Gar"]
    assert dlc_note is None

    # End-to-end evaluation against imported Whirlwind Barbarian Endgame (which uses Igni/Gar on Helm)
    ww_build = load_build_profile(BUILDS_DIR / "barbarian_whirlwind_barbarian_endgame.yaml")
    helm = Item(
        name="TUSKHELM OF JORITZ THE MIGHTY",
        rarity="unique",
        slot="helm",
        item_type="Unique Helm",
        item_power=800,
        sockets=[],
        affixes=[Affix("strength", "Strength", "+105 Strength", value=105.0)],
    )
    ev_base = evaluate_item(helm, ww_build, owns_dlc=False)
    assert ev_base.verdict == "KEEP"
    assert ev_base.slot_recommendation is not None
    assert ev_base.slot_recommendation.recommended_gems == ["Ruby (+Strength)"]
    assert ev_base.slot_recommendation.dlc_note is not None
    socket_steps = [s for s in ev_base.crafting_plan if s.action == "SOCKET"]
    assert len(socket_steps) == 1
    assert "Jeweler -> Add Sockets tab" in socket_steps[0].detail
    assert "Ruby (+Strength)" in socket_steps[0].detail

    ev_dlc = evaluate_item(helm, ww_build, owns_dlc=True)
    assert ev_dlc.slot_recommendation is not None
    assert ev_dlc.slot_recommendation.recommended_gems == ["Igni", "Gar"]
    assert ev_dlc.slot_recommendation.dlc_note is not None and "Runeword:" in ev_dlc.slot_recommendation.dlc_note
    socket_steps_dlc = [s for s in ev_dlc.crafting_plan if s.action == "SOCKET"]
    assert len(socket_steps_dlc) == 1
    assert "Igni, Gar" in socket_steps_dlc[0].detail


# --- Task 2: Equipped Gear Ledger & Upgrade Comparison ---


def test_gear_ledger_persistence_upgrade_and_duplicate_resist(tmp_path: Path):
    ledger_path = tmp_path / "character_gear.json"
    ledger = GearLedger(ledger_path)
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")

    eq_gloves = Item(
        name="OLD GLOVES",
        rarity="rare",
        slot="gloves",
        item_type="Rare Gloves",
        item_power=800,
        is_equipped=True,
        affixes=[
            Affix("strength", "Strength", "+110 Strength", value=110.0),
            Affix("poison_resistance", "Poison Resistance", "+1,800 Poison Resistance", value=1800.0),
            Affix("life_regeneration", "Life Regeneration", "+100 Life Regeneration", value=100.0),
        ],
    )
    eq_helm = Item(
        name="OLD HELM",
        rarity="legendary",
        slot="helm",
        item_type="Legendary Helm",
        item_power=850,
        is_equipped=True,
        affixes=[Affix("poison_resistance", "Poison Resistance", "+2,000 Poison Resistance", value=2000.0)],
    )
    eq_pants = Item(
        name="OLD PANTS",
        rarity="legendary",
        slot="pants",
        item_type="Legendary Pants",
        item_power=850,
        is_equipped=True,
        affixes=[Affix("poison_resistance", "Poison Resistance", "+2,200 Poison Resistance", value=2200.0)],
    )
    assert ledger.record_if_equipped(build.id, eq_gloves)
    assert ledger.record_if_equipped(build.id, eq_helm)
    assert ledger.record_if_equipped(build.id, eq_pants)

    # Reload from disk and verify full reconstruction
    reloaded = GearLedger(ledger_path)
    rec = reloaded.get_equipped(build.id, "gloves")
    assert rec is not None and rec.item.name == "OLD GLOVES"

    # Stronger candidate gloves -> UPGRADE + duplicate Poison Resistance note!
    better_gloves = Item(
        name="NEW GA GLOVES",
        rarity="legendary",
        slot="gloves",
        item_type="Legendary Gloves",
        item_power=850,
        is_equipped=False,
        affixes=[
            Affix("strength", "Strength", "+165 Strength", value=165.0, is_greater_affix=True),
            Affix("attack_speed", "Attack Speed", "+9.0% Attack Speed", value=9.0, is_percent=True),
            Affix("poison_resistance", "Poison Resistance", "+2,000 Poison Resistance", value=2000.0),
        ],
    )
    dup_notes = reloaded.find_duplicate_resistance_notes(build.id, better_gloves)
    assert len(dup_notes) == 1 and "Poison Resistance" in dup_notes[0]

    ev = evaluate_item(
        better_gloves,
        build,
        equipped_item=rec.item,
        equipped_scanned_at=rec.age_label(),
        duplicate_resist_notes=dup_notes,
    )
    assert ev.upgrade_comparison is not None
    assert ev.upgrade_comparison.status == "UPGRADE"
    assert any("Poison Resistance" in r for r in ev.reasons)


# --- Task 3: Build Progression Stages ---


def test_build_progression_stages_change_strictness():
    base = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    starter = base.with_stage("starter")
    endgame = base.with_stage("endgame")

    # Good non-GA Legendary Gloves (3/3 matches, IP 850)
    gloves = Item(
        name="SOLID GLOVES",
        rarity="legendary",
        slot="gloves",
        item_type="Legendary Gloves",
        item_power=850,
        affixes=[
            Affix("strength", "Strength", "+130 Strength", value=130.0),
            Affix("attack_speed", "Attack Speed", "+8.0% Attack Speed", value=8.0, is_percent=True),
            Affix("critical_strike_chance", "Critical Strike Chance", "+7.5% Critical Strike Chance", value=7.5, is_percent=True),
        ],
    )
    assert evaluate_item(gloves, starter).verdict == "KEEP"
    # Endgame requires >= 1 GA match -> rejects non-GA item with clear reason!
    ev_end = evaluate_item(gloves, endgame)
    assert ev_end.verdict == "SALVAGE"
    assert any("Greater Affix" in r for r in ev_end.reasons)

    # Same gloves WITH 1 Greater Affix passes Endgame!
    gloves.affixes[0].is_greater_affix = True
    assert evaluate_item(gloves, endgame).verdict == "KEEP"

    with pytest.raises(ValueError):
        base.with_stage("nonexistent_stage")


# --- Task 5: Build Importer ---


def test_build_importer_text_pipe_table_and_bot_protection(tmp_path: Path):
    pasted = """
    Build: Bash Overpower Barbarian
    Class: Barbarian

    Helm: Harlequin Crest
    Affixes: CDR, Max Life, Str
    Tempers: Maximum Life
    Gems: Ruby

    Gloves | Paingorger's Gauntlets | Attack Speed, CSC, Str | Bash Cleave
    Pants: Juggernaut's Aspect
    Affixes: Str, Max Life, Armor, Weird Custom Stat
    Tempers: Total Armor, Max Life
    """
    res = import_build(pasted, builds_dir=tmp_path)
    assert res.success and res.profile is not None and res.output_path is not None
    assert res.profile.class_name == "Barbarian"
    assert "helm" in res.profile.slots and "gloves" in res.profile.slots and "pants" in res.profile.slots
    assert res.profile.slots["helm"].preferred_uniques[0].name == "Harlequin Crest"
    assert "Mythic" in (res.profile.slots["helm"].preferred_uniques[0].source or "")
    assert res.profile.slots["gloves"].preferred_uniques[0].name == "Paingorger's Gauntlets"
    assert "Beast in the Ice" in (res.profile.slots["gloves"].preferred_uniques[0].source or "")
    assert res.profile.slots["pants"].preferred_aspects[0].name == "Juggernaut's Aspect"
    # Unrecognized affix generates a warning instead of silently failing
    assert any("Weird Custom Stat" in w for w in res.warnings)

    # Verify CLI import-build subcommand works cleanly from file
    txt_file = tmp_path / "guide.txt"
    txt_file.write_text(pasted, encoding="utf-8")
    rc = cli_main(["import-build", str(txt_file), "--builds-dir", str(tmp_path), "--name", "CLI Imported Bash"])
    assert rc == 0
    assert (tmp_path / "barbarian_cli_imported_bash.yaml").exists()

    # Bot/CAPTCHA HTML (English + localized Turkish Cloudflare) returns graceful error without attempting bypass
    data, _warns, err = _extract_from_html_or_next_data(
        "<html><title>Just a moment...</title><body>cf-browser-verification</body></html>",
        "https://example.com/build",
    )
    assert data is None and err is not None and "paste" in err.lower()

    data2, _w2, err2 = _extract_from_html_or_next_data(
        "<html><title>Bir dakika lütfen...</title><body>challenge-platform</body></html>",
        "https://mobalytics.gg/diablo-4/builds/barbarian/whirlwind",
    )
    assert data2 is None and err2 is not None and "paste" in err2.lower()


def test_colonless_browser_copy_paste_and_d4builds_dom(tmp_path: Path):
    from d4companion.builds.d4builds_importer import is_d4builds_url, parse_d4builds_dom
    from d4companion.builds.maxroll_importer import _strip_d4_markup, is_maxroll_url

    assert is_maxroll_url("https://maxroll.gg/d4/build-guides/whirlwind-barbarian-guide")
    assert is_maxroll_url("https://maxroll.gg/d4/planner/n42m2s0u")
    assert is_d4builds_url("https://d4builds.gg/builds/ball-lightning-sorcerer-endgame/")
    assert _strip_d4_markup("+[{value2}||] to {c_important}Whirlwind{/c}") == "to Whirlwind"

    # Raw Ctrl+C paste straight from Mobalytics/D4Builds (no colons, no 'Affixes:' labels)
    raw_paste = """
    Whirlwind Barbarian Guide
    Helm
    Tuskhelm of Joritz the Mighty
    Primary Core Stat
    Maximum Life
    Cooldown Reduction
    Gloves
    Aspect of Fierce Winds
    Strength
    Attack Speed
    Critical Strike Chance
    Maximum Life (Worldly Endurance - Defensive)
    """
    res = import_build(raw_paste, builds_dir=tmp_path)
    assert res.success and res.profile is not None
    assert "helm" in res.profile.slots and "gloves" in res.profile.slots
    assert res.profile.slots["helm"].preferred_uniques[0].name == "Tuskhelm of Joritz the Mighty"
    assert [a.key for a in res.profile.slots["helm"].affixes] == ["strength", "maximum_life", "cooldown_reduction"]
    assert res.profile.slots["gloves"].preferred_aspects[0].name == "Aspect of Fierce Winds"
    assert "Maximum Life" in res.profile.slots["gloves"].recommended_tempers

    # Mobalytics URL returns immediate clear copy-paste instruction without attempting Cloudflare bypass
    mob_res = import_build("https://mobalytics.gg/diablo-4/builds/barbarian/whirlwind", builds_dir=tmp_path)
    assert not mob_res.success and "Ctrl+C" in (mob_res.error or "")

    # Synthetic D4Builds DOM test
    sample_dom = """
    <html><head><title>Earthquake Barbarian Build Guide - Diablo 4 · D4 Builds</title></head><body>
    <div class="builder__gear__item left">
      <div class="builder__gems__item"><button class="builder__gem__icon"><img alt="Bac"></button></div>
      <div class="builder__gear__name builder__gear__name--unique">Tuskhelm of Joritz the Mighty</div>
      <div class="builder__gear__slot">Helm</div>
    </div>
    <div class="builder__stats__group Helm">
      <div class="builder__stats__slot">Helm</div>
      <div class="builder__stat">
        <button class="greater__affix__button greater__affix__button--filled"></button>
        <div class="dropdown__button__wrapper"><span>Primary Core Stat</span></div>
      </div>
      <div class="builder__stat">
        <div class="dropdown__button__wrapper"><span>Cooldown Reduction</span></div>
      </div>
      <div class="builder__stat">
        <div class="dropdown__button__wrapper"><img alt="Tempering Stat"><span>Maximum Life (Worldly Endurance - Defensive)</span></div>
      </div>
      <div class="builder__stat">
        <div class="dropdown__button__wrapper"><span>Aspect of Anger Management</span></div>
      </div>
    </div>
    </body></html>
    """
    d4_dict, warns, err = parse_d4builds_dom(sample_dom, url="https://d4builds.gg/builds/test/")
    assert err is None and d4_dict is not None
    assert warns == []
    assert d4_dict["class"] == "Barbarian"
    helm = d4_dict["slots"]["helm"]
    assert helm["preferred_uniques"][0]["name"] == "Tuskhelm of Joritz the Mighty"
    assert helm["preferred_aspects"][0]["name"] == "Aspect of Anger Management"
    assert helm["affixes"][0]["key"] == "strength" and helm["affixes"][0]["priority"] == "core"
    assert helm["recommended_tempers"] == ["Maximum Life"]
    assert helm["recommended_gems"] == ["Bac"]


# --- Task 6: Whole-Character Audit ---


def test_character_audit_finds_weakest_obol_slot_and_farm_sources(tmp_path: Path):
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    ledger = GearLedger(tmp_path / "gear.json")

    # Strong helm (BiS Unique) + weak gloves (1/3) + solid pants (2/3)
    ledger.record_equipped(
        build.id,
        Item(
            name="TUSKHELM OF JORITZ THE MIGHTY",
            rarity="unique",
            slot="helm",
            item_type="Unique Helm",
            item_power=850,
            is_equipped=True,
            affixes=[Affix("strength", "Strength", "+89 Strength", value=89.0)],
        ),
    )
    ledger.record_equipped(
        build.id,
        Item(
            name="WEAK GLOVES",
            rarity="rare",
            slot="gloves",
            item_type="Rare Gloves",
            item_power=850,
            is_equipped=True,
            tempers_current=1,
            tempers_max=1,
            affixes=[
                Affix("strength", "Strength", "+120 Strength", value=120.0),
                Affix("fire_resistance", "Fire Resistance", "+2000 Fire Resistance", value=2000.0),
                Affix("life_regeneration", "Life Regeneration", "+100 Life Regeneration", value=100.0),
            ],
        ),
    )
    ledger.record_equipped(
        build.id,
        Item(
            name="GOOD PANTS",
            rarity="legendary",
            slot="pants",
            item_type="Legendary Pants",
            item_power=850,
            is_equipped=True,
            affixes=[
                Affix("strength", "Strength", "+101 Strength", value=101.0),
                Affix("maximum_life", "Maximum Life", "+1257 Maximum Life", value=1257.0),
            ],
        ),
    )

    report = audit_character(build, ledger)
    assert report.scanned_slots == 3
    assert report.best_obol_slot == "gloves"
    assert len(report.farm_targets) >= 1
    assert len(report.crafting_alerts) >= 1
    txt = report.format_text()
    assert "Gloves" in txt and "Obol" in txt

    # Verify CLI audit subcommand exits 0
    rc = cli_main(["audit", "--build", str(BUILDS_DIR / "barbarian_earthquake_berserker.yaml"), "--ledger", str(tmp_path / "gear.json")])
    assert rc == 0


# --- Task 4 & Task 7: Live Compare View, Triage Fingerprint & Overlay Rendering ---


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT + PySide6 Windows integration test")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
def test_compare_view_end_to_end_and_triage_fingerprint(tmp_path: Path):
    bg = cv2.imread(str(TEST_IMAGES / "item-01 (2).png"))
    eq_sword = cv2.imread(str(TEST_IMAGES / "item-01 (11).png"))  # Equipped Legendary Sword
    cand_axe = cv2.imread(str(TEST_IMAGES / "item-01 (12).png"))  # Unequipped Magic Axe
    assert bg is not None and eq_sword is not None and cand_axe is not None

    # Fingerprint deduplication check (Task 7)
    assert compute_crop_fingerprint(eq_sword) == compute_crop_fingerprint(eq_sword.copy())
    assert compute_crop_fingerprint(eq_sword) != compute_crop_fingerprint(cand_axe)

    # HoverIdleWatcher start/stop sanity
    watcher = HoverIdleWatcher(on_idle_hover=lambda: None, idle_ms=500, poll_ms=50)
    watcher.start()
    assert watcher.running
    watcher.stop()
    assert not watcher.running

    # Compose realistic 1920x1080 Shift-Compare image (Equipped left, Candidate right)
    canvas = bg.copy()
    canvas[80 : 80 + eq_sword.shape[0], 390 : 390 + eq_sword.shape[1]] = eq_sword
    canvas[80 : 80 + cand_axe.shape[0], 795 : 795 + cand_axe.shape[1]] = cand_axe
    compare_img = tmp_path / "compare_view.png"
    cv2.imwrite(str(compare_img), canvas)

    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    ledger = GearLedger(tmp_path / "ledger.json")
    scanner = TooltipScanner(engine="winrt", build=build, ledger=ledger)
    res = scanner.scan_file(compare_img, mode="fullscreen")

    assert res.found
    assert res.is_compare_view
    assert len(res.items) == 2
    assert len(res.evaluations) == 2
    assert res.comparison is not None
    assert res.comparison.status == "DOWNGRADE"
    assert res.equipped_recorded
    assert ledger.get_equipped(build.id, "one_handed_weapon") is not None

    # Verify Compare View overlay snapshot renders cleanly
    from d4companion.overlay.app import main as overlay_main

    snap = tmp_path / "compare_overlay.png"
    rc = overlay_main(
        [
            "--preview",
            str(compare_img),
            "--build",
            str(BUILDS_DIR / "barbarian_earthquake_berserker.yaml"),
            "--snapshot",
            str(snap),
        ]
    )
    assert rc == 0 and snap.exists() and snap.stat().st_size > 2000
    snap_img = cv2.imread(str(snap))
    assert snap_img is not None and snap_img.shape[1] >= 400 and snap_img.shape[0] >= 180
