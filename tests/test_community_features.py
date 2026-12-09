from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

from PySide6.QtWidgets import QApplication

from d4companion.builds import (
    AffixPriority,
    BuildProfile,
    SkillAllocation,
    SkillBuildSpec,
    SlotRules,
    UniqueTarget,
    evaluate_combat_breakpoints,
    evaluate_item,
    evaluate_nightmare_sigil,
    horadric_guard_notes,
    is_nightmare_sigil,
    lookup_meta_unique_match,
)
from d4companion.data import DlcConfig, calculate_boss_runs
from d4companion.live import (
    build_d4_trade_url,
    build_poe2_trade_url,
    format_d4_trade_summary,
)
from d4companion.models import Affix, Item
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
from d4companion.parsing import CharacterStatsSnapshot, infer_slot
from d4companion.poe2.models import Poe2Item, Poe2Mod
from d4companion.state import GearLedger, ProgressStore, SessionTracker, TownChecklist


def _ensure_qt() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def _make_sample_builds() -> tuple[BuildProfile, BuildProfile]:
    rogue = BuildProfile(
        id="rogue_dok",
        name="Dance of Knives Rogue",
        class_name="Rogue",
        min_item_power=750,
        slots={
            "helm": SlotRules(
                slot="helm",
                min_rarity="legendary",
                min_matches_keep=2,
                preferred_uniques=[UniqueTarget(name="Cowl of the Nameless")],
                affixes=[
                    AffixPriority(key="dexterity", priority="core"),
                    AffixPriority(key="cooldown_reduction", priority="core"),
                    AffixPriority(key="maximum_life", priority="high"),
                ],
            ),
            "ring": SlotRules(
                slot="ring",
                min_rarity="legendary",
                min_matches_keep=2,
                affixes=[
                    AffixPriority(key="dexterity", priority="core"),
                    AffixPriority(key="critical_strike_chance", priority="core"),
                    AffixPriority(key="attack_speed", priority="high"),
                ],
            ),
        },
        skills=SkillBuildSpec(
            skill_bar=["Puncture", "Dance of Knives", "Shadow Imbuement", "Dash", "Dark Shroud", "Shadow Clone"],
            allocations=[
                SkillAllocation(name="Puncture", points=1, max_points=5, cluster="Basic", kind="active"),
                SkillAllocation(name="Dance of Knives", points=5, max_points=5, cluster="Agility", kind="active"),
                SkillAllocation(name="Shadow Imbuement", points=1, max_points=5, cluster="Imbuement", kind="active"),
                SkillAllocation(name="Dash", points=1, max_points=5, cluster="Agility", kind="active"),
            ],
        ),
    )
    barb = BuildProfile(
        id="barb_ww",
        name="Whirlwind Barbarian",
        class_name="Barbarian",
        min_item_power=750,
        slots={
            "helm": SlotRules(
                slot="helm",
                min_rarity="legendary",
                min_matches_keep=2,
                preferred_uniques=[UniqueTarget(name="Harlequin Crest")],
                affixes=[
                    AffixPriority(key="strength", priority="core"),
                    AffixPriority(key="maximum_life", priority="core"),
                    AffixPriority(key="cooldown_reduction", priority="high"),
                ],
            ),
            "ring": SlotRules(
                slot="ring",
                min_rarity="legendary",
                min_matches_keep=2,
                affixes=[
                    AffixPriority(key="strength", priority="core"),
                    AffixPriority(key="critical_strike_chance", priority="core"),
                    AffixPriority(key="maximum_life", priority="high"),
                ],
            ),
        },
    )
    return rogue, barb


