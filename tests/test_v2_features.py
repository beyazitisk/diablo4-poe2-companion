from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from d4companion.builds import (
    BuildProfile,
    MercenarySpec,
    ParagonBoardSpec,
    ParagonBuildSpec,
    SkillAllocation,
    SkillBuildSpec,
    SlotRules,
    TalismanSpec,
    UniqueTarget,
    check_torment_caps,
    estimate_stats_from_ledger,
    evaluate_item,
    export_d4lf_yaml,
    export_filter_checklist,
    load_build_profile,
)
from d4companion.cli import main as cli_main
from d4companion.data import (
    DlcConfig,
    adapt_drop_source_for_dlc,
    analyze_build_dlc_gaps,
    explain_runeword,
    lookup_dlc_class,
    lookup_dlc_skill,
    lookup_dlc_unique,
)
from d4companion.i18n import tr, verdict_label
from d4companion.live import compute_helltide_status, fetch_world_event_status
from d4companion.models import Affix, Item, ItemStat
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings

ROOT = Path(__file__).resolve().parents[1]
BUILDS_DIR = ROOT / "builds"


def test_granular_dlc_config_and_no_dlc_alternatives_en_and_tr():
    base_cfg = DlcConfig(vessel_of_hatred=False, lord_of_hatred=False)
    voh_cfg = DlcConfig(vessel_of_hatred=True, lord_of_hatred=False)
    loh_cfg = DlcConfig(vessel_of_hatred=False, lord_of_hatred=True)

    assert not base_cfg.any_dlc
    assert voh_cfg.owns("voh") and not voh_cfg.owns("loh")
    assert loh_cfg.owns("loh") and not loh_cfg.owns("voh")

    # DLC class & skill swaps
    sb = lookup_dlc_class("Spiritborn", base_cfg, lang="tr")
    assert sb is not None and not sb.is_owned and "Rogue" in sb.alternative

    mt = lookup_dlc_skill("Mighty Throw", base_cfg, lang="tr")
    assert mt is not None and not mt.is_owned and "Upheaval" in mt.alternative

    mt_owned = lookup_dlc_skill("Mighty Throw", voh_cfg, lang="en")
    assert mt_owned is not None and mt_owned.is_owned

    # DLC Unique fallback
    shroud = lookup_dlc_unique("Shroud of False Death", base_cfg, lang="en")
    assert shroud is not None and not shroud.is_owned and "Aspect of Might" in shroud.alternative

    # Mythic crafting drop source rewrite for No-DLC
    rewritten = adapt_drop_source_for_dlc(
        "Mythic Unique — Duriel, Andariel (or Craft: 2 Sparks + Runes)", base_cfg, lang="tr"
    )
    assert "Blacksmith" in rewritten and "2 Resplendent Spark" in rewritten

    # Active VoH Runeword Ritual+Invocation decoder
    rw_expl = explain_runeword(["Bac", "Tec"], lang="en")
    assert rw_expl is not None and "Travel 5 meters" in rw_expl and "Earthquake" in rw_expl

    # Full Build DLC Audit covers Skills, Uniques, Runewords, Mercenary, Talisman, Farm, Buffing, Affix Mod, Trading
    synthetic = BuildProfile(
        id="test_dlc_build",
        name="DLC Heavy Build",
        class_name="Barbarian",
        slots={
            "chest": SlotRules(
                slot="chest",
                preferred_uniques=[UniqueTarget(name="Shroud of False Death")],
                recommended_gems=["Bac", "Tec"],
            )
        },
        skills=SkillBuildSpec(
            skill_bar=["Mighty Throw", "War Cry"],
            allocations=[SkillAllocation(name="Mighty Throw", cluster="Weapon Mastery", points=5)],
        ),
        mercenary=MercenarySpec(primary="Raheir", primary_skills=["Bastion"], reinforcement="Aldkin"),
        talisman=TalismanSpec(seal="Seal of the Diamond Mind", charms=["Hellfire Torch"], charm_sets=["Sescheron's Fury"]),
    )

    audit_nodlc = analyze_build_dlc_gaps(synthetic, base_cfg, lang="tr")
    assert audit_nodlc.missing_dlc_count >= 5
    sys_cats = {g.category for g in audit_nodlc.system_guides}
    assert {"farming", "buffing", "affix_mod", "trading"} <= sys_cats
    assert all(not g.is_owned for g in audit_nodlc.system_guides)

    audit_voh = analyze_build_dlc_gaps(synthetic, voh_cfg, lang="en")
    assert any(g.category == "runeword" and g.is_owned for g in audit_voh.build_specific)
    assert any(g.category == "buffing" and not g.is_owned and "Talisman" in g.title for g in audit_voh.build_specific)


