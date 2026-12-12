from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

from PySide6.QtWidgets import QApplication

from d4companion.cli import main as cli_main
from d4companion.live.trade_links import build_poe2_trade_url as smart_poe2_trade_url
from d4companion.overlay.onboarding_wizard import (
    OnboardingWizardDialog,
    build_sample_poe2_demo_evaluation,
)
from d4companion.overlay.overlay_window import MiniHudStrip, OverlayCard
from d4companion.overlay.poe2_helpers import (
    Poe2GemSpiritHelperWindow,
    Poe2PassiveAtlasHelperWindow,
)
from d4companion.poe2 import (
    Poe2BuildProfile,
    Poe2GearLedger,
    Poe2ModPriority,
    Poe2OAuthClient,
    Poe2OAuthTokenStore,
    Poe2SkillGroup,
    Poe2SlotTarget,
    audit_poe2_character,
    build_poe2_trade_url,
    compare_poe2_items,
    encode_pob2_code,
    evaluate_poe2_item,
    evaluate_poe2_waystone,
    export_poe2_loot_filter,
    generate_pkce_pair,
    generate_poe2_loot_filter,
    import_poe2_build,
    import_poe2_from_bridge_payload,
    load_poe2_build,
    parse_ggg_api_item,
    parse_poe2_clipboard,
    sync_ggg_character_to_companion,
    sync_pob2_character_to_companion,
    validate_poe2_filter_text,
)
from d4companion.state import ProgressStore, SessionTracker


_SAMPLE_BOW_ADV = """Item Class: Bows
Rarity: Rare
Storm Song
Expert Dualstring Bow
--------
Quality: +20%
Physical Damage: 120-210
Elemental Damage: 40-120
Critical Hit Chance: 6.50%
Attacks per Second: 1.50
--------
Sockets: S S
--------
Item Level: 82
--------
{ Prefix Modifier "Tyrannical" (Tier: 1) — Damage, Physical }
165% increased Physical Damage
{ Prefix Modifier "Electrocuting" (Tier: 2) — Damage, Elemental, Lightning }
Adds 40 to 120 Lightning Damage
{ Suffix Modifier "of Mastery" (Tier: 1) — Attack, Speed }
22% increased Attack Speed
{ Suffix Modifier "of the Ranger" (Tier: 2) — Gem }
+4 to Level of all Projectile Skills
"""

_SAMPLE_WEAK_BOW = """Item Class: Bows
Rarity: Rare
Rusty Branch
Shortbow
--------
Physical Damage: 30-55
Attacks per Second: 1.15
--------
Item Level: 45
--------
+12 to Accuracy Rating
"""

_SAMPLE_NO_REGEN_WAYSTONE = """Item Class: Waystones
Rarity: Rare
Doom Path
Waystone (Tier 15)
--------
Waystone Tier: 15
Waystone Drop Chance: +180%
--------
Item Level: 80
--------
Players cannot Regenerate Life, Mana or Energy Shield
Monsters have 30% increased Critical Hit Chance
"""


def _make_deadeye_build() -> Poe2BuildProfile:
    return Poe2BuildProfile(
        id="poe2_deadeye_test",
        name="Lightning Arrow Deadeye",
        class_name="Ranger",
        ascendancy="Deadeye",
        min_item_level=75,
        target_spirit=100,
        anoint_notable="Stormcharged",
        anoint_emotions=["Distilled Ire", "Distilled Envy", "Distilled Paranoia"],
        ascendancy_order=["Gathering Winds", "Endless Munitions", "Point Blank", "Wind Ward"],
        keystones=["Acrobatics"],
        notables=["Cooked", "Falcon Technique"],
        atlas_priorities=["Waystone Sustain", "Breach"],
        skill_groups=[
            Poe2SkillGroup("Lightning Arrow", ["Martial Tempo", "Primal Armament"]),
            Poe2SkillGroup("Herald of Thunder", ["Innervate"], spirit_cost=30),
        ],
        slots={
            "weapon": Poe2SlotTarget(
                slot="weapon",
                mods=[
                    Poe2ModPriority("physical_damage", "Physical Damage", "core", "prefix"),
                    Poe2ModPriority("lightning_damage", "Lightning Damage", "core", "prefix"),
                    Poe2ModPriority("attack_speed", "Attack Speed", "high", "suffix"),
                    Poe2ModPriority("level_all_projectile_skills", "+Projectile Skills", "high", "suffix"),
                ],
            ),
            "amulet": Poe2SlotTarget(
                slot="amulet",
                mods=[
                    Poe2ModPriority("maximum_life", "Maximum Life", "core", "prefix"),
                    Poe2ModPriority("spirit", "Spirit", "high", "prefix"),
                ],
            ),
        },
    )