# ---------------------------------------------------------------------------
# Feature 1: Multi-Build & Season 16 Meta Alt Drop Matcher
# ---------------------------------------------------------------------------
def test_alt_build_matcher_and_meta_unique_alert() -> None:
    rogue, barb = _make_sample_builds()

    # Off-build Legendary Ring for Rogue (0 matches -> SALVAGE), but BiS KEEP for saved Barbarian alt
    barb_ring = Item(
        name="IRONBAND OF FURY",
        item_type="Ancestral Legendary Ring",
        rarity="legendary",
        slot="ring",
        item_power=800,
        affixes=[
            Affix(raw_text="+140 Strength", canonical_name="strength", display_name="Strength", value=140.0),
            Affix(raw_text="+900 Maximum Life", canonical_name="maximum_life", display_name="Maximum Life", value=900.0),
            Affix(raw_text="+4 Fury per Second", canonical_name="fury_per_second", display_name="Fury per Second", value=4.0),
        ],
    )
    ev = evaluate_item(barb_ring, rogue, other_builds=[barb], lang="en")
    assert ev.verdict == "SALVAGE"
    assert len(ev.alt_build_matches) >= 1
    assert ev.alt_build_matches[0].build_id == "barb_ww"
    assert ev.alt_build_matches[0].verdict == "KEEP"

    # Season 16 Meta Mythic Unique not in active build (even without other_builds!)
    shako = Item(
        name="HARLEQUIN CREST",
        item_type="Mythic Unique Helm",
        rarity="mythic",
        slot="helm",
        item_power=800,
    )
    meta = lookup_meta_unique_match(shako, lang="tr")
    assert meta is not None
    assert meta.is_meta_ref is True
    assert "Harlequin Crest" in meta.build_name

    ev_shako = evaluate_item(shako, rogue, other_builds=[], lang="en")
    assert ev_shako.verdict == "KEEP"  # Mythic Uniques are never suggested for SALVAGE!
    assert any(m.is_meta_ref and "Harlequin Crest" in m.build_name for m in ev_shako.alt_build_matches)


# ---------------------------------------------------------------------------
# Feature 2: Nightmare Sigil Evaluator + Horadric Cube / Talisman Trap Guard
# ---------------------------------------------------------------------------
def test_nightmare_sigil_evaluator_and_horadric_guard() -> None:
    rogue, _ = _make_sample_builds()
    assert infer_slot("Nightmare Sigil") == "nightmare_sigil"

    good_sigil = Item(
        name="HOARFROST DEMISE",
        item_type="Nightmare Sigil",
        rarity="rare",
        slot="nightmare_sigil",
        raw_ocr_lines=[
            "HOARFROST DEMISE",
            "Nightmare Sigil",
            "Dungeon Affixes",
            "Treasure Breach",
            "Horadric Strongroom",
        ],
    )
    assert is_nightmare_sigil(good_sigil) is True
    ev_good = evaluate_item(good_sigil, rogue, lang="en")
    assert ev_good.verdict == "KEEP"
    assert any("Treasure Breach" in r for r in ev_good.reasons)
    assert any("Hoarfrost Demise" in r for r in ev_good.reasons)

    bad_sigil = Item(
        name="SLOW CRYPT",
        item_type="Nightmare Sigil",
        rarity="rare",
        slot="nightmare_sigil",
        raw_ocr_lines=[
            "SLOW CRYPT",
            "Nightmare Sigil",
            "Lightning Storm",
            "Resource Burn",
            "Drifting Shade",
        ],
    )
    ev_bad = evaluate_nightmare_sigil(bad_sigil, rogue, lang="tr")
    assert ev_bad.verdict == "SALVAGE"
    assert any("Lightning Storm" in r for r in ev_bad.reasons)

    horadric_ring = Item(
        name="HORADRIC BAND OF ECHOES",
        item_type="Ancestral Legendary Ring",
        rarity="legendary",
        slot="ring",
        item_power=800,
        raw_ocr_lines=["HORADRIC BAND OF ECHOES", "Horadric Set Bonus"],
    )
    notes_en = horadric_guard_notes(horadric_ring, lang="en")
    assert any("does NOT work on jewelry" in n for n in notes_en)
    ev_hr = evaluate_item(horadric_ring, rogue, lang="tr")
    assert any("Horadric Takı Bonusu" in r for r in ev_hr.reasons)


