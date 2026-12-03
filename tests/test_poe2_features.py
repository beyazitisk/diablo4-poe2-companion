from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest

from d4companion.live import LocalImportBridge, detect_foreground_game
from d4companion.paths import get_poe2_builds_dir
from d4companion.poe2 import (
    POE2_BOSS_LADDER,
    POE2_CAMPAIGN_BONUSES,
    POE2_CURRENCY_GUIDE,
    POE2_GLOSSARY,
    POE2_MILESTONES,
    check_poe2_survival_caps,
    discover_poe2_builds,
    encode_pob2_code,
    evaluate_poe2_item,
    export_to_ggg_build_file,
    import_poe2_build,
    is_poe2_clipboard_text,
    load_poe2_build,
    parse_poe2_clipboard,
)
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings

ROOT = Path(__file__).resolve().parents[1]
POE2_BUILDS = ROOT / "builds" / "poe2"

SAMPLE_CTRL_ALT_C_ARMOUR = """\
Item Class: Body Armours
Rarity: Rare
Gale Ward
Expert Waxed Jacket
--------
Quality: +12% (augmented)
Evasion Rating: 412 (augmented)
Energy Shield: 145 (augmented)
--------
Requirements:
Level: 68
Dex: 84
Int: 84
--------
Sockets: S S
--------
Item Level: 79
--------
+12% to Fire Resistance (rune)
--------
{ Prefix Modifier "Rogue's" (Tier: 1) — Life }
+112 to maximum Life
{ Prefix Modifier "Seraphim's" (Tier: 2) — Defences }
+48 to Spirit
{ Suffix Modifier "of the Tempest" (Tier: 1) — Resistance }
+42% to Lightning Resistance
{ Suffix Modifier "of the Exile" (Tier: 2) — Resistance }
+26% to Chaos Resistance
"""

SAMPLE_BOW_WEAPON = """\
Item Class: Bows
Rarity: Rare
Storm Song
Expert Dualstring Bow
--------
Quality: +20% (augmented)
Physical Damage: 140-260 (augmented)
Elemental Damage: 80-160 (augmented)
Critical Hit Chance: 6.50%
Attacks per Second: 1.50 (augmented)
--------
Requirements:
Level: 72
Dex: 178
--------
Sockets: S S
--------
Item Level: 81
--------
+4 to Level of all Projectile Skills
18% increased Attack Speed
"""

SAMPLE_WAYSTONE_DEADLY = """\
Item Class: Waystones
Rarity: Rare
Blighted Path
Waystone (Tier 15)
--------
Waystone Tier: 15
Waystone Drop Chance: +220% (augmented)
--------
Item Level: 80
--------
Monsters Penetrate 25% Elemental Resistances
Players have -12% to maximum Player Resistances
Area has patches of Burning Ground
"""

SAMPLE_WAYSTONE_SAFE = """\
Item Class: Waystones
Rarity: Magic
Swift Waystone of Plenty
Waystone (Tier 15)
--------
Waystone Tier: 15
Waystone Drop Chance: +90% (augmented)
--------
Item Level: 79
--------
24% increased Pack Size
18% increased Magic Monsters
"""


def test_dual_mode_foreground_detect_and_settings(tmp_path: Path):
    assert detect_foreground_game("Diablo IV") == "d4"
    assert detect_foreground_game("Path of Exile 2") == "poe2"
    assert detect_foreground_game("Google Chrome - Maxroll") is None

    sp = tmp_path / "settings.json"
    s = UserSettings(game_mode="poe2", last_active_game="poe2", poe2_clipboard_watch=False, poe2_league="Dawn of the Hunt")
    s.save(sp)
    s2 = UserSettings.load(sp)
    assert s2.game_mode == "poe2"
    assert s2.last_active_game == "poe2"
    assert s2.poe2_clipboard_watch is False
    assert s2.poe2_league == "Dawn of the Hunt"


def test_starter_poe2_builds_and_static_data():
    found = discover_poe2_builds(POE2_BUILDS)
    assert len(found) >= 3
    names = {p.name for _, p in found}
    assert "Lightning Arrow Deadeye" in names
    assert "Spark Archmage Stormweaver" in names
    assert "Earthshatter & Hammer of the Gods Titan" in names

    assert len(POE2_CAMPAIGN_BONUSES) >= 10
    assert len(POE2_MILESTONES) == 8
    assert len(POE2_CURRENCY_GUIDE) >= 8
    assert len(POE2_BOSS_LADDER) >= 5
    assert len(POE2_GLOSSARY) >= 12
    for g in POE2_GLOSSARY:
        assert g.text("en") and g.text("tr")