def test_bilingual_tr_coach_and_lord_of_hatred_talisman_evaluator():
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    build.talisman = TalismanSpec(
        seal="Seal of the Diamond Mind",
        charms=["Hellfire Torch", "Proven Ruin"],
        charm_sets=["Berserker's Crucible"],
    )

    # Turkish Crafting Coach keeps English in-game NPC/Tab labels while coaching in Turkish!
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
        ],
    )
    ev_tr = evaluate_item(gloves, build, dlc_config=DlcConfig(), lang="tr")
    assert ev_tr.verdict == "ENCHANT"
    assert verdict_label(ev_tr.verdict, "tr") == "ENCHANT YAP"
    assert "Hedefe 1 stat kaldı" in ev_tr.headline
    assert any("Demirci (Blacksmith → Tempering)" in s.detail and "ÖNCE" in s.detail for s in ev_tr.crafting_plan)
    assert any("Büyücü (Occultist → Enchant Item)" in s.detail for s in ev_tr.crafting_plan)

    # Lord of Hatred Charm evaluation: IGNORE with No-DLC alternative when LoH=False, KEEP when LoH=True
    charm = Item(
        name="HELLFIRE TORCH",
        rarity="unique",
        slot="charm",
        item_type="Unique Charm",
        item_power=900,
    )
    ev_no_loh = evaluate_item(charm, build, dlc_config=DlcConfig(lord_of_hatred=False), lang="tr")
    assert ev_no_loh.verdict == "IGNORE"
    assert any("Paragon" in r for r in ev_no_loh.reasons)

    ev_loh = evaluate_item(charm, build, dlc_config=DlcConfig(lord_of_hatred=True), lang="en")
    assert ev_loh.verdict == "KEEP"
    assert ev_loh.unique_match == "Hellfire Torch"

    # Off-build Ancestral Unique gets Horadric Cube Unique Charm hint when LoH=True
    off_unique = Item(
        name="RAZORPLATE",
        rarity="unique",
        slot="helm",
        item_type="Unique Helm",
        item_power=800,
    )
    ev_cube = evaluate_item(off_unique, build, dlc_config=DlcConfig(lord_of_hatred=True), lang="en")
    assert ev_cube.verdict == "SALVAGE"
    assert any("Horadric Cube" in r for r in ev_cube.reasons)


def test_schema_v12_skills_paragon_and_progress_persistence(tmp_path: Path):
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    assert build.skills is not None
    assert len(build.skills.skill_bar) == 6
    assert len(build.skills.allocations) >= 10
    assert build.skills.class_mechanic.get("technique")
    assert build.paragon is not None
    assert len(build.paragon.boards) == 5
    assert len(build.paragon.glyph_priority) == 5
    assert build.mercenary is not None and build.mercenary.primary == "Raheir"

    # ProgressStore persistence (skills, boards, glyph Pit priority, setup checklist)
    pfile = tmp_path / "progress.json"
    store = ProgressStore(pfile)
    store.set_skill_checked(build.id, "Whirlwind", True)
    store.set_board_completed(build.id, 1, True)
    store.set_glyph_level(build.id, "Rumble", 15)
    store.set_setup_item_done("advanced_tooltips", True)

    reloaded = ProgressStore(pfile)
    assert "Whirlwind" in reloaded.get_checked_skills(build.id)
    assert 1 in reloaded.get_completed_boards(build.id)
    assert reloaded.get_glyph_level(build.id, "Rumble") == 15
    assert "advanced_tooltips" in reloaded.get_setup_checklist_done()

    # Next Pit glyph should skip Rumble (already 15) and recommend Wrath -> 15 first!
    nxt, advice = reloaded.next_glyph_to_level(build.id, build.paragon.glyph_priority)
    assert nxt == "Wrath" and "15" in advice

    # Push all 5 to 15 -> next recommendation switches to Level 46!
    for g in build.paragon.glyph_priority:
        reloaded.set_glyph_level(build.id, g, 15)
    nxt46, advice46 = reloaded.next_glyph_to_level(build.id, build.paragon.glyph_priority)
    assert nxt46 == "Rumble" and "46" in advice46

    # UserSettings persistence
    sfile = tmp_path / "settings.json"
    us = UserSettings(language="tr", vessel_of_hatred=False, lord_of_hatred=True, torment_tier=3)
    us.save(sfile)
    us2 = UserSettings.load(sfile)
    assert us2.language == "tr" and not us2.vessel_of_hatred and us2.lord_of_hatred and us2.torment_tier == 3