# ---------------------------------------------------------------------------
# Feature 3: 1-Click Pre-Filled Trade Price-Check (D4 + PoE 2)
# ---------------------------------------------------------------------------
def test_trade_links_d4_and_poe2_strip_dead_mods() -> None:
    d4_item = Item(
        name="VOIDGLOW LOOP",
        item_type="Ancestral Legendary Ring",
        rarity="legendary",
        slot="ring",
        item_power=800,
        affixes=[
            Affix(raw_text="+12% Critical Strike Chance", canonical_name="critical_strike_chance", display_name="Critical Strike Chance", value=12.0, is_percent=True, is_greater_affix=True, match_score=100.0),
            Affix(raw_text="+14% Attack Speed", canonical_name="attack_speed", display_name="Attack Speed", value=14.0, is_percent=True, is_greater_affix=True, match_score=100.0),
        ],
    )
    d4_url = build_d4_trade_url(d4_item)
    assert d4_url.startswith("https://diablo.trade/listings/items?")
    parsed = urllib.parse.parse_qs(urllib.parse.urlparse(d4_url).query)
    assert parsed["equipment"] == ["Ring"]
    assert parsed["minGreaterAffixes"] == ["2"]
    assert "Critical Strike Chance" in parsed["search"][0]

    summary = format_d4_trade_summary(d4_item)
    assert "[2GA]" in summary and "VOIDGLOW LOOP" in summary

    poe2_item = Poe2Item(
        item_class="Helmets",
        name="SOL CREST",
        base_type="Expert Hunter Hood",
        rarity="rare",
        slot="helmet",
        item_level=82,
        evasion=340,
        energy_shield=165,
        explicits=[
            Poe2Mod(raw_text="+112 to Maximum Life", canonical_key="maximum_life", display_name="Maximum Life", tier=1),
            Poe2Mod(raw_text="+44% to Lightning Resistance", canonical_key="lightning_resistance", display_name="Lightning Resistance", tier=2),
            Poe2Mod(raw_text="15% increased Light Radius", canonical_key="light_radius", display_name="Light Radius", tier=2),
            Poe2Mod(raw_text="+8 to Accuracy", canonical_key="accuracy", display_name="Accuracy", tier=8),
        ],
    )
    p2_url, kept = build_poe2_trade_url(poe2_item, league="Dawn of the Hunt")
    assert "pathofexile.com/trade2/search/poe2/Dawn%20of%20the%20Hunt?q=" in p2_url
    assert len(kept) == 2  # Light Radius (dead) & T8 Accuracy stripped!
    assert all("Light Radius" not in k for k in kept)
    q_raw = urllib.parse.parse_qs(urllib.parse.urlparse(p2_url).query)["q"][0]
    q_obj = json.loads(q_raw)
    assert q_obj["query"]["filters"]["type_filters"]["filters"]["category"]["option"] == "armour.helmet"
    assert q_obj["query"]["filters"]["misc_filters"]["filters"]["ilvl"]["min"] == 82


# ---------------------------------------------------------------------------
# Feature 4: Combat Breakpoints Checker ('C' Panel)
# ---------------------------------------------------------------------------
def test_combat_breakpoints_overcap_and_torment_life() -> None:
    snap = CharacterStatsSnapshot(
        armor=1050,
        maximum_life=9500,
        critical_strike_chance=106.5,
        attack_speed_bonus=112.0,
        cooldown_reduction=24.0,
        movement_speed=208.0,
    )
    rep = evaluate_combat_breakpoints(snap, torment_tier=4, lang="en")
    by_stat = {f.stat: f for f in rep.findings}
    assert by_stat["Attack Speed (Cap 1)"].status == "overcap"
    assert by_stat["Critical Strike Chance"].status == "overcap"
    assert by_stat["Movement Speed"].status == "overcap"
    assert by_stat["Cooldown Reduction"].status == "low"
    assert by_stat["Maximum Life"].status == "low"
    assert rep.has_warnings is True
    lines = rep.format_lines(lang="tr")
    assert any("Attack Speed" in ln for ln in lines)