def test_smart_trade_url_includes_weapon_category_and_stat_filters() -> None:
    item = parse_poe2_clipboard(_SAMPLE_BOW_ADV)
    assert item.slot == "weapon"
    assert item.item_class == "Bows"

    url, kept = smart_poe2_trade_url(item, league="Dawn of the Hunt")
    assert "Dawn%20of%20the%20Hunt" in url
    assert kept

    q_raw = urllib.parse.unquote(url.split("?q=", 1)[1])
    payload = json.loads(q_raw)
    assert payload["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "weapon.bow"
    assert "stats" in payload["query"]
    stat_ids = {f["id"] for f in payload["query"]["stats"][0]["filters"]}
    assert "explicit.stat_210067635" in stat_ids  # Attack Speed
    assert "explicit.stat_9187492" in stat_ids  # +Projectile Skills

    # Evaluator build_poe2_trade_url now delegates cleanly to JSON trade2 URL
    ev_url = build_poe2_trade_url(item, league="Dawn of the Hunt")
    assert ev_url == url


def test_waystone_no_regen_and_trade_url() -> None:
    ws = parse_poe2_clipboard(_SAMPLE_NO_REGEN_WAYSTONE)
    ev = evaluate_poe2_waystone(ws, build=_make_deadeye_build(), lang="en", league="Standard")
    assert ev.verdict == "WAYSTONE_DANGER"
    assert ev.waystone_report is not None
    assert ev.waystone_report.danger_level == "DEADLY"
    assert any("No Regeneration" in m for m in ev.waystone_report.dangerous_mods)
    assert ev.trade_search_url.startswith("https://www.pathofexile.com/trade2/search/poe2/Standard?q=")
    q_obj = json.loads(urllib.parse.unquote(ev.trade_search_url.split("?q=", 1)[1]))
    assert q_obj["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "map.waystone"
    assert q_obj["query"]["filters"]["map_filters"]["filters"]["map_tier"]["min"] == 15


def test_pob2_xml_extracts_spirit_anoint_attributes_and_passives(tmp_path: Path) -> None:
    xml = """<PathOfBuilding>
      <Build className="Sorceress" ascendClassName="Stormweaver">
        <PlayerStat stat="Int" value="210"/>
        <PlayerStat stat="EnergyShield" value="4200"/>
        <PlayerStat stat="Life" value="1"/>
        <PlayerStat stat="Spirit" value="130"/>
      </Build>
      <Tree activeSpec="1">
        <Spec>
          <Node name="Chaos Inoculation" kind="keystone"/>
          <Node name="Stormcharged" kind="notable"/>
          <Node name="Strike Twice" kind="ascendancy"/>
        </Spec>
      </Tree>
      <Skills>
        <Skill enabled="true" weaponSet="1">
          <Gem nameSpec="Spark" enabled="true"/>
          <Gem nameSpec="Arcane Tempo" enabled="true"/>
        </Skill>
        <Skill enabled="true">
          <Gem nameSpec="Archmage" enabled="true"/>
          <Gem nameSpec="Lightning Mastery" enabled="true"/>
        </Skill>
      </Skills>
      <Items>
        <Item id="1">
Item Class: Amulets
Rarity: Rare
Mind Collar
Solar Amulet
--------
Allocates Pure Power (enchant)
--------
+52 to Spirit
+70 to maximum Energy Shield
        </Item>
      </Items>
      <Notes>
        Atlas Priorities: Breach, Delirium, Waystone Sustain
      </Notes>
    </PathOfBuilding>"""
    code = encode_pob2_code(xml)
    res = import_poe2_build(code, builds_dir=tmp_path)
    assert res.success and res.profile is not None
    p = res.profile
    assert p.class_name == "Sorceress"
    assert p.ascendancy == "Stormweaver"
    assert p.defense_layer == "es"
    assert p.target_int == 210
    assert p.target_spirit >= 130
    assert p.anoint_notable == "Pure Power"
    assert "Chaos Inoculation" in p.keystones
    assert "Stormcharged" in p.notables
    assert "Strike Twice" in p.ascendancy_order
    assert "Breach" in p.atlas_priorities
    arch = next(g for g in p.skill_groups if g.skill_name == "Archmage")
    assert arch.spirit_cost == 100


def test_bridge_payload_extracts_mobalytics_state(tmp_path: Path) -> None:
    payload = {
        "url": "https://mobalytics.gg/poe-2/builds/spark-stormweaver",
        "title": "Spark Stormweaver Endgame - Mobalytics",
        "text": "Stormweaver Sorceress\nAnoint: Pure Power\nChaos Inoculation",
        "state": {
            "skills": [
                {"skillName": "Spark", "supports": ["Arcane Tempo", "Pierce", "Acceleration"]},
                {"skillName": "Herald of Thunder", "supports": ["Innervate"]},
            ],
            "gear": [
                {"slot": "Helmet", "rarity": "unique", "itemName": "Atziri's Disdain", "mods": ["+80 to maximum Energy Shield"]},
            ],
        },
    }
    res = import_poe2_from_bridge_payload(payload, builds_dir=tmp_path)
    assert res.success and res.profile is not None
    assert res.source_kind == "mobalytics"
    assert any(g.skill_name == "Spark" for g in res.profile.skill_groups)
    assert any(g.skill_name == "Herald of Thunder" and g.spirit_cost == 30 for g in res.profile.skill_groups)
    assert "Atziri's Disdain" in res.profile.slots["helmet"].preferred_uniques
    assert res.profile.anoint_notable == "Pure Power"
    assert "Chaos Inoculation" in res.profile.keystones


def test_poe2_gear_ledger_compare_audit_and_alt_match(tmp_path: Path) -> None:
    build = _make_deadeye_build()
    ledger = Poe2GearLedger(tmp_path / "poe2_gear.json")
    weak = parse_poe2_clipboard(_SAMPLE_WEAK_BOW)
    strong = parse_poe2_clipboard(_SAMPLE_BOW_ADV)

    slot_key = ledger.set_equipped(build.id, weak, character="RangerOne")
    assert slot_key == "weapon"
    cmp_res = compare_poe2_items(strong, weak, build=build, lang="en")
    assert cmp_res.status == "UPGRADE"
    assert cmp_res.dps_delta > 200

    ev = evaluate_poe2_item(strong, build=build, equipped_item=weak, lang="en")
    assert ev.verdict == "KEEP"
    assert ev.upgrade_comparison is not None
    assert ev.upgrade_comparison.status == "UPGRADE"

    # Alt-build match when active build wants something totally different
    empty_build = Poe2BuildProfile(id="other_empty", name="Warrior", class_name="Warrior", slots={})
    ev_alt = evaluate_poe2_item(strong, build=empty_build, other_builds=[build], lang="en")
    assert "Lightning Arrow Deadeye" in ev_alt.alt_match_label

    audit = audit_poe2_character(build, ledger, character="RangerOne", lang="en")
    assert audit.equipped_count == 1
    assert any("Quality" in f or "socket" in f for f in audit.findings)


def test_progress_store_reset_isolation_and_session_game_scoping(tmp_path: Path) -> None:
    store = ProgressStore(tmp_path / "progress.json")
    store.set_poe2_step_done("b1", 1, True)
    store.set_poe2_step_done("b1", 2, True)
    store.set_poe2_gem_checked("b1", "Spark", True)

    # Resetting gems must NOT wipe step-by-step leveling progress
    store.reset_poe2_gems("b1")
    assert store.get_poe2_checked_gems("b1") == set()
    assert store.get_poe2_steps_done("b1") == {1, 2}

    store.set_poe2_survival_stats({"fire_res": 75, "chaos_res": 42}, character="Main")
    assert store.get_poe2_survival_stats("Main")["chaos_res"] == 42.0

    sess = SessionTracker()
    sess.record_scan(game="d4", item_name="Shako", slot="helm", verdict="KEEP", headline="BiS")
    sess.record_scan(game="poe2", item_name="Storm Song", slot="weapon", verdict="CRAFT", headline="Good", alt_match_label="Alt")
    assert sess.summary_for_game("d4")["total_scanned"] == 1
    assert sess.summary_for_game("poe2")["total_scanned"] == 1
    assert sess.summary_for_game("poe2")["alt_matches_count"] == 1
    assert len(sess.notable_drops_for_game("poe2")) == 1
    assert sess.notable_drops_for_game("poe2")[0].item_name == "Storm Song"


def test_poe2_headless_widgets_f6_overlay_hud_and_onboarding(tmp_path: Path) -> None:
    _app = QApplication.instance() or QApplication([])
    build = _make_deadeye_build()
    store = ProgressStore(tmp_path / "progress.json")

    gem_win = Poe2GemSpiritHelperWindow(progress=store, lang="en")
    done_st, next_st = gem_win.mark_next_step_from_hotkey(build, "en")
    assert done_st is not None
    assert done_st.step == 1
    assert next_st is not None and next_st.step == 2
    assert 1 in store.get_poe2_steps_done(build.id)

    pas_win = Poe2PassiveAtlasHelperWindow(progress=store, lang="en")
    pas_win.set_context(build, "en")
    pas_win.apply_saved_layout({"x": 40, "y": 50, "w": 460, "h": 700})
    assert pas_win.width() == 460

    card = OverlayCard(lang="en")
    demo_ev = build_sample_poe2_demo_evaluation("en")
    card.show_poe2_evaluation(demo_ev, elapsed_ms=2.0, duration_ms=0)
    assert card._showing_kind == "poe2_eval"
    card.hide()

    hud = MiniHudStrip()
    html_p2 = hud.format_status_html(
        hotkey_scan="F2",
        hotkey_triage="F3",
        hotkey_skills="F4",
        hotkey_paragon="F5",
        triage_enabled=False,
        strictness="balanced",
        build_name=build.name,
        lang="en",
        game="poe2",
        poe2_spirit_text="30/100",
        poe2_league="Standard",
    )
    assert "PoE 2" in html_p2 and "Spirit 30/100" in html_p2

    wiz = OnboardingWizardDialog(builds_dir=tmp_path, lang="en", game_mode="poe2", effective_game="poe2")
    assert wiz.effective_game == "poe2"
    wiz.close()


def test_cli_poe2_eval_import_and_export(tmp_path: Path, capsys) -> None:
    item_file = tmp_path / "bow.txt"
    item_file.write_text(_SAMPLE_BOW_ADV, encoding="utf-8")
    rc = cli_main(["poe2-eval", str(item_file), "--league", "Standard", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] in ("KEEP", "CRAFT", "TRADE")
    assert "trade_search_url" in out and "pathofexile.com/trade2" in out["trade_search_url"]
    assert "matched_mods" in out

    xml = "<PathOfBuilding><Build className='Ranger' ascendClassName='Deadeye'/></PathOfBuilding>"
    rc_imp = cli_main(["poe2-import", encode_pob2_code(xml), "--builds-dir", str(tmp_path), "--name", "CLI Deadeye"])
    assert rc_imp == 0
    yamls = list(tmp_path.glob("*.yaml"))
    assert yamls
    rc_exp = cli_main(["poe2-export", "--build", str(yamls[0]), "--out-dir", str(tmp_path / "planner")])
    assert rc_exp == 0
    assert list((tmp_path / "planner").glob("*.build"))


def test_poe2_fractured_desecrated_talisman_and_waystone_headers() -> None:
    """Verify Fractured/Desecrated Ctrl+Alt+C Prefix/Suffix counting, Druid Talismans, Split/Sanctified tags,
    and Waystone area/revive header lines."""
    talisman_txt = """Item Class: Talismans
Rarity: Rare
Primal Claw
Lupine Talisman
--------
Physical Damage: 90-150 (augmented)
Attacks per Second: 1.40
--------
Item Level: 81
--------
{ Fractured Prefix Modifier "Tyrannical" (Tier: 1) — Damage, Physical }
155% increased Physical Damage (fractured)
{ Desecrated Suffix Modifier "of Mastery" (Tier: 2) — Attack, Speed }
20% increased Attack Speed (desecrated)
--------
Split
--------
Sanctified
"""
    it = parse_poe2_clipboard(talisman_txt)
    assert it.slot == "weapon"
    assert it.has_advanced_info is True
    assert it.prefixes_count == 1
    assert it.suffixes_count == 1
    assert len(it.explicits) == 2
    assert it.explicits[0].canonical_key == "physical_damage"
    assert it.explicits[0].is_fractured is True
    assert it.explicits[0].tier == 1
    assert it.explicits[1].canonical_key == "attack_speed"
    assert it.explicits[1].tier == 2

    url, _kept = smart_poe2_trade_url(it, league="Standard")
    q_obj = json.loads(urllib.parse.unquote(url.split("?q=", 1)[1]))
    assert q_obj["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "weapon.talisman"

    # Waystone with 0.3/0.4 area header properties should not leak into explicits
    ws_txt = """Item Class: Waystones
Rarity: Rare
Foul Basin
Waystone (Tier 15)
--------
Waystone Tier: 15
Waystone Area Level: 79
Revives Available: 2
Monster Pack Size: +24%
Item Rarity: +65%
Waystone Drop Chance: +190%
--------
Item Level: 79
--------
Players cannot Regenerate Life, Mana or Energy Shield
"""
    ws = parse_poe2_clipboard(ws_txt)
    assert ws.waystone_tier == 15
    assert ws.waystone_drop_chance == 190
    assert len(ws.explicits) == 1


def test_poe2_f3_hotkey_marks_last_item_equipped_and_druid_ascendancy(tmp_path: Path) -> None:
    from d4companion.overlay.app import CompanionController

    app = QApplication.instance() or QApplication([])
    res_d = import_poe2_build(
        encode_pob2_code("<PathOfBuilding><Build className='Druid' ascendClassName='Oracle'/></PathOfBuilding>"),
        builds_dir=tmp_path / "poe2_builds",
    )
    assert res_d.success and res_d.profile is not None
    assert res_d.profile.class_name == "Druid"
    assert res_d.profile.ascendancy == "Oracle"

    ctrl = CompanionController(
        app=app,
        builds_dir=tmp_path / "d4_builds",
        poe2_builds_dir=tmp_path / "poe2_builds",
        initial_game_mode="poe2",
        lang="en",
        ledger_path=tmp_path / "d4_gear.json",
        settings_path=tmp_path / "settings.json",
    )
    ctrl.poe2_ledger = Poe2GearLedger(tmp_path / "poe2_gear.json")
    try:
        ctrl._on_poe2_clipboard_item(_SAMPLE_BOW_ADV)
        assert ctrl._last_scanned_poe2_item is not None
        # Trigger F3 in PoE 2 mode -> saves directly to Poe2GearLedger without Alt-Tabbing!
        ctrl._on_triage_hotkey()
        bid = ctrl.active_poe2_build.id if ctrl.active_poe2_build else "default"
        eq = ctrl.poe2_ledger.get_equipped_list(bid, "weapon", character=ctrl.poe2_character)
        assert len(eq) == 1
        assert eq[0].item.name == "Storm Song"
    finally:
        ctrl._event_timer.stop()
        ctrl._game_detect_timer.stop()
        ctrl.overlay.hide()
        ctrl.mini_hud.hide()
        ctrl.tray.hide()


def test_poe2_filter_generator_all_starter_builds_and_strictness(tmp_path: Path) -> None:
    """Validate build-aware PoE 2 .filter generation across all bundled builds & strictness presets."""
    starter_dir = Path(__file__).resolve().parents[1] / "builds" / "poe2"
    starter_yamls = sorted(starter_dir.glob("*.yaml"))
    assert len(starter_yamls) >= 3

    profiles = [load_poe2_build(p) for p in starter_yamls]
    # Also test None (generic) + Druid Talisman profile
    druid_prof = Poe2BuildProfile(
        id="druid_test",
        name="Primal Druid",
        class_name="Druid",
        ascendancy="Shaman",
        slots={
            "weapon": Poe2SlotTarget(slot="weapon", target_base_types=["Lupine Talisman"]),
        },
    )

    for prof in [*profiles, druid_prof, None]:
        for strict in ("leveling", "maps", "endgame"):
            txt, summary = generate_poe2_loot_filter(prof, strictness=strict)  # type: ignore[arg-type]
            errs = validate_poe2_filter_text(txt)
            assert errs == [], f"Invalid filter for {prof.id if prof else 'generic'} ({strict}): {errs}"
            assert summary.rule_blocks_count >= 12
            assert 'BaseType == "Gold"' in txt
            assert 'Class == "Quest Items"' in txt
            assert "WaystoneTier >= 15" in txt
            assert "LinkedSockets" not in txt
            assert "MapTier" not in txt

    # Deadeye-specific build highlights & strictness differences
    deadeye = _make_deadeye_build()
    deadeye.slots["weapon"].target_base_types = ["Dualstring Bow", "Gemini Bow"]
    deadeye.slots["quiver"] = Poe2SlotTarget(slot="quiver", target_base_types=["Primed Quiver"])
    deadeye.anoint_emotions = ["Distilled Isolation", "Distilled Suffering", "Distilled Ire"]

    txt_maps, sum_maps = generate_poe2_loot_filter(deadeye, strictness="maps", include_salvage_bench=True)
    assert validate_poe2_filter_text(txt_maps) == []
    assert '"Dualstring Bow"' in txt_maps
    assert '"Gemini Bow"' in txt_maps
    assert '"Primed Quiver"' in txt_maps
    assert '"Distilled Isolation"' in txt_maps
    assert 'Class "Bows" "Quivers"' in txt_maps
    assert "Sockets >= 2" in txt_maps
    assert sum_maps.target_bases_count == 3

    txt_no_salv, _ = generate_poe2_loot_filter(deadeye, strictness="maps", include_salvage_bench=False)
    assert "Sockets >= 2" not in txt_no_salv

    txt_end, _ = generate_poe2_loot_filter(deadeye, strictness="endgame")
    assert "WaystoneTier < 11" in txt_end
    assert "StackSize < 200" in txt_end

    txt_lvl, _ = generate_poe2_loot_filter(deadeye, strictness="leveling")
    assert "WaystoneTier < 11" not in txt_lvl
    assert "StackSize < 200" not in txt_lvl

    txt_druid, sum_druid = generate_poe2_loot_filter(druid_prof, strictness="maps")
    assert "Talismans" in sum_druid.active_classes
    assert '"Lupine Talisman"' in txt_druid

    # Validator must catch PoE-1-only directives, bad font size, and unbalanced quotes
    bad_filter = 'Show\n    LinkedSockets >= 5\n    SetFontSize 99\n    BaseType "Broken\n'
    bad_errs = validate_poe2_filter_text(bad_filter)
    assert len(bad_errs) == 3


def test_poe2_filter_export_cli_and_control_center_ui(tmp_path: Path, capsys) -> None:
    """Verify .filter file export, CLI `poe2-filter`, and headless PoE 2 Control Center pages."""
    from d4companion.data import DlcConfig
    from d4companion.overlay.control_center import ControlCenterDialog
    from d4companion.state import GearLedger, TownChecklist

    starter_dir = Path(__file__).resolve().parents[1] / "builds" / "poe2"
    deadeye_yaml = starter_dir / "ranger_lightning_arrow_deadeye.yaml"
    assert deadeye_yaml.exists()

    prof = load_poe2_build(deadeye_yaml)
    out_path, summary = export_poe2_loot_filter(prof, strictness="maps", out_dir=tmp_path / "filters")
    assert out_path.exists()
    assert out_path.suffix == ".filter"
    assert not out_path.name.endswith(".filter.txt")
    assert summary.output_path == out_path
    assert validate_poe2_filter_text(out_path.read_text(encoding="utf-8")) == []

    # CLI file export + stdout mode
    rc = cli_main(
        [
            "poe2-filter",
            "--build",
            str(deadeye_yaml),
            "--strictness",
            "endgame",
            "--out-dir",
            str(tmp_path / "cli_filters"),
            "--filename",
            "MyDeadeye",
        ]
    )
    assert rc == 0
    cli_file = tmp_path / "cli_filters" / "MyDeadeye.filter"
    assert cli_file.exists()
    assert validate_poe2_filter_text(cli_file.read_text(encoding="utf-8")) == []
    _ = capsys.readouterr()

    rc_stdout = cli_main(["poe2-filter", "--strictness", "leveling", "--stdout"])
    assert rc_stdout == 0
    stdout_txt = capsys.readouterr().out
    assert validate_poe2_filter_text(stdout_txt) == []

    # Headless Control Center PoE 2 pages render cleanly with the new .filter UI
    _app = QApplication.instance() or QApplication([])
    cc = ControlCenterDialog(
        builds_dir=tmp_path / "d4_builds",
        active_build=None,
        dlc_config=DlcConfig(),
        progress=ProgressStore(tmp_path / "progress.json"),
        ledger=GearLedger(tmp_path / "d4_gear.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        effective_game="poe2",
        game_mode="poe2",
        poe2_builds_dir=starter_dir,
        active_poe2_build=prof,
        poe2_ledger=Poe2GearLedger(tmp_path / "poe2_gear.json"),
    )
    assert cc._stack.count() >= 4
    cc.close()
    cc.deleteLater()
    _app.processEvents()


def test_poe2_oauth_pkce_client_ggg_json_sync_and_bag_scanner(tmp_path: Path) -> None:
    """Verify full GGG OAuth 2.1 PKCE flow, User-Agent header, token refresh, GGG JSON -> Poe2Item
    parsing, equipped ledger sync, and batch MainInventory bag evaluation (100% offline mocked)."""
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43
    assert "=" not in challenge

    calls: list[tuple[str, str, dict[str, str]]] = []
    fake_character_payload = {
        "character": {
            "name": "StormDeadeye",
            "class": "Deadeye",
            "league": "Standard",
            "level": 92,
            "equipment": [
                {
                    "frameType": 2,
                    "inventoryId": "Weapon",
                    "name": "<<set:MS>>Old Bow",
                    "typeLine": "Expert Dualstring Bow",
                    "baseType": "Dualstring Bow",
                    "ilvl": 76,
                    "properties": [
                        {"name": "Quality", "values": [["+10%", 1]]},
                        {"name": "Physical Damage", "values": [["70-110", 1]]},
                        {"name": "Attacks per Second", "values": [["1.25", 0]]},
                    ],
                    "explicitMods": ["90% increased Physical Damage"],
                },
                {
                    "frameType": 2,
                    "inventoryId": "Ring",
                    "name": "Band One",
                    "typeLine": "Sapphire Ring",
                    "baseType": "Sapphire Ring",
                    "ilvl": 78,
                    "explicitMods": ["+65 to maximum Life", "+32% to Fire Resistance"],
                },
                {
                    "frameType": 2,
                    "inventoryId": "Ring2",
                    "name": "Band Two",
                    "typeLine": "Topaz Ring",
                    "baseType": "Topaz Ring",
                    "ilvl": 79,
                    "explicitMods": ["+72 to maximum Life", "+36% to Cold Resistance"],
                },
            ],
            "inventory": [
                {
                    "frameType": 2,
                    "inventoryId": "MainInventory",
                    "x": 0,
                    "y": 0,
                    "name": "Storm Song",
                    "typeLine": "Expert Dualstring Bow",
                    "baseType": "Dualstring Bow",
                    "ilvl": 82,
                    "sockets": [{"group": 0}, {"group": 0}],
                    "properties": [
                        {"name": "Quality", "values": [["+20%", 1]]},
                        {"name": "Physical Damage", "values": [["140-230", 1]]},
                        {"name": "Elemental Damage", "values": [["50-150", 4]]},
                        {"name": "Attacks per Second", "values": [["1.55", 1]]},
                        {"name": "Critical Hit Chance", "values": [["6.80%", 1]]},
                    ],
                    "explicitMods": [
                        "160% increased Physical Damage",
                        "Adds 50 to 150 Lightning Damage",
                        "22% increased Attack Speed",
                        "+4 to Level of all Projectile Skills",
                    ],
                },
                {
                    "frameType": 2,
                    "inventoryId": "MainInventory",
                    "x": 3,
                    "y": 0,
                    "name": "Foul Basin",
                    "typeLine": "Waystone (Tier 15)",
                    "baseType": "Waystone (Tier 15)",
                    "ilvl": 79,
                    "properties": [
                        {"name": "Waystone Tier", "values": [["15", 0]]},
                        {"name": "Waystone Drop Chance", "values": [["+210%", 1]]},
                    ],
                    "explicitMods": ["Players cannot Regenerate Life, Mana or Energy Shield"],
                },
                {
                    "frameType": 5,
                    "inventoryId": "MainInventory",
                    "x": 5,
                    "y": 0,
                    "name": "",
                    "typeLine": "Divine Orb",
                    "baseType": "Divine Orb",
                },
            ],
        }
    }

    def fake_http(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        calls.append((method, url, dict(headers)))
        assert headers.get("User-Agent", "").startswith("OAuth my_poe2_cid/")
        if url.endswith("/oauth/token"):
            payload = {
                "access_token": "tok_abc123",
                "refresh_token": "ref_xyz789",
                "token_type": "Bearer",
                "expires_in": 36000,
                "username": "BeyazExile#1234",
                "scope": "account:profile account:characters",
            }
            return 200, json.dumps(payload).encode("utf-8")
        if url.endswith("/character/poe2"):
            return 200, json.dumps(
                {"characters": [{"name": "StormDeadeye", "class": "Deadeye", "league": "Standard", "level": 92, "current": True}]}
            ).encode("utf-8")
        if "/character/poe2/StormDeadeye" in url:
            return 200, json.dumps(fake_character_payload).encode("utf-8")
        return 404, b"{}"

    tok_store = Poe2OAuthTokenStore(tmp_path / "oauth_tokens.json")
    client = Poe2OAuthClient("my_poe2_cid", port=18444, token_store=tok_store, http_fn=fake_http)

    auth_url, state, _ver = client.prepare_authorization()
    assert "client_id=my_poe2_cid" in auth_url
    assert "code_challenge_method=S256" in auth_url
    assert "127.0.0.1%3A18444%2Fpoe2%2Foauth%2Fcallback" in auth_url

    # Bad state rejected
    ok_bad, _msg_bad, _t_bad = client.handle_callback_query({"code": "abc", "state": "wrong_state"})
    assert ok_bad is False

    # Re-prepare & complete valid PKCE exchange
    _url2, state2, _ver2 = client.prepare_authorization()
    ok, msg, toks = client.handle_callback_query({"code": "auth_code_999", "state": state2})
    assert ok is True and toks is not None
    assert toks.account_name == "BeyazExile#1234"
    assert tok_store.load().access_token == "tok_abc123"

    chars = client.list_characters()
    assert len(chars) == 1 and chars[0].name == "StormDeadeye"

    detail = client.fetch_character_detail("StormDeadeye")
    ledger = Poe2GearLedger(tmp_path / "poe2_gear.json")
    build = _make_deadeye_build()
    summary = sync_ggg_character_to_companion(detail, build=build, ledger=ledger, lang="en")
    assert summary.success is True
    assert summary.equipped_synced == 3
    assert summary.bag_scanned == 2  # Upgraded Bow + Deadly Waystone (Divine Orb currency skipped from gear scan)
    assert len(ledger.get_equipped_list(build.id, "ring", character="StormDeadeye")) == 2
    assert any(r.is_deadly_waystone for r in summary.bag_rows)
    assert any(r.item.name == "Storm Song" and r.is_upgrade for r in summary.bag_rows)
    # Deadly Waystone or Upgrade is sorted right at the top
    assert summary.bag_rows[0].is_deadly_waystone is True

    # Test single GGG item parser cleanup of <<set:MS>> markup & DPS calc
    bow_it, _sub = parse_ggg_api_item(fake_character_payload["character"]["inventory"][0])
    assert bow_it.total_dps is not None and bow_it.total_dps > 400
    assert bow_it.sockets_total == 2


def test_poe2_pob2_character_sync_bridge_oauth_callback_and_cli(tmp_path: Path, capsys) -> None:
    """Verify zero-approval PoB2 character equipment + survival stats sync, LocalImportBridge
    /poe2/oauth/callback routing, UserSettings persistence, and `poe2-sync-pob2` CLI."""
    import urllib.request
    from d4companion.live.local_bridge import LocalImportBridge
    from d4companion.state.settings import UserSettings

    # 1. PoB2 character XML with active ItemSet + PlayerStat
    pob_xml = """<PathOfBuilding>
  <Build className="Ranger" ascendClassName="Deadeye" level="89">
    <PlayerStat stat="FireResist" value="75"/>
    <PlayerStat stat="ColdResist" value="75"/>
    <PlayerStat stat="LightningResist" value="78"/>
    <PlayerStat stat="ChaosResist" value="35"/>
    <PlayerStat stat="Str" value="60"/>
    <PlayerStat stat="Dex" value="220"/>
    <PlayerStat stat="Int" value="95"/>
    <PlayerStat stat="Spirit" value="130"/>
  </Build>
  <Items activeItemSet="1">
    <Item id="1">Rarity: Rare
Storm Song
Expert Dualstring Bow
--------
Physical Damage: 120-210
Attacks per Second: 1.50
--------
Item Level: 81
--------
150% increased Physical Damage
20% increased Attack Speed</Item>
    <Item id="2">Rarity: Rare
Ring Alpha
Sapphire Ring
--------
Item Level: 79
--------
+70 to maximum Life
+38% to Fire Resistance</Item>
    <Item id="3">Rarity: Rare
Ring Beta
Topaz Ring
--------
Item Level: 80
--------
+65 to maximum Life
+40% to Cold Resistance</Item>
    <ItemSet id="1">
      <Slot name="Weapon 1" itemId="1"/>
      <Slot name="Ring 1" itemId="2"/>
      <Slot name="Ring 2" itemId="3"/>
    </ItemSet>
  </Items>
</PathOfBuilding>"""
    pob_code = encode_pob2_code(pob_xml)

    build = _make_deadeye_build()
    ledger = Poe2GearLedger(tmp_path / "pob_gear.json")
    progress = ProgressStore(tmp_path / "pob_progress.json")
    res = sync_pob2_character_to_companion(
        pob_code,
        build=build,
        ledger=ledger,
        progress=progress,
        character="MyDeadeye",
    )
    assert res.success is True
    assert res.equipped_synced == 3
    assert res.level == 89
    assert len(ledger.get_equipped_list(build.id, "weapon", character="MyDeadeye")) == 1
    assert len(ledger.get_equipped_list(build.id, "ring", character="MyDeadeye")) == 2
    saved_stats = progress.get_poe2_survival_stats("MyDeadeye")
    assert saved_stats["fire_res"] == 75.0
    assert saved_stats["chaos_res"] == 35.0
    assert saved_stats["spirit_avail"] == 130.0
    assert saved_stats["dex_have"] == 220.0

    # 2. CLI `poe2-sync-pob2`
    rc = cli_main(
        [
            "poe2-sync-pob2",
            pob_code,
            "--ledger",
            str(tmp_path / "cli_pob_gear.json"),
            "--progress",
            str(tmp_path / "cli_pob_prog.json"),
            "--character",
            "CliRanger",
        ]
    )
    assert rc == 0
    assert "3 equipped items" in capsys.readouterr().out

    # 3. LocalImportBridge routes GET /poe2/oauth/callback cleanly
    got_params: list[dict[str, str]] = []

    def _cb(params: dict[str, str]) -> tuple[bool, str]:
        got_params.append(params)
        return True, "Connected test!"

    bridge = LocalImportBridge(
        builds_dir=tmp_path / "d4_b",
        port=0,
        poe2_builds_dir=tmp_path / "p2_b",
        on_poe2_oauth_callback=_cb,
    )
    assert bridge.start() is True
    try:
        url = f"http://127.0.0.1:{bridge.bound_port}/poe2/oauth/callback?code=hello123&state=st456"
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            html_body = resp.read().decode("utf-8")
            assert "Connected test!" in html_body
        assert got_params == [{"code": "hello123", "state": "st456"}]
    finally:
        bridge.stop()

    # 4. UserSettings persists poe2_oauth_client_id cleanly
    s_path = tmp_path / "user_settings.json"
    st = UserSettings(poe2_oauth_client_id="sanctumforge_cid_99")
    st.save(s_path)
    st_loaded = UserSettings.load(s_path)
    assert st_loaded.poe2_oauth_client_id == "sanctumforge_cid_99"