def test_torment_cap_checker_town_checklist_exporter_and_world_events(tmp_path: Path):
    # Torment Cap Checker
    rep_low = check_torment_caps(
        torment_tier=2,
        effective_armor=720,
        effective_resistances={"Fire": 70.0, "Cold": 45.0, "Lightning": 70.0, "Poison": 60.0, "Shadow": 70.0},
        already_penalized=True,
        lang="tr",
    )
    assert not rep_low.all_capped
    assert rep_low.armor_deficit == 280
    assert "Cold" in rep_low.resist_deficits and "Poison" in rep_low.resist_deficits
    assert any("Song of the Mountain" in r for r in rep_low.recommendations)

    rep_ok = check_torment_caps(
        torment_tier=4,
        effective_armor=1050,
        effective_resistances={"Fire": 70.0, "Cold": 70.0, "Lightning": 70.0, "Poison": 70.0, "Shadow": 70.0},
        already_penalized=True,
        lang="en",
    )
    assert rep_ok.all_capped

    # GearLedger stats estimation
    ledger = GearLedger(tmp_path / "gear.json")
    ledger.record_equipped(
        "b1",
        Item(
            name="CHEST",
            rarity="legendary",
            slot="chest",
            item_type="Legendary Chest Armor",
            is_equipped=True,
            stats=[ItemStat(kind="armor", raw_text="600 Armor", value=600.0)],
            affixes=[Affix("resistance_to_all_elements", "All Res", "+12% All Res", value=12.0, is_percent=True)],
        ),
    )
    est_a, est_r, cnt = estimate_stats_from_ledger("b1", ledger)
    assert cnt == 1 and est_a == 600 and est_r["Fire"] == 12.0

    # Smart Town Checklist aggregation
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    tc = TownChecklist()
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
        ],
    )
    tc.record_evaluation(evaluate_item(gloves, build))
    tc.record_evaluation(evaluate_item(Item("JUNK", "magic", "gloves", "Magic Gloves", 800), build))
    txt_tr = tc.format_text(lang="tr")
    assert "Blacksmith" in txt_tr and "Occultist" in txt_tr and "1 çöp" in txt_tr

    # Loot Filter Exporter (checklist & d4lf)
    chk = export_filter_checklist(build, DlcConfig(), lang="en")
    d4lf = export_d4lf_yaml(build, DlcConfig())
    assert "Loot Filter Checklist" in chk and "Affixes:" in d4lf

    # Deterministic Helltide clock (:20 -> active 35m left; :57 -> reset 3m until next)
    active1, rem1 = compute_helltide_status(datetime(2026, 12, 2, 12, 20, tzinfo=timezone.utc))
    assert active1 is True and rem1 == 35
    active2, rem2 = compute_helltide_status(datetime(2026, 12, 2, 12, 57, tzinfo=timezone.utc))
    assert active2 is False and rem2 == 3

    ev_st = fetch_world_event_status(allow_network=False)
    assert "Helltide" in ev_st.format_short("en") and "Helltide" in ev_st.format_short("tr")

    # CLI subcommands: dlc-guide, export-filter, events
    assert cli_main(["dlc-guide", "--build", str(BUILDS_DIR / "barbarian_earthquake_berserker.yaml"), "--lang", "tr"]) == 0
    out_filter = tmp_path / "filter.yaml"
    assert (
        cli_main(
            [
                "export-filter",
                "--build",
                str(BUILDS_DIR / "barbarian_earthquake_berserker.yaml"),
                "--format",
                "d4lf",
                "--output",
                str(out_filter),
            ]
        )
        == 0
    )
    assert out_filter.exists()
    assert cli_main(["events", "--offline", "--lang", "tr"]) == 0


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget rendering test")
def test_v2_overlay_widgets_render_cleanly(tmp_path: Path):
    from PySide6.QtWidgets import QApplication

    from d4companion.overlay.beginner_hub import BeginnerHubDialog
    from d4companion.overlay.overlay_window import OverlayCard
    from d4companion.overlay.paragon_helper import ParagonHelperWindow, rotate_grid_coord
    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow

    # Verify 90-degree clockwise grid rotation math (4x90 = identity)
    x0, y0 = rotate_grid_coord(10, 0)
    assert (x0, y0) == (10, 0)
    assert rotate_grid_coord(10, 90) == (20, 10)
    assert rotate_grid_coord(10, 180) == (10, 20)
    assert rotate_grid_coord(10, 270) == (0, 10)

    app = QApplication.instance() or QApplication([])
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    progress = ProgressStore(tmp_path / "p.json")
    ledger = GearLedger(tmp_path / "g.json")
    tc = TownChecklist()

    # Skill Tree Helper window snapshot
    sk_win = SkillTreeHelperWindow(progress=progress, dlc_config=DlcConfig(), lang="tr")
    sk_win.set_context(build, DlcConfig(), "tr")
    sk_win.show()
    app.processEvents()
    sk_png = tmp_path / "skill_helper.png"
    assert sk_win.grab().save(str(sk_png)) and sk_png.stat().st_size > 5000
    sk_win.hide()

    # Paragon Helper + 21x21 Mini-Map snapshot
    pg_win = ParagonHelperWindow(progress=progress, lang="tr")
    pg_win.set_context(build, "tr")
    pg_win.show()
    app.processEvents()
    pg_png = tmp_path / "paragon_helper.png"
    assert pg_win.grab().save(str(pg_png)) and pg_png.stat().st_size > 5000
    pg_win.hide()

    # Beginner Hub 6-tab dialog snapshot
    hub = BeginnerHubDialog(
        build=build,
        dlc_config=DlcConfig(),
        progress=progress,
        ledger=ledger,
        town_checklist=tc,
        lang="tr",
        initial_tab=1,
    )
    hub.show()
    app.processEvents()
    hub_png = tmp_path / "beginner_hub.png"
    assert hub.grab().save(str(hub_png)) and hub_png.stat().st_size > 5000
    hub.hide()

    # Turkish OverlayCard rendering check
    card = OverlayCard(hotkey_label="F2", lang="tr")
    ev = evaluate_item(
        Item(
            name="FIST STAR",
            rarity="rare",
            slot="gloves",
            item_type="Rare Gloves",
            item_power=850,
            affixes=[Affix("strength", "Strength", "+141 Strength", value=141.0)],
        ),
        build,
        lang="tr",
    )
    html_out = card.render_evaluation_html(ev, elapsed_ms=72.0)
    assert "ENCHANT YAP" in html_out or "PARÇALA" in html_out
    assert tr("build_target_for", "tr") in html_out
    assert "Eldiven" in html_out

    # Unified Control Center + Clean 6-group Tray Menu test
    from d4companion.overlay.app import CompanionController
    from d4companion.overlay.control_center import ControlCenterDialog

    cc = ControlCenterDialog(
        builds_dir=BUILDS_DIR,
        active_build=build,
        dlc_config=DlcConfig(),
        progress=progress,
        ledger=ledger,
        town_checklist=tc,
        lang="tr",
    )
    cc.show()
    app.processEvents()
    cc_png = tmp_path / "control_center.png"
    assert cc.grab().save(str(cc_png)) and cc_png.stat().st_size > 10000
    cc.hide()

    ctrl = CompanionController(
        app=app,
        builds_dir=BUILDS_DIR,
        initial_build_path=BUILDS_DIR / "barbarian_earthquake_berserker.yaml",
        lang="tr",
        ledger_path=tmp_path / "g.json",
        settings_path=tmp_path / "s.json",
    )
    # Clean 6-group tray menu (header x2 + sep + 5 actions/submenus + sep + quit = 10 actions max)
    assert len(ctrl._tray_menu.actions()) <= 11
    assert any("Kontrol Merkezini Aç" in a.text() for a in ctrl._tray_menu.actions())
    ctrl._event_timer.stop()
    ctrl._game_detect_timer.stop()
    ctrl.tray.hide()