# ---------------------------------------------------------------------------
# Feature 5: War Plan Strict Sequence + Boss Mats Calculator
# ---------------------------------------------------------------------------
def test_war_plan_strict_order_and_boss_mats_calculator(tmp_path: Path) -> None:
    store = ProgressStore(tmp_path / "prog.json")
    seq = store.get_war_plan_sequence()
    assert len(seq) == 5
    # Strict order: cannot mark step 2 before step 0!
    assert store.advance_war_plan_step(2, True) is False
    assert store.advance_war_plan_step(0, True) is True
    assert store.advance_war_plan_step(1, True) is True
    assert store.advance_war_plan_step(2, True) is True
    # Unchecking step 1 automatically clears step 2 too
    assert store.advance_war_plan_step(1, False) is True
    seq_after = store.get_war_plan_sequence()
    assert seq_after[0]["done"] is True
    assert seq_after[1]["done"] is False
    assert seq_after[2]["done"] is False

    # Boss Mats persistence + exact solo & 4P rotation math
    store.set_boss_mat_count("living_steel", 48)  # 4 Grigoire runs
    store.set_boss_mat_count("malignant_hearts", 16)  # 4 Varshan runs -> min(4,4)//2 = 2 Duriel runs
    store.set_boss_mat_count("exquisite_blood", 24)  # 2 Zir runs
    store.set_boss_mat_count("distilled_fear", 24)  # 2 Beast runs -> min(2,2)//2 = 1 Andariel run
    store.set_boss_mat_count("stygian_keys", 4)  # 2 direct pinnacle runs

    reloaded = ProgressStore(tmp_path / "prog.json")
    counts = reloaded.get_boss_mat_counts()
    summ = calculate_boss_runs(counts)
    assert summ.lair_runs_by_boss["Grigoire"] == 4
    assert summ.lair_runs_by_boss["Echo of Varshan"] == 4
    assert summ.total_lair_runs == 12
    assert summ.estimated_duriel_runs == 2
    assert summ.estimated_andariel_runs == 1
    assert summ.direct_pinnacle_runs == 2
    assert summ.total_pinnacle_runs == 5
    assert summ.party_4p_equivalent_runs == (12 + 5) * 4