def test_poe2_clipboard_parser_standard_advanced_weapon_and_waystone():
    assert is_poe2_clipboard_text(SAMPLE_CTRL_ALT_C_ARMOUR) is True
    assert is_poe2_clipboard_text("Hello world random clipboard text") is False

    arm = parse_poe2_clipboard(SAMPLE_CTRL_ALT_C_ARMOUR)
    assert arm.slot == "body_armour"
    assert arm.rarity == "rare"
    assert arm.name == "Gale Ward"
    assert arm.base_type == "Expert Waxed Jacket"
    assert arm.item_level == 79
    assert arm.quality == 12
    assert arm.sockets_total == 2
    assert arm.sockets_filled == 1
    assert arm.has_advanced_info is True
    assert arm.prefixes_count == 2 and arm.suffixes_count == 2
    assert arm.open_prefixes == 1 and arm.open_suffixes == 1
    assert any(m.canonical_key == "maximum_life" and m.tier == 1 for m in arm.explicits)
    assert any(m.canonical_key == "spirit" and m.tier == 2 for m in arm.explicits)
    assert arm.chaos_res == pytest.approx(26.0)

    bow = parse_poe2_clipboard(SAMPLE_BOW_WEAPON)
    assert bow.slot == "weapon"
    assert bow.pdps == pytest.approx(300.0)
    assert bow.edps == pytest.approx(180.0)
    assert bow.total_dps == pytest.approx(480.0)

    ws = parse_poe2_clipboard(SAMPLE_WAYSTONE_DEADLY)
    assert ws.is_waystone is True
    assert ws.waystone_tier == 15
    assert ws.waystone_drop_chance == 220


def test_poe2_evaluator_keep_craft_trade_salvage_disenchant_and_waystone():
    deadeye = load_poe2_build(POE2_BUILDS / "ranger_lightning_arrow_deadeye.yaml")

    # 1. Strong Chest with open Prefix/Suffix -> KEEP + EXALT craft step + Trade Alert (+48 Spirit)
    arm = parse_poe2_clipboard(SAMPLE_CTRL_ALT_C_ARMOUR)
    ev_arm = evaluate_poe2_item(arm, build=deadeye, lang="tr")
    assert ev_arm.verdict == "KEEP"
    assert ev_arm.next_craft_step is not None and ev_arm.next_craft_step.action == "EXALT"
    assert ev_arm.trade_alert is not None and "Spirit" in ev_arm.trade_alert.headline

    # 2. Target Unique Gloves (Hand of Wisdom and Action) -> KEEP 100
    howa_txt = """\
Item Class: Gloves
Rarity: Unique
Hand of Wisdom and Action
Furtive Wraps
--------
Item Level: 80
--------
+20 to Dexterity
+20 to Intelligence
"""
    ev_howa = evaluate_poe2_item(parse_poe2_clipboard(howa_txt), build=deadeye, lang="en")
    assert ev_howa.verdict == "KEEP" and ev_howa.score == 100.0

    # 3. Off-build +5 Spell Skills Wand -> TRADE (purple jackpot alert!)
    wand_txt = """\
Item Class: Wands
Rarity: Rare
Dread Spire
Siphoning Wand
--------
Item Level: 81
--------
+5 to Level of all Spell Skills
24% increased Cast Speed
"""
    ev_wand = evaluate_poe2_item(parse_poe2_clipboard(wand_txt), build=deadeye, lang="tr")
    assert ev_wand.verdict == "TRADE"
    assert ev_wand.trade_alert is not None and "+5" in ev_wand.trade_alert.headline

    # 4. Off-build Junk with Quality/Sockets -> SALVAGE_BENCH
    junk_q_txt = """\
Item Class: Helmets
Rarity: Rare
Bramble Crown
Iron Mask
--------
Quality: +8% (augmented)
Sockets: S
--------
Item Level: 60
--------
+12 to Accuracy Rating
"""
    ev_sal = evaluate_poe2_item(parse_poe2_clipboard(junk_q_txt), build=deadeye, lang="tr")
    assert ev_sal.verdict == "SALVAGE_BENCH" and "SALVAGE BENCH" in ev_sal.salvage_tip

    # 5. Off-build Junk Rare with NO quality/sockets -> DISENCHANT
    junk_plain = """\
Item Class: Rings
Rarity: Rare
Gloom Band
Iron Ring
--------
Item Level: 55
--------
+15 to Accuracy Rating
"""
    ev_dis = evaluate_poe2_item(parse_poe2_clipboard(junk_plain), build=deadeye, lang="en")
    assert ev_dis.verdict == "DISENCHANT"

    # 6. Deadly vs Safe Waystones
    ev_ws_bad = evaluate_poe2_item(parse_poe2_clipboard(SAMPLE_WAYSTONE_DEADLY), build=deadeye, lang="tr")
    assert ev_ws_bad.verdict == "WAYSTONE_DANGER"
    assert ev_ws_bad.waystone_report is not None and ev_ws_bad.waystone_report.danger_level == "DEADLY"
    assert len(ev_ws_bad.waystone_report.dangerous_mods) >= 2

    ev_ws_ok = evaluate_poe2_item(parse_poe2_clipboard(SAMPLE_WAYSTONE_SAFE), build=deadeye, lang="en")
    assert ev_ws_ok.verdict == "WAYSTONE_OK"
    assert ev_ws_ok.waystone_report is not None and ev_ws_ok.waystone_report.danger_level == "SAFE"