def test_full_page_ctrl_a_paste_and_local_saved_html_import(tmp_path: Path):
    from d4companion.builds import import_build

    # Full-page Ctrl+A -> Ctrl+C paste with navigation noise + bare Gems/Runes
    noisy_page = """
    Mobalytics
    Sign In
    Tier List
    Builds
    Weapon
    Paragon
    Whirlwind Barbarian Guide
    Helm
    Tuskhelm of Joritz the Mighty
    Strength
    Cooldown Reduction
    Ruby
    Gloves
    Aspect of Fierce Winds
    Attack Speed
    Critical Strike Chance
    Maximum Life (Worldly Endurance - Defensive)
    Cookie Policy
    Privacy Policy
    """
    res = import_build(noisy_page, builds_dir=tmp_path)
    assert res.success and res.profile is not None
    # Empty nav 'Weapon' bucket must be pruned, real Helm & Gloves preserved!
    assert "helm" in res.profile.slots and "gloves" in res.profile.slots
    assert "one_handed_weapon" not in res.profile.slots
    assert "Ruby" in res.profile.slots["helm"].recommended_gems

    # Local saved HTML file (Ctrl+S from normal browser)
    saved_html = tmp_path / "mobalytics_saved.html"
    saved_html.write_text(
        """<html><head><title>Hammer Barbarian - Mobalytics</title></head>
        <body><nav>Sign In | Tier List | Weapon</nav>
        <main>
        <h3>Helm</h3><p>Harlequin Crest</p><p>Cooldown Reduction</p><p>Maximum Life</p>
        <h3>Pants</h3><p>Juggernaut's Aspect</p><p>Strength</p><p>Armor</p>
        </main><footer>Privacy Policy</footer></body></html>""",
        encoding="utf-8",
    )
    res_html = import_build(saved_html, builds_dir=tmp_path)
    assert res_html.success and res_html.source_kind == "html" and res_html.profile is not None
    assert "helm" in res_html.profile.slots and "pants" in res_html.profile.slots
    assert res_html.profile.slots["helm"].preferred_uniques[0].name == "Harlequin Crest"