# ---------------------------------------------------------------------------
# Feature 6 & 7: SessionTracker, F6 Skill Advance (Closed F4), Overlay & UI
# ---------------------------------------------------------------------------
def test_session_tracker_f6_hotkey_and_ui_rendering(tmp_path: Path) -> None:
    _ensure_qt()
    rogue, barb = _make_sample_builds()
    store = ProgressStore(tmp_path / "progress.json")
    ledger = GearLedger(tmp_path / "gear.json")
    town = TownChecklist()
    session = SessionTracker()

    # Record notable drops + salvage
    session.record_scan(
        game="d4",
        item_name="HARLEQUIN CREST",
        slot="helm",
        verdict="SALVAGE",
        headline="Off-build Unique",
        trade_url="https://diablo.trade/listings/items?search=Harlequin+Crest",
        is_trade_alert=True,
        alt_match_label="Meta Unique: Harlequin Crest",
    )
    session.record_scan(
        game="d4",
        item_name="DOK RING",
        slot="ring",
        verdict="KEEP",
        headline="3/3 affixes",
        trade_url="https://diablo.trade/listings/items?equipment=Ring",
    )
    session.record_scan(
        game="d4",
        item_name="TRASH BOOTS",
        slot="boots",
        verdict="SALVAGE",
        headline="0/3 affixes",
    )
    assert session.total_scanned == 3
    assert session.kept_count == 1
    assert session.trade_alerts_count == 1
    assert session.alt_matches_count == 1
    assert len(session.notable_drops) == 2

    # Feature 7: F6 works even before F4 window has ever been opened!
    helper = SkillTreeHelperWindow(progress=store, dlc_config=DlcConfig(), lang="en")
    done1, next1, combo1 = helper.mark_next_step_from_hotkey(rogue, DlcConfig(), "en")
    assert done1 is not None
    assert done1.step == 1
    assert next1 is not None
    assert next1.step == 2
    assert combo1 != ""
    assert 1 in store.get_skill_steps_done(rogue.id, phase=helper._active_phase_key())

    # War Plan strict sequence buttons inside F4 Tab 2
    assert len(helper._wp_buttons) == 5
    helper._on_click_warplan_step(3, True)  # Out of order -> blocked + warning shown
    assert not helper._wp_warn_lbl.isHidden()
    helper._on_click_warplan_step(0, True)  # Valid step 1 -> succeeds
    assert helper._wp_warn_lbl.isHidden()
    assert store.get_war_plan_sequence()[0]["done"] is True
    helper.close()

    # Overlay HTML includes Alt Match banner & F7 Trade Search footer
    card = OverlayCard(hotkey_label="F2", lang="en", trade_hotkey_label="F7")
    shako = Item(name="HARLEQUIN CREST", item_type="Mythic Unique Helm", rarity="mythic", slot="helm", item_power=800)
    ev_shako = evaluate_item(shako, rogue, other_builds=[barb], lang="en")
    html_out = card.render_evaluation_html(ev_shako, 42.0)
    assert "ALT / META BUILD MATCH" in html_out
    assert "Harlequin Crest" in html_out
    assert "[F7] Trade Search" in html_out
    card.close()

    # Control Center renders Overview (Session Dashboard), Caps (Breakpoints), Guides (Boss Calc + Horadric Guard) cleanly
    cc = ControlCenterDialog(
        builds_dir=tmp_path,
        active_build=rogue,
        dlc_config=DlcConfig(vessel_of_hatred=True, lord_of_hatred=True),
        progress=store,
        ledger=ledger,
        town_checklist=town,
        session=session,
        lang="en",
    )
    cc._apply_stats_snapshot(
        CharacterStatsSnapshot(
            armor=1000,
            maximum_life=11000,
            resistances={"Fire": 70.0, "Cold": 70.0, "Lightning": 70.0, "Poison": 70.0, "Shadow": 70.0},
            attack_speed_bonus=108.0,
            critical_strike_chance=82.0,
        )
    )
    assert "Combat Breakpoints" in cc._cap_out.toPlainText()
    assert "Attack Speed (Cap 1)" in cc._cap_out.toPlainText()
    assert hasattr(cc, "_boss_mat_spins") and len(cc._boss_mat_spins) == 5
    cc._boss_mat_spins["living_steel"].setValue(24)
    assert "Grigoire: <b>2</b>" in cc._boss_calc_out.text()
    cc.close()