def test_poe2_survival_cap_checker():
    rep = check_poe2_survival_caps(
        fire_res=75,
        cold_res=52,
        lightning_res=75,
        chaos_res=10,
        spirit_used=130,
        spirit_avail=100,
        str_have=40,
        dex_have=180,
        int_have=90,
        target_str=55,
        target_dex=212,
        target_int=90,
        lang="tr",
    )
    assert rep.is_ele_capped is False
    assert rep.is_chaos_safe is False
    assert rep.is_spirit_ok is False
    assert rep.is_attrs_ok is False
    joined = "\n".join(rep.recommendations)
    assert "Buz" in joined and "Chaos" in joined and "Spirit" in joined and "DEX" in joined


def test_poe2_importers_pob2_ggg_build_and_localhost_bridge(tmp_path: Path):
    # 1. Path of Building 2 share code round-trip
    pob_xml = """\
<PathOfBuilding>
  <Build className="Sorceress" ascendClassName="Stormweaver" level="92"/>
  <Skills>
    <Skill enabled="true">
      <Gem nameSpec="Spark" enabled="true"/>
      <Gem nameSpec="Acceleration" enabled="true"/>
      <Gem nameSpec="Arcane Tempo" enabled="true"/>
    </Skill>
  </Skills>
  <Items>
    <Item id="1">
Item Class: Boots
Rarity: Rare
Storm Stride
Expert Slippers
--------
Item Level: 80
--------
35% increased Movement Speed
+95 to maximum Mana
+38% to Fire Resistance
    </Item>
  </Items>
</PathOfBuilding>
"""
    code = encode_pob2_code(pob_xml)
    res_pob = import_poe2_build(code, builds_dir=tmp_path, override_name="My PoB2 Spark")
    assert res_pob.success and res_pob.profile is not None
    assert res_pob.source_kind == "pob2"
    assert res_pob.profile.ascendancy == "Stormweaver"
    assert len(res_pob.profile.skill_groups) == 1
    assert res_pob.profile.skill_groups[0].skill_name == "Spark"
    assert "boots" in res_pob.profile.slots

    # 2. Official GGG .build export + re-import round-trip
    ggg_path = export_to_ggg_build_file(res_pob.profile, out_dir=tmp_path / "ggg_planner")
    assert ggg_path.exists() and ggg_path.suffix == ".build"
    res_ggg = import_poe2_build(str(ggg_path), builds_dir=tmp_path)
    assert res_ggg.success and res_ggg.source_kind == "ggg_build"
    assert res_ggg.profile is not None and res_ggg.profile.ascendancy == "Stormweaver"

    # 3. Localhost 1-Click Bookmarklet Bridge auto-routes Mobalytics PoE 2 URLs!
    received_p2 = []
    bridge = LocalImportBridge(
        builds_dir=tmp_path / "d4",
        poe2_builds_dir=tmp_path / "poe2",
        on_poe2_imported=received_p2.append,
        port=0,
    )
    assert bridge.start()
    try:
        port = bridge.bound_port
        payload = json.dumps(
            {
                "url": "https://mobalytics.gg/poe-2/builds/lightning-arrow-deadeye",
                "title": "Lightning Arrow Deadeye - PoE 2 Build Guide",
                "text": (
                    "Lightning Arrow Deadeye Endgame\n"
                    "Lightning Arrow — Martial Tempo, Primal Armament, Lightning Infusion\n"
                    "Boots: Movement Speed, Maximum Life, Elemental Resistances\n"
                    "Gloves: Hand of Wisdom and Action\n"
                    "Belt: Ingenuity\n"
                ),
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/import-build",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert data["ok"] is True and data["game"] == "poe2"
            assert len(received_p2) == 1
    finally:
        bridge.stop()


def test_poe2_progress_store_and_dual_mode_ui_widgets(tmp_path: Path):
    from PySide6.QtWidgets import QApplication
    from d4companion.builds import load_build_profile
    from d4companion.data import DlcConfig
    from d4companion.overlay.control_center import ControlCenterDialog
    from d4companion.overlay.overlay_window import OverlayCard
    from d4companion.overlay.poe2_helpers import (
        Poe2GemSpiritHelperWindow,
        Poe2PassiveAtlasHelperWindow,
    )

    ps = ProgressStore(tmp_path / "prog.json")
    ps.set_poe2_campaign_bonus_done("act1_king_mists", True)
    ps.set_poe2_milestone_done("poe2_act1_spirit", True)
    ps.set_poe2_gem_checked("poe2_deadeye_lightning_arrow", "Lightning Arrow", True)
    ps.set_poe2_node_checked("poe2_deadeye_lightning_arrow", "asc:1. Gathering Winds", True)
    ps2 = ProgressStore(tmp_path / "prog.json")
    assert "act1_king_mists" in ps2.get_poe2_campaign_bonuses_done()
    assert "poe2_act1_spirit" in ps2.get_poe2_milestones_done()
    assert "Lightning Arrow" in ps2.get_poe2_checked_gems("poe2_deadeye_lightning_arrow")

    app = QApplication.instance() or QApplication([])
    d4_build = load_build_profile(ROOT / "builds" / "barbarian_earthquake_berserker.yaml")
    p2_build = load_poe2_build(POE2_BUILDS / "ranger_lightning_arrow_deadeye.yaml")

    # Render ControlCenterDialog in PoE 2 mode across all 6 pages, then switch back to D4 mode
    cc = ControlCenterDialog(
        builds_dir=ROOT / "builds",
        active_build=d4_build,
        dlc_config=DlcConfig(),
        progress=ps2,
        ledger=GearLedger(tmp_path / "gear.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        effective_game="poe2",
        poe2_builds_dir=POE2_BUILDS,
        active_poe2_build=p2_build,
        on_open_poe2_gems=lambda: None,
        on_open_poe2_passives=lambda: None,
    )
    for i in range(6):
        cc._switch_page(i)
        app.processEvents()
    cc._switch_effective_game("d4")
    app.processEvents()
    cc.close()

    # PoE 2 F4 (Step-by-Step Leveling + Gems Summary) & F5 panels
    steps = p2_build.resolve_leveling_order()
    assert len(steps) >= 15
    assert steps[0].level == 1 and steps[0].category == "skill_gem"
    assert any(s.category == "spirit_gem" for s in steps)
    assert any(s.category == "ascendancy" for s in steps)
    assert any(s.category == "notable" for s in steps)

    w_gem = Poe2GemSpiritHelperWindow(progress=ps2, lang="tr")
    w_gem.set_context(p2_build, "tr")
    w_gem.show()
    app.processEvents()
    assert w_gem._tabs.currentIndex() == 0
    assert "Lightning Arrow" in w_gem._hero_action_lbl.text()

    # Clicking Done advances step cursor & persists cleanly
    w_gem._on_mark_next_done()
    app.processEvents()
    assert ps2.get_poe2_steps_done(p2_build.id) == {1}

    # Undo steps back to Step 1
    w_gem._on_undo_last_step()
    app.processEvents()
    assert ps2.get_poe2_steps_done(p2_build.id) == set()

    # Jump to Level 22 lands on Act 2 / 1st Ascendancy window
    w_gem._jump_spin.setValue(22)
    w_gem._on_jump_to_level()
    app.processEvents()
    done_before_22 = ps2.get_poe2_steps_done(p2_build.id)
    assert len(done_before_22) >= 5
    w_gem.hide()

    w_pas = Poe2PassiveAtlasHelperWindow(progress=ps2, lang="tr")
    w_pas.set_context(p2_build, "tr")
    w_pas.show()
    app.processEvents()
    w_pas.hide()

    # PoE 2 OverlayCard HTML (Item + Waystone)
    card = OverlayCard(hotkey_label="F2", lang="tr")
    ev_item = evaluate_poe2_item(parse_poe2_clipboard(SAMPLE_CTRL_ALT_C_ARMOUR), build=p2_build, lang="tr")
    html_item = card.render_poe2_evaluation_html(ev_item, elapsed_ms=2.4)
    assert "SAKLA" in html_item and "Prefix: 2/3" in html_item and "YÜKSEK TİCARET DEĞERİ" in html_item

    ev_ws = evaluate_poe2_item(parse_poe2_clipboard(SAMPLE_WAYSTONE_DEADLY), build=p2_build, lang="tr")
    html_ws = card.render_poe2_evaluation_html(ev_ws, elapsed_ms=1.1)
    assert "TEHLİKELİ WAYSTONE" in html_ws and "Elemental Penetration" in html_ws

    for w in (cc, w_gem, w_pas, card):
        w.deleteLater()
    app.processEvents()