def test_ocr_debug_bundle_dumper_settings_and_pruning(tmp_path: Path) -> None:
    import numpy as np
    from d4companion.detection import DetectedTooltip, DetectionResult, TooltipBox
    from d4companion.live import (
        CaptureFrame,
        classify_scan_problem,
        clear_debug_dir,
        count_debug_bundles,
        save_scan_debug_bundle,
    )
    from d4companion.pipeline import ScanResult
    from d4companion.state import UserSettings

    # 1. Settings persistence for debug_captures & auto_save_failed_scans
    sp = tmp_path / "user_settings.json"
    s = UserSettings(debug_captures=True, auto_save_failed_scans=True)
    s.save(sp)
    s2 = UserSettings.load(sp)
    assert s2.debug_captures is True
    assert s2.auto_save_failed_scans is True

    # 2. Problem classifier catches failed detection / unknown slot / no affixes / healthy
    assert classify_scan_problem(ScanResult(found=False, error="No tooltip")) == "no_tooltip"
    bad_item = Item(name="WEIRD RING", item_type="Ring", rarity="legendary", slot="unknown")
    assert classify_scan_problem(ScanResult(found=True, items=[bad_item])) == "unknown_slot"
    good_item = Item(
        name="GOOD RING",
        item_type="Legendary Ring",
        rarity="legendary",
        slot="ring",
        affixes=[Affix(raw_text="+100 Dexterity", canonical_name="dexterity", display_name="Dexterity", value=100.0)],
    )
    assert classify_scan_problem(ScanResult(found=True, items=[good_item])) is None

    # 3. Full diagnostic bundle save (screen + annotated + crop + JSON) & auto-pruning
    img = np.zeros((360, 640, 3), dtype=np.uint8)
    crop = np.full((120, 80, 3), 40, dtype=np.uint8)
    frame = CaptureFrame(image_bgr=img, monitor_left=0, monitor_top=0, cursor_pos=(150, 120), elapsed_ms=12.5)
    det = DetectionResult(
        found=True,
        tooltips=[DetectedTooltip(box=TooltipBox(100, 80, 180, 200), crop=crop, score=0.95, rarity_hint="legendary")],
    )
    res = ScanResult(found=True, items=[bad_item], detection=det, ocr_engine="winrt", total_ms=55.0)
    dbg_dir = tmp_path / "debug-captures"

    diag = save_scan_debug_bundle(
        dbg_dir,
        frame,
        res,
        problem_tag="unknown_slot",
        build_id="rogue_dok",
        stage="leveling",
        max_bundles=2,
    )
    assert diag is not None and diag.exists()
    data = json.loads(diag.read_text(encoding="utf-8"))
    assert data["tag"] == "unknown_slot"
    assert data["is_problem"] is True
    assert (dbg_dir / data["files"]["screen"]).exists()
    assert (dbg_dir / data["files"]["annotated"]).exists()
    assert len(data["files"]["crops"]) == 1
    assert (dbg_dir / data["files"]["crops"][0]).exists()

    # Create 2 more bundles with max_bundles=2 -> oldest pruned automatically
    import time as _t
    _t.sleep(0.02)
    save_scan_debug_bundle(dbg_dir, frame, res, problem_tag="no_affixes", max_bundles=2)
    _t.sleep(0.02)
    save_scan_debug_bundle(dbg_dir, frame, res, problem_tag="exception", error="boom", max_bundles=2)
    n_bundles, n_files = count_debug_bundles(dbg_dir)
    assert n_bundles == 2
    assert n_files >= 6

    cleared = clear_debug_dir(dbg_dir)
    assert cleared == n_files
    assert count_debug_bundles(dbg_dir) == (0, 0)


def test_persistent_user_data_migration_and_rebuild_safety(tmp_path: Path) -> None:
    from d4companion.paths import migrate_legacy_user_data

    # Simulate legacy dist/SanctumForge/ + _internal/builds/ before migration
    legacy_exe_dir = tmp_path / "dist" / "SanctumForge"
    legacy_bundle = legacy_exe_dir / "_internal"
    (legacy_bundle / "builds" / "poe2").mkdir(parents=True)
    (legacy_exe_dir / "user_settings.json").write_text('{"language": "tr", "debug_captures": true}', encoding="utf-8")
    (legacy_exe_dir / "character_progress.json").write_text('{"builds": {"rogue": {}}}', encoding="utf-8")
    (legacy_exe_dir / "character_gear.json").write_text('{"builds": {}}', encoding="utf-8")
    (legacy_bundle / "builds" / "rogue_dok.yaml").write_text("id: rogue_dok\n", encoding="utf-8")
    (legacy_bundle / "builds" / "starter_barb.yaml").write_text("id: starter_barb\n", encoding="utf-8")
    (legacy_bundle / "builds" / "poe2" / "ranger.yaml").write_text("id: ranger\n", encoding="utf-8")

    # Separate persistent LocalAppData\SanctumForge directory
    persistent_root = tmp_path / "LocalAppData" / "SanctumForge"
    assert migrate_legacy_user_data(persistent_root, legacy_exe_dir=legacy_exe_dir, bundle_root=legacy_bundle) is True
    assert (persistent_root / "user_settings.json").exists()
    assert (persistent_root / "character_progress.json").exists()
    assert (persistent_root / "character_gear.json").exists()
    assert (persistent_root / "builds" / "rogue_dok.yaml").exists()
    assert (persistent_root / "builds" / "starter_barb.yaml").exists()
    assert (persistent_root / "builds" / "poe2" / "ranger.yaml").exists()

    # User updates config & deletes starter_barb.yaml
    (persistent_root / "user_settings.json").write_text('{"language": "en", "debug_captures": true}', encoding="utf-8")
    (persistent_root / "builds" / "starter_barb.yaml").unlink()

    # Simulate PyInstaller completely wiping dist/ and dropping fresh starter builds into _internal/builds/
    fresh_bundle = tmp_path / "dist_new" / "SanctumForge" / "_internal"
    (fresh_bundle / "builds").mkdir(parents=True)
    (fresh_bundle / "builds" / "starter_barb.yaml").write_text("id: starter_barb_new\n", encoding="utf-8")

    migrate_legacy_user_data(persistent_root, legacy_exe_dir=fresh_bundle.parent, bundle_root=fresh_bundle)
    # Player config & saved builds survive untouched, and deleted starter build NEVER resurrects!
    assert '"language": "en"' in (persistent_root / "user_settings.json").read_text(encoding="utf-8")
    assert (persistent_root / "builds" / "rogue_dok.yaml").exists()
    assert not (persistent_root / "builds" / "starter_barb.yaml").exists()


def test_maxroll_slot_mapping_covers_rogue_crossbow_and_all_class_weapon_slots() -> None:
    from d4companion.builds.maxroll_importer import _resolve_slot_key, _strip_d4_markup

    # Rogue 2H Ranged Crossbow / Bow (Maxroll bodySlot '10')
    assert _resolve_slot_key("10", "", item_key="2HCrossbow_Legendary_Generic_001") == "two_handed_weapon"
    assert _resolve_slot_key("10", "", item_key="2HBow_Unique_Rogue_001") == "two_handed_weapon"

    # Mainhand slot '7' (Sorcerer/Druid/Necro/Spiritborn/Paladin/Warlock): 2H Staff/Quarterstaff vs 1H Wand
    assert _resolve_slot_key("7", "", item_key="2HStaff_Legendary_Generic_001") == "two_handed_weapon"
    assert _resolve_slot_key("7", "", item_key="Quarterstaff_Unique_Spiritborn_001") == "two_handed_weapon"
    assert _resolve_slot_key("7", "", item_key="1HWand_Legendary_Generic_001") == "one_handed_weapon"

    # Offhand slot '6' (Focus / Totem / Shield) vs Dual-Wield 1H Dagger
    assert _resolve_slot_key("6", "", item_key="Focus_Legendary_Generic_001") == "offhand"
    assert _resolve_slot_key("6", "", item_key="OffHandTotem_Legendary_Generic_001") == "offhand"
    assert _resolve_slot_key("6", "", item_key="1HDagger_Legendary_Generic_001") == "one_handed_weapon"

    # Dual-Wield Offhand slot '12' with Shield -> offhand, Dagger -> one_handed_weapon
    assert _resolve_slot_key("12", "", item_key="Shield_Unique_Paladin_001") == "offhand"
    assert _resolve_slot_key("12", "", item_key="1HDagger_Legendary_Generic_005") == "one_handed_weapon"

    # Markup cleanup removes {u}...{/u} tags cleanly
    assert _strip_d4_markup("Deal bonus damage to {u}Vulnerable{/u} enemies") == "Deal bonus damage to Vulnerable enemies"


def test_dual_wield_cursor_slot_tracking_and_audit_twin_slots(tmp_path: Path) -> None:
    from d4companion.builds import audit_character

    rogue = BuildProfile(
        id="rogue_dual",
        name="Shadow Rogue",
        class_name="Rogue",
        min_item_power=750,
        slots={
            "one_handed_weapon": SlotRules(
                slot="one_handed_weapon",
                min_rarity="legendary",
                min_matches_keep=2,
                affixes=[
                    AffixPriority(key="dexterity", priority="core"),
                    AffixPriority(key="maximum_life", priority="core"),
                ],
            ),
            "ring": SlotRules(
                slot="ring",
                min_rarity="legendary",
                min_matches_keep=2,
                affixes=[
                    AffixPriority(key="dexterity", priority="core"),
                    AffixPriority(key="critical_strike_chance", priority="core"),
                ],
            ),
        },
    )
    ledger = GearLedger(tmp_path / "gear.json")

    # 1. Scan RIGHT hand first (x=1850), then LEFT hand (x=1779) — even with IDENTICAL names!
    right_sword = Item(
        name="ETNA'S LOST DAGGER",
        item_type="Legendary Dagger",
        rarity="legendary",
        slot="one_handed_weapon",
        item_power=850,
        is_equipped=True,
        affixes=[Affix(raw_text="+120 Dexterity", canonical_name="dexterity", display_name="Dexterity", value=120.0)],
    )
    left_sword = Item(
        name="ETNA'S LOST DAGGER",
        item_type="Legendary Dagger",
        rarity="legendary",
        slot="one_handed_weapon",
        item_power=850,
        is_equipped=True,
        affixes=[Affix(raw_text="+140 Dexterity", canonical_name="dexterity", display_name="Dexterity", value=140.0)],
    )
    ledger.record_equipped(rogue.id, right_sword, cursor_pos=(1850, 620))
    ledger.record_equipped(rogue.id, left_sword, cursor_pos=(1779, 615))

    eq_weps = ledger.get_all_equipped(rogue.id)
    assert "one_handed_weapon_1" in eq_weps and "one_handed_weapon_2" in eq_weps
    # Main hand (slot 1) is the left-most cursor (140 Dex), Dual hand (slot 2) is the right-most (120 Dex)
    assert eq_weps["one_handed_weapon_1"].item.affixes[0].value == 140.0
    assert eq_weps["one_handed_weapon_2"].item.affixes[0].value == 120.0

    # 2. Replacing RIGHT hand with a new sword only updates one_handed_weapon_2 (never clobbers Left Hand!)
    new_right = Item(
        name="TOXIC BONEBLADE",
        item_type="Legendary Sword",
        rarity="legendary",
        slot="one_handed_weapon",
        item_power=850,
        is_equipped=True,
        affixes=[Affix(raw_text="+133 Dexterity", canonical_name="dexterity", display_name="Dexterity", value=133.0)],
    )
    ledger.record_equipped(rogue.id, new_right, cursor_pos=(1858, 613))
    eq_after = ledger.get_all_equipped(rogue.id)
    assert eq_after["one_handed_weapon_1"].item.name == "ETNA'S LOST DAGGER"
    assert eq_after["one_handed_weapon_2"].item.name == "TOXIC BONEBLADE"

    # 3. Twin Rings separated vertically (y=313 upper, y=429 lower)
    r_low = Item(name="LOWER RING", item_type="Legendary Ring", rarity="legendary", slot="ring", item_power=800, is_equipped=True)
    r_up = Item(name="UPPER RING", item_type="Legendary Ring", rarity="legendary", slot="ring", item_power=850, is_equipped=True)
    ledger.record_equipped(rogue.id, r_low, cursor_pos=(1881, 429))
    ledger.record_equipped(rogue.id, r_up, cursor_pos=(1860, 313))
    eq_rings = ledger.get_all_equipped(rogue.id)
    assert eq_rings["ring_1"].item.name == "UPPER RING"
    assert eq_rings["ring_2"].item.name == "LOWER RING"

    # 4. Character Audit displays BOTH 1H weapon rows AND BOTH ring rows with exact 4 / 4 count!
    rep = audit_character(rogue, ledger, lang="en")
    entry_slots = [e.slot for e in rep.slot_entries]
    assert entry_slots == ["one_handed_weapon_1", "one_handed_weapon_2", "ring_1", "ring_2"]
    assert rep.scanned_slots == 4
    assert rep.total_slots == 4
    assert rep.slot_entries[0].equipped_name == "ETNA'S LOST DAGGER"
    assert rep.slot_entries[1].equipped_name == "TOXIC BONEBLADE"
