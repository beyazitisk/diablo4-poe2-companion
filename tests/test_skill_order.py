from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from d4companion.builds import (
    ActivityNodeAlloc,
    ActivityTreeSpec,
    BuildProfile,
    ClassSpecializationSpec,
    SkillAllocation,
    SkillBuildSpec,
    SkillPhase,
    SkillStep,
    SpecializationChoice,
    generate_smart_skill_order,
    load_build_profile,
)
from d4companion.builds.maxroll_importer import (
    _extract_maxroll_activity_trees,
    _extract_maxroll_skills,
    _extract_maxroll_specialization,
)
from d4companion.data import DlcConfig
from d4companion.state import ProgressStore

ROOT = Path(__file__).resolve().parents[1]
BUILDS_DIR = ROOT / "builds"


def test_skill_step_labels_and_titles():
    s1 = SkillStep(step=1, skill="Dance of Knives", cluster="Agility", action="active", rank=1, max_rank=5)
    assert s1.level_label("en") == "Lv 2"
    assert s1.level_label("tr") == "Sv 2"
    assert s1.action_title("tr") == "Dance of Knives  (1/5)"

    s_up = SkillStep(
        step=5,
        skill="Dance of Knives",
        cluster="Agility",
        action="upgrade",
        upgrade_name="Enhanced Dance of Knives",
    )
    assert s_up.level_label("tr") == "Sv 6"
    assert s_up.action_title("tr") == "Dance of Knives → Enhanced Dance of Knives"

    s_kp = SkillStep(step=35, skill="Momentum", cluster="Key Passive", action="key_passive", rank=1, max_rank=1)
    assert "Ana Pasif" in s_kp.action_title("tr")
    assert "Key Passive" in s_kp.action_title("en")

    s_bonus = SkillStep(step=60, skill="Malice", cluster="Passive", action="passive", rank=2, max_rank=3)
    assert s_bonus.level_label("en") == "Bonus +1"
    assert s_bonus.level_label("tr") == "Bölge +1"


def test_smart_fallback_skill_order_on_existing_build():
    build = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    assert build.skills is not None

    phases = build.skills.resolve_phases(lang="tr")
    assert len(phases) == 1
    steps = phases[0].steps
    assert len(steps) >= 20

    # Step numbers strictly sequential 1..N
    assert [s.step for s in steps] == list(range(1, len(steps) + 1))

    # Every allocation's points + upgrades accounted for
    expected_total = sum(a.points + len(a.upgrades) for a in build.skills.allocations)
    assert len(steps) == expected_total

    # Basic skill unlocks at Step 1 (Lv 2) before maxing Core/Passive ranks
    assert steps[0].cluster == "Basic"
    assert steps[0].rank == 1

    # Actives unlock rank 1 + upgrades before their rank 5 maxing
    ww_ranks = [s.step for s in steps if s.skill == "Whirlwind" and s.action == "active"]
    ww_ups = [s.step for s in steps if s.skill == "Whirlwind" and s.action == "upgrade"]
    if ww_ranks and ww_ups:
        assert ww_ranks[0] < ww_ups[0]
        if len(ww_ranks) >= 2:
            assert ww_ups[-1] < ww_ranks[-1]


def test_maxroll_multi_phase_extraction_and_yaml_roundtrip(tmp_path: Path):
    lu = {
        "skills": {
            "Rogue_BladeShift": {
                "name": "Blade Shift",
                "cluster": "Basic",
                "type": 0,
                "mods": {"10": "Enhanced Blade Shift"},
            },
            "Rogue_DanceOfKnives": {
                "name": "Dance of Knives",
                "cluster": "Agility",
                "type": 0,
                "mods": {"20": "Enhanced Dance of Knives", "21": "Disciplined Dance of Knives"},
            },
            "Rogue_ShadowStep": {
                "name": "Shadow Step",
                "cluster": "Agility",
                "type": 0,
                "mods": {},
            },
            "Rogue_Momentum": {
                "name": "Momentum",
                "cluster": "Key Passive",
                "type": 2,
                "mods": {},
            },
        },
        "skill_trees": {
            "Rogue": {
                "1": {"reward": "r1", "type": 0, "power": "Rogue_BladeShift", "max_ranks": 5},
                "2": {"reward": "r2", "type": 1, "power": "Rogue_BladeShift", "max_ranks": 1, "mod": "10"},
                "3": {"reward": "r3", "type": 0, "power": "Rogue_DanceOfKnives", "max_ranks": 5},
                "4": {"reward": "r4", "type": 1, "power": "Rogue_DanceOfKnives", "max_ranks": 1, "mod": "20"},
                "5": {"reward": "r5", "type": 1, "power": "Rogue_DanceOfKnives", "max_ranks": 1, "mod": "21"},
                "6": {"reward": "r6", "type": 0, "power": "Rogue_ShadowStep", "max_ranks": 5},
                "7": {"reward": "r7", "type": 2, "power": "Rogue_Momentum", "max_ranks": 1},
            }
        },
    }
    chosen = {
        "skillBar": ["Rogue_DanceOfKnives", "Rogue_ShadowStep"],
        "skillTree": {
            "steps": [
                {"name": "Getting Started", "data": [1, 3, 2, 4, 3]},
                {"name": "Energy Solved", "data": [3, 4, 5, 6, 3, 3, 7]},
            ]
        },
    }

    raw_skills = _extract_maxroll_skills(chosen, "Rogue", lu)
    assert raw_skills is not None
    assert len(raw_skills["phases"]) == 2

    ph0 = raw_skills["phases"][0]
    assert ph0["name"] == "Getting Started"
    assert [s["skill"] for s in ph0["steps"]] == [
        "Blade Shift",
        "Dance of Knives",
        "Blade Shift",
        "Dance of Knives",
        "Dance of Knives",
    ]
    assert ph0["steps"][0]["rank"] == 1
    assert ph0["steps"][2]["upgrade_name"] == "Enhanced Blade Shift"
    assert ph0["steps"][4]["rank"] == 2
    assert "respec_removed" not in ph0

    ph1 = raw_skills["phases"][1]
    assert ph1["name"] == "Energy Solved"
    assert ph1["respec_removed"] == ["Blade Shift"]
    assert ph1["steps"][-1]["skill"] == "Momentum"
    assert ph1["steps"][-1]["action"] == "key_passive"

    # Round-trip through YAML + load_build_profile
    yml_path = tmp_path / "rogue_dok.yaml"
    yml_path.write_text(
        yaml.safe_dump(
            {
                "id": "rogue_dok_test",
                "name": "Dance of Knives Test",
                "class": "Rogue",
                "skills": raw_skills,
                "slots": {},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    loaded = load_build_profile(yml_path)
    assert loaded.skills is not None
    assert len(loaded.skills.phases) == 2
    assert loaded.skills.phases[0].steps[0].skill == "Blade Shift"
    assert loaded.skills.phases[1].respec_removed == ["Blade Shift"]
    assert loaded.skills.phases[1].steps[-1].action == "key_passive"


def test_progress_store_step_cursor_persistence(tmp_path: Path):
    pfile = tmp_path / "prog.json"
    store = ProgressStore(pfile)
    store.set_skill_step_done("b_rogue", 1, True, phase="Getting Started")
    store.set_skill_step_done("b_rogue", 2, True, phase="Getting Started")
    store.set_skill_steps_upto("b_rogue", 5, phase="Energy Solved")

    reloaded = ProgressStore(pfile)
    assert reloaded.get_skill_steps_done("b_rogue", phase="Getting Started") == {1, 2}
    assert reloaded.get_skill_steps_done("b_rogue", phase="Energy Solved") == {1, 2, 3, 4, 5}

    reloaded.reset_skill_steps("b_rogue", phase="Getting Started")
    assert reloaded.get_skill_steps_done("b_rogue", phase="Getting Started") == set()
    assert reloaded.get_skill_steps_done("b_rogue", phase="Energy Solved") == {1, 2, 3, 4, 5}

    reloaded.reset_skills("b_rogue")
    assert reloaded.get_skill_steps_done("b_rogue", phase="Energy Solved") == set()


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget test")
def test_skill_tree_helper_step_by_step_ui(tmp_path: Path):
    from PySide6.QtWidgets import QApplication

    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow

    app = QApplication.instance() or QApplication([])
    progress = ProgressStore(tmp_path / "prog.json")

    build = BuildProfile(
        id="rogue_multi_phase",
        name="Dance of Knives Leveling",
        class_name="Rogue",
        skills=SkillBuildSpec(
            skill_bar=["Dance of Knives", "Shadow Step", "Dash", "Poison Imbuement", "Concealment", "Dark Shroud"],
            allocations=[
                SkillAllocation(name="Dance of Knives", cluster="Agility", points=5, max_points=5),
                SkillAllocation(name="Shadow Step", cluster="Agility", points=1, max_points=5),
                SkillAllocation(name="Momentum", cluster="Key Passive", points=1, max_points=1, kind="key_passive"),
            ],
            phases=[
                SkillPhase(
                    name="Getting Started",
                    steps=[
                        SkillStep(step=1, skill="Blade Shift", cluster="Basic", action="active", rank=1, max_rank=5),
                        SkillStep(step=2, skill="Dance of Knives", cluster="Agility", action="active", rank=1, max_rank=5),
                        SkillStep(
                            step=3,
                            skill="Dance of Knives",
                            cluster="Agility",
                            action="upgrade",
                            upgrade_name="Enhanced Dance of Knives",
                        ),
                        SkillStep(step=4, skill="Shadow Step", cluster="Agility", action="active", rank=1, max_rank=5),
                    ],
                ),
                SkillPhase(
                    name="Energy Solved",
                    respec_removed=["Blade Shift"],
                    steps=[
                        SkillStep(step=1, skill="Dance of Knives", cluster="Agility", action="active", rank=1, max_rank=5),
                        SkillStep(step=2, skill="Momentum", cluster="Key Passive", action="key_passive", rank=1, max_rank=1),
                    ],
                ),
            ],
        ),
    )

    win = SkillTreeHelperWindow(progress=progress, dlc_config=DlcConfig(), lang="tr")
    win.set_context(build, DlcConfig(), "tr")
    win.show()
    app.processEvents()

    # Default tab is Step-by-Step (0) with 2 phase buttons and Hero on Step #1 (Sv 2)
    assert win._tabs.currentIndex() == 0
    assert len(win._phase_buttons) == 2
    assert not win._respec_card.isVisible()
    assert "Blade Shift" in win._hero_action_lbl.text()
    assert "Sv 2" in win._hero_pill.text()

    # Clicking "Verdim (Sıradaki)" advances Hero to Step #2 (Sv 3 — Dance of Knives)
    win._on_mark_next_done()
    app.processEvents()
    assert "Dance of Knives" in win._hero_action_lbl.text()
    assert "Sv 3" in win._hero_pill.text()
    assert progress.get_skill_steps_done("rogue_multi_phase", phase="Getting Started") == {1}

    # Undo steps back to Step #1
    win._on_undo_last_step()
    app.processEvents()
    assert "Blade Shift" in win._hero_action_lbl.text()
    assert progress.get_skill_steps_done("rogue_multi_phase", phase="Getting Started") == set()

    # Jump to Level 5 -> marks steps 1..3 done, Hero lands on Step #4 (Sv 5 — Shadow Step)
    win._jump_spin.setValue(5)
    win._on_jump_to_level()
    app.processEvents()
    assert "Shadow Step" in win._hero_action_lbl.text()
    assert "Sv 5" in win._hero_pill.text()
    assert progress.get_skill_steps_done("rogue_multi_phase", phase="Getting Started") == {1, 2, 3}

    # Switch to Phase 2 ("Energy Solved") -> Respec banner becomes visible with Blade Shift
    win._select_phase(1)
    app.processEvents()
    assert win._respec_card.isVisible()
    assert "Blade Shift" in win._respec_lbl.text()
    assert "Dance of Knives" in win._hero_action_lbl.text()

    # Switch to Tab 1 (Total Summary) and grab snapshot cleanly
    win._tabs.setCurrentIndex(1)
    app.processEvents()
    assert len(win._checkboxes) == 3
    png_out = tmp_path / "f4_steps_test.png"
    assert win.grab().save(str(png_out)) and png_out.stat().st_size > 5000
    win.hide()
    win.close()
    win.deleteLater()
    app.processEvents()


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows controller persistence test")
def test_remember_latest_build_and_sync_delete_across_restarts(tmp_path: Path):
    import shutil
    from PySide6.QtWidgets import QApplication

    from d4companion.overlay.app import CompanionController
    from d4companion.state import UserSettings

    app = QApplication.instance() or QApplication([])

    # Isolated builds folders for both D4 and PoE 2
    d4_dir = tmp_path / "d4_builds"
    p2_dir = tmp_path / "poe2_builds"
    d4_dir.mkdir()
    p2_dir.mkdir()
    shutil.copy(BUILDS_DIR / "barbarian_earthquake_berserker.yaml", d4_dir / "01_barb.yaml")
    shutil.copy(BUILDS_DIR / "barbarian_whirlwind_bleed.yaml", d4_dir / "02_bleed.yaml")
    shutil.copy(ROOT / "builds" / "poe2" / "ranger_lightning_arrow_deadeye.yaml", p2_dir / "01_ranger.yaml")
    shutil.copy(ROOT / "builds" / "poe2" / "sorceress_spark_archmage_stormweaver.yaml", p2_dir / "02_sorc.yaml")

    settings_file = tmp_path / "user_settings.json"
    ledger_file = tmp_path / "gear.json"

    # Session 1: starts on first alphabetical build, user switches to 2nd D4 build (+stage) & 2nd PoE 2 build
    c1 = CompanionController(
        app=app,
        builds_dir=d4_dir,
        poe2_builds_dir=p2_dir,
        ledger_path=ledger_file,
        settings_path=settings_file,
        lang="tr",
    )
    assert c1.active_build is not None and len(c1.builds) == 2
    second_d4 = c1.builds[1][1]
    second_p2 = c1.poe2_builds[1][1]
    c1._set_active_build(second_d4)
    if second_d4.stages:
        first_stage = next(iter(second_d4.stages.keys()))
        c1._set_stage(first_stage)
    else:
        first_stage = None
    c1._set_active_poe2_build(second_p2)
    c1._event_timer.stop()
    c1._game_detect_timer.stop()
    c1.tray.hide()

    # Verify settings saved on disk
    saved = UserSettings.load(settings_file)
    assert saved.active_d4_build_id == second_d4.id
    assert saved.active_poe2_build_id == second_p2.id
    if first_stage:
        assert saved.active_d4_stage == first_stage

    # Session 2 (app restart): automatically restores the 2nd D4 build (+stage) & 2nd PoE 2 build!
    c2 = CompanionController(
        app=app,
        builds_dir=d4_dir,
        poe2_builds_dir=p2_dir,
        ledger_path=ledger_file,
        settings_path=settings_file,
    )
    assert c2.active_build is not None and c2.active_build.id == second_d4.id
    if first_stage:
        assert c2.active_stage == first_stage
    assert c2.active_poe2_build is not None and c2.active_poe2_build.id == second_p2.id

    # Delete the active D4 build file and notify controller -> immediately falls back to remaining build & saves!
    (d4_dir / "02_bleed.yaml").unlink()
    new_d4 = c2._on_d4_build_deleted(second_d4.id)
    assert new_d4 is not None and new_d4.id == c1.builds[0][1].id
    assert len(c2.builds) == 1
    assert UserSettings.load(settings_file).active_d4_build_id == new_d4.id

    # Delete the active PoE 2 build file -> immediately falls back to remaining PoE 2 build & saves!
    (p2_dir / "02_sorc.yaml").unlink()
    new_p2 = c2._on_poe2_build_deleted(second_p2.id)
    assert new_p2 is not None and new_p2.id == c1.poe2_builds[0][1].id
    assert len(c2.poe2_builds) == 1
    assert UserSettings.load(settings_file).active_poe2_build_id == new_p2.id

    # Delete last remaining D4 build -> active_build becomes None cleanly
    (d4_dir / "01_barb.yaml").unlink()
    assert c2._on_d4_build_deleted(new_d4.id) is None
    assert c2.active_build is None and len(c2.builds) == 0
    assert UserSettings.load(settings_file).active_d4_build_id == ""

    c2._event_timer.stop()
    c2._game_detect_timer.stop()
    c2.tray.hide()


def test_extract_all_8_class_specializations_and_activity_trees_roundtrip(tmp_path: Path):
    lu = {
        "skills": {
            "Rogue_Talent_Mechanic_T1_N2": {"name": "Preparation", "desc": "Spend 75 Energy to reduce Ultimate CD."},
            "Sorcerer_Enchantment_Meteor": {"name": "", "desc": "Lucky Hit drops a Meteor."},
            "X1_Sorcerer_Familiar_Enchantment": {"name": "Familiar Enchantment", "desc": "Summons a Familiar."},
            "Druid_Passive_Deer_01": {"name": "Prickleskin", "desc": "Thorns damage."},
            "Druid_Passive_Deer_02": {"name": "Gift of the Stag", "desc": "+30 Maximum Spirit."},
            "Druid_Passive_Wolf_02": {"name": "Energize", "desc": "Restore 15 Spirit."},
            "Necromancer_SkeletonWarrior_Defender_Passive_UpgradeA": {"name": "Upgrade A", "desc": "Defenders gain Thorns."},
            "Necromancer_Golem_Blood_Passive_Sacrifice": {"name": "Sacrifice", "desc": "Gain +10% Maximum Life."},
            "spiritborn_eagle_sun_passive_alternate": {"name": "", "desc": "Shoots Storm Feathers."},
            "spiritborn_jaguar_moon_passive": {"name": "", "desc": "Gain Ferocity."},
            "Paladin_Oath_Angel": {"name": "", "desc": "Grants Arbiter."},
            "Warlock_ClassMechanic_Legion": {"name": "Legion Shard", "desc": "Boosts Lesser Demons."},
            "Warlock_ClassMechanic_Legion_A": {"name": "Spawn Fragment", "desc": "Spawns Vile Child."},
            "Barbarian_WeaponExpertise_2HPolearm": {"name": "Polearm Expertise", "desc": "+10% Lucky Hit Chance."},
            "Barbarian_Whirlwind": {"name": "Whirlwind"},
            "Warplans_General_Jewel": {"name": "Jewelry Rewards", "desc": "Bonus Jewelry caches."},
            "Warplans_Helltide_1": {"name": "Hellmouth", "desc": "Spawns extra Hellmouth events."},
            "Warplans_S16_Curious": {"name": "Curious Addition", "desc": "Unlock Tyrael's Boons rewards."},
            "Warplans_S16_Legendary": {"name": "Legendary Addition", "desc": "Higher Legendary drop chance."},
        },
        "war_plans_seasonal": [
            {"tree": "Warplans_General", "name": "War Plan Tactics"},
            {"tree": "Warplans_Helltide", "name": "Helltide"},
            {"tree": "Warplans_Seasonal_General", "name": "Tyrael's Boons"},
        ],
        "skill_trees": {
            "Warplans_General": {"10": {"power": "Warplans_General_Jewel", "max_ranks": 3}},
            "Warplans_Helltide": {"20": {"power": "Warplans_Helltide_1", "max_ranks": 1}},
            "Warplans_Seasonal_General": {
                "30": {"power": "Warplans_S16_Curious", "max_ranks": 1},
                "31": {"power": "Warplans_S16_Legendary", "max_ranks": 3},
            },
        },
    }

    # Verify all 8 classes' specializations decode cleanly
    rogue_spec = _extract_maxroll_specialization({"specialization": "Rogue_Talent_Mechanic_T1_N2"}, "Rogue", lu)
    assert rogue_spec and rogue_spec["choices"][0]["name"] == "Preparation"

    sorc_spec = _extract_maxroll_specialization(
        {"enchants": ["Sorcerer_Enchantment_Meteor", "X1_Sorcerer_Familiar_Enchantment"]}, "Sorcerer", lu
    )
    assert sorc_spec and [c["name"] for c in sorc_spec["choices"]] == ["Meteor", "Familiar"]

    druid_spec = _extract_maxroll_specialization(
        {"spiritBoons": ["Druid_Passive_Deer_01", "Druid_Passive_Deer_02", "Druid_Passive_Wolf_02"]}, "Druid", lu
    )
    assert druid_spec and any(c["slot"] == "Deer" and c["is_bonded"] for c in druid_spec["choices"])
    assert any(c["slot"] == "Wolf" and not c["is_bonded"] for c in druid_spec["choices"])

    necro_spec = _extract_maxroll_specialization(
        {"minionUpgrades": ["Necromancer_SkeletonWarrior_Defender_Passive_UpgradeA", "Necromancer_Golem_Blood_Passive_Sacrifice"]},
        "Necromancer",
        lu,
    )
    assert necro_spec and necro_spec["choices"][0]["name"] == "Defender (Upgrade A)"
    assert necro_spec["choices"][1]["name"] == "Blood (Sacrifice)"

    sb_spec = _extract_maxroll_specialization(
        {"animalSpirits": ["spiritborn_eagle_sun_passive_alternate", "spiritborn_jaguar_moon_passive"]}, "Spiritborn", lu
    )
    assert sb_spec and [c["name"] for c in sb_spec["choices"]] == ["Eagle", "Jaguar"]

    pal_spec = _extract_maxroll_specialization({"oath": "Paladin_Oath_Angel"}, "Paladin", lu)
    assert pal_spec and pal_spec["choices"][0]["name"] == "Disciple"

    wl_spec = _extract_maxroll_specialization(
        {"warlockShard": "Warlock_ClassMechanic_Legion", "warlockFragment": "Warlock_ClassMechanic_Legion_A"},
        "Warlock",
        lu,
    )
    assert wl_spec and [c["name"] for c in wl_spec["choices"]] == ["Legion Shard", "Spawn Fragment"]

    barb_spec = _extract_maxroll_specialization(
        {"technique": "Barbarian_WeaponExpertise_2HPolearm", "arsenal": {"Barbarian_Whirlwind": "slash"}},
        "Barbarian",
        lu,
    )
    assert barb_spec and barb_spec["choices"][0]["name"] == "Polearm Expertise"
    assert barb_spec["weapon_assignments"]["Whirlwind"] == "Slash"

    # Activity trees sorted: Seasonal FIRST, Tactics SECOND, Activity THIRD
    act_trees = _extract_maxroll_activity_trees({"warPlans": [[10, 10], [20], [30, 31, 31, 31]]}, lu)
    assert [t["category"] for t in act_trees] == ["seasonal", "tactics", "activity"]
    assert act_trees[0]["name"] == "Tyrael's Boons" and act_trees[0]["total_points"] == 4
    assert [(n["name"], n["points"], n["max_points"]) for n in act_trees[0]["nodes"]] == [
        ("Curious Addition", 1, 1),
        ("Legendary Addition", 3, 3),
    ]

    # YAML round-trip through load_build_profile
    yml = tmp_path / "rogue_spec_act.yaml"
    yml.write_text(
        yaml.safe_dump(
            {
                "id": "rogue_spec_act",
                "name": "Rogue Spec & Activity",
                "class": "Rogue",
                "specialization": rogue_spec,
                "activity_trees": act_trees,
                "slots": {},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    loaded = load_build_profile(yml)
    assert loaded.specialization is not None and loaded.specialization.choices[0].name == "Preparation"
    assert len(loaded.activity_trees) == 3 and loaded.activity_trees[0].name == "Tyrael's Boons"


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget test")
def test_f4_specialization_and_seasonal_activity_tree_ui(tmp_path: Path):
    from PySide6.QtWidgets import QApplication
    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow

    app = QApplication.instance() or QApplication([])
    prog = ProgressStore(tmp_path / "prog.json")

    build = BuildProfile(
        id="rogue_s16_ui",
        name="Dance of Knives S16",
        class_name="Rogue",
        skills=SkillBuildSpec(
            skill_bar=["Dance of Knives", "Shadow Step"],
            allocations=[SkillAllocation(name="Dance of Knives", cluster="Combat", points=5, max_points=5)],
        ),
        specialization=ClassSpecializationSpec(
            system_name="Rogue Specialization",
            choices=[SpecializationChoice(slot="Specialization", name="Preparation", detail="Spend 75 Energy to reduce Ultimate CD.")],
        ),
        activity_trees=[
            ActivityTreeSpec(
                id="Warplans_Seasonal_General",
                name="Tyrael's Boons",
                category="seasonal",
                total_points=4,
                nodes=[
                    ActivityNodeAlloc(order=1, name="Curious Addition", points=1, max_points=1, description="Unlock rewards."),
                    ActivityNodeAlloc(order=2, name="Legendary Addition", points=3, max_points=3, description="More Legendaries."),
                ],
            ),
            ActivityTreeSpec(
                id="Warplans_Helltide",
                name="Helltide",
                category="activity",
                total_points=1,
                nodes=[ActivityNodeAlloc(order=1, name="Hellmouth", points=1, max_points=1, description="Extra Hellmouths.")],
            ),
        ],
    )

    win = SkillTreeHelperWindow(progress=prog, dlc_config=DlcConfig(), lang="tr")
    win.set_context(build, DlcConfig(), "tr")
    win.show()
    app.processEvents()

    # Switch to Tab 2 (Seasonal & Activity) -> Tyrael's Boons + 2 Season Blessing modes + Helltide = 4
    win._tabs.setCurrentIndex(2)
    app.processEvents()
    assert win._act_combo.count() == 4
    assert "Curious Addition" in win._act_hero_title.text()

    # Click Done -> advances to Legendary Addition & persists in ProgressStore
    win._on_mark_next_activity_done()
    app.processEvents()
    assert "Legendary Addition" in win._act_hero_title.text()
    assert prog.get_activity_nodes_done("rogue_s16_ui", "Warplans_Seasonal_General") == {"Curious Addition"}

    # Undo steps back to Curious Addition
    win._on_undo_last_activity()
    app.processEvents()
    assert "Curious Addition" in win._act_hero_title.text()
    assert prog.get_activity_nodes_done("rogue_s16_ui", "Warplans_Seasonal_General") == set()

    # Index 1 is Season Blessings (Smoldering Ashes priority) -> Urn of Tyrael's Blessing is #1
    win._act_combo.setCurrentIndex(1)
    app.processEvents()
    assert "Urn of Tyrael" in win._act_hero_title.text()
    assert win._act_tip_lbl.isVisible()

    # Switch activity tree to Helltide (index 3)
    win._act_combo.setCurrentIndex(3)
    app.processEvents()
    assert "Hellmouth" in win._act_hero_title.text()
    assert not win._act_tip_lbl.isVisible()

    win.hide()
    win.close()
    win.deleteLater()
    app.processEvents()


def test_dynamic_skill_combo_progression_and_rotation_extraction(tmp_path: Path):
    from d4companion.builds import (
        ClassSpecializationSpec,
        SpecializationChoice,
        recommend_skill_combo,
    )
    from d4companion.builds.maxroll_importer import _extract_maxroll_rotation

    # 1. Rotation extraction from Endgame <ul> HTML selects variant matching skill_bar
    endgame_html = """
    <h2 id="skills-header">Skills</h2>
    <ul>
      <li>Always spin with Whirlwind and cast Call of the Ancients on elites.</li>
      <li>Use Lunging Strike when Fury is low.</li>
    </ul>
    <ul>
      <li>Always spin with Whirlwind and cast Wrath of the Berserker on cooldown.</li>
      <li>Maintain Rallying Cry and War Cry buffs and pop Iron Skin for Barrier.</li>
    </ul>
    <h2 id="paragon-header">Paragon</h2>
    """
    rot_end = _extract_maxroll_rotation(
        endgame_html,
        skill_bar=["Iron Skin", "Whirlwind", "Rallying Cry", "Challenging Shout", "War Cry", "Wrath of the Berserker"],
        all_skill_names={"Whirlwind", "Wrath of the Berserker", "Rallying Cry", "War Cry", "Iron Skin", "Lunging Strike"},
    )
    assert len(rot_end) == 2
    assert any("Wrath of the Berserker" in r for r in rot_end)

    # 2. Rotation extraction from Leveling milestone HTML
    lvl_html = """
    <h2 id="skill-tree-progression-header">Skill Tree Progression</h2>
    <p>Follow the progression below.</p>
    <h3>Poison Imbuement</h3>
    <p>Poison Imbuement adds huge damage and Star Shards spreads it with Dance of Knives.</p>
    <h2 id="mercenaries-header">Mercenaries</h2>
    """
    rot_lvl = _extract_maxroll_rotation(
        lvl_html,
        skill_bar=["Shadow Step", "Dash", "Shadow Clone", "Dance of Knives", "Dark Shroud", "Poison Imbuement"],
        all_skill_names={"Blade Shift", "Dance of Knives", "Poison Imbuement"},
    )
    assert len(rot_lvl) == 1
    assert "Poison Imbuement" in rot_lvl[0]

    # 3. Progressive Rogue combo (Lv 2 -> Lv 5 -> Lv 16 with Combo Points & Star Shards -> Full Bar)
    rogue = BuildProfile(
        id="rogue_combo_test",
        name="Dance of Knives Rogue",
        class_name="Rogue",
        specialization=ClassSpecializationSpec(
            system_name="Rogue Specialization",
            choices=[SpecializationChoice(slot="Specialization", name="Combo Points")],
        ),
        skills=SkillBuildSpec(
            skill_bar=["Shadow Step", "Dash", "Shadow Clone", "Dance of Knives", "Dark Shroud", "Poison Imbuement"],
            allocations=[
                SkillAllocation(name="Blade Shift", cluster="Basic", points=1, kind="active"),
                SkillAllocation(name="Dance of Knives", cluster="Agility", points=5, kind="active"),
                SkillAllocation(name="Dash", cluster="Agility", points=1, kind="active"),
                SkillAllocation(name="Shadow Step", cluster="Agility", points=1, kind="active"),
                SkillAllocation(name="Dark Shroud", cluster="Subterfuge", points=1, kind="active"),
                SkillAllocation(name="Poison Imbuement", cluster="Imbuement", points=1, kind="active"),
                SkillAllocation(name="Shadow Clone", cluster="Ultimate", points=1, kind="active"),
            ],
            rotation=rot_lvl,
        ),
    )

    # Lv 2: only Blade Shift unlocked
    c_lv2 = recommend_skill_combo(
        rogue,
        unlocked_skills={"Blade Shift"},
        next_unlock_hint=("Dance of Knives", "Lv 3"),
        current_level=2,
        lang="en",
    )
    assert c_lv2 is not None and c_lv2.is_partial
    assert [s.skill for s in c_lv2.combo_steps] == ["Blade Shift"]
    assert "Dance of Knives" in c_lv2.next_unlock_text

    # Lv 5 (before Lv 15 Combo Points): Blade Shift -> Dance of Knives (Resource tag, not x3 Combo)
    c_lv5 = recommend_skill_combo(
        rogue,
        unlocked_skills={"Blade Shift", "Dance of Knives"},
        next_unlock_hint=("Poison Imbuement", "Lv 13"),
        current_level=5,
        lang="en",
    )
    assert c_lv5 is not None and c_lv5.is_partial
    assert [s.skill for s in c_lv5.combo_steps] == ["Blade Shift", "Dance of Knives"]
    assert c_lv5.combo_steps[0].tag == "Resource"

    # Lv 16 (Combo Points unlocked + Dark Shroud + Poison Imbuement + Star Shards):
    # Must order Dark Shroud -> Blade Shift (x3 Combo) -> Poison Imbuement -> Dance of Knives!
    c_lv16 = recommend_skill_combo(
        rogue,
        unlocked_skills={"Blade Shift", "Dance of Knives", "Dark Shroud", "Poison Imbuement", "Dash"},
        unlocked_upgrades={"Dance of Knives": {"Star Shards"}},
        current_level=16,
        lang="en",
    )
    assert c_lv16 is not None and c_lv16.is_partial
    assert [s.skill for s in c_lv16.combo_steps] == [
        "Dark Shroud",
        "Blade Shift",
        "Poison Imbuement",
        "Dance of Knives",
    ]
    assert "Combo" in c_lv16.combo_steps[1].tag
    assert "Star Shards" in c_lv16.synergy_tip
    assert [s.skill for s in c_lv16.reactive_skills] == ["Dash"]

    # 4. Multi-class sanity: Sorcerer Hydra + Necromancer Minions
    sorc = BuildProfile(
        id="sorc_combo",
        name="Hydra Sorc",
        class_name="Sorcerer",
        skills=SkillBuildSpec(skill_bar=["Hydra", "Meteor", "Teleport", "Ice Armor", "Inferno"]),
    )
    cs = recommend_skill_combo(sorc, lang="en")
    assert cs is not None and [s.skill for s in cs.combo_steps] == ["Ice Armor", "Hydra", "Meteor"]
    assert [s.skill for s in cs.boss_burst] == ["Inferno"]
    assert [s.skill for s in cs.reactive_skills] == ["Teleport"]

    necro = BuildProfile(
        id="necro_combo",
        name="Minion Necro",
        class_name="Necromancer",
        skills=SkillBuildSpec(skill_bar=["Sever", "Iron Maiden", "Corpse Tendrils", "Army of the Dead", "Golem", "Blood Mist"]),
    )
    cn = recommend_skill_combo(necro, lang="en")
    assert cn is not None
    cn_names = [s.skill for s in cn.combo_steps]
    assert cn_names.index("Corpse Tendrils") < cn_names.index("Sever")
    assert [s.skill for s in cn.boss_burst] == ["Army of the Dead"]
    assert [s.skill for s in cn.reactive_skills] == ["Blood Mist"]


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget test")
def test_f4_live_combo_updates_with_current_skills_ui(tmp_path: Path):
    from PySide6.QtWidgets import QApplication

    from d4companion.builds import ClassSpecializationSpec, SpecializationChoice
    from d4companion.data import DlcConfig
    from d4companion.overlay.control_center import _render_build_preview
    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
    from d4companion.state import ProgressStore

    app = QApplication.instance() or QApplication([])
    prog = ProgressStore(tmp_path / "prog_combo_ui.json")

    build = BuildProfile(
        id="rogue_combo_ui",
        name="Dance of Knives Rogue",
        class_name="Rogue",
        specialization=ClassSpecializationSpec(
            system_name="Rogue Specialization",
            choices=[SpecializationChoice(slot="Specialization", name="Combo Points")],
        ),
        skills=SkillBuildSpec(
            skill_bar=["Shadow Step", "Dash", "Shadow Clone", "Dance of Knives", "Dark Shroud", "Poison Imbuement"],
            allocations=[
                SkillAllocation(name="Blade Shift", cluster="Basic", points=1, kind="active"),
                SkillAllocation(name="Dance of Knives", cluster="Agility", points=5, kind="active"),
                SkillAllocation(name="Dash", cluster="Agility", points=1, kind="active"),
                SkillAllocation(name="Dark Shroud", cluster="Subterfuge", points=1, kind="active"),
                SkillAllocation(name="Poison Imbuement", cluster="Imbuement", points=1, kind="active"),
                SkillAllocation(name="Shadow Clone", cluster="Ultimate", points=1, kind="active"),
            ],
            phases=[
                SkillPhase(
                    name="Leveling 1-30",
                    steps=[
                        SkillStep(step=1, skill="Blade Shift", cluster="Basic", action="active", rank=1, max_rank=1),
                        SkillStep(step=2, skill="Dance of Knives", cluster="Agility", action="active", rank=1, max_rank=5),
                        SkillStep(step=3, skill="Dash", cluster="Agility", action="active", rank=1, max_rank=1),
                        SkillStep(step=4, skill="Dark Shroud", cluster="Subterfuge", action="active", rank=1, max_rank=1),
                        SkillStep(step=5, skill="Poison Imbuement", cluster="Imbuement", action="active", rank=1, max_rank=1),
                        SkillStep(
                            step=6,
                            skill="Dance of Knives",
                            cluster="Agility",
                            action="upgrade",
                            upgrade_name="Star Shards",
                        ),
                        SkillStep(step=7, skill="Shadow Clone", cluster="Ultimate", action="active", rank=1, max_rank=1),
                    ],
                )
            ],
            rotation=[
                "Poison Imbuement adds huge damage and Star Shards spreads it with Dance of Knives."
            ],
        ),
    )

    win = SkillTreeHelperWindow(progress=prog, dlc_config=DlcConfig(), lang="en")
    win.set_context(build, DlcConfig(), "en")
    win.show()
    app.processEvents()

    # Initially 0 steps checked -> Full Bar combo visible
    assert win._combo_card.isVisible()
    assert win._last_combo is not None and not win._last_combo.is_partial
    assert "Dark Shroud" in win._combo_chain_lbl.text()
    assert not win._btn_combo_mode.isVisible()

    # Check step 1 (Blade Shift) + step 2 (Dance of Knives) -> Combo updates LIVE to ONLY unlocked skills!
    win._on_mark_next_done()
    win._on_mark_next_done()
    app.processEvents()
    assert win._last_combo is not None and win._last_combo.is_partial
    assert [s.skill for s in win._last_combo.combo_steps] == ["Blade Shift", "Dance of Knives"]
    assert "Dark Shroud" not in win._combo_chain_lbl.text()
    assert "Dash" in win._combo_meta_lbl.text()
    assert win._btn_combo_mode.isVisible()

    # Toggle to Full Combo and back to Current Only
    win._on_toggle_combo_mode()
    app.processEvents()
    assert win._last_combo is not None and not win._last_combo.is_partial
    assert "Poison Imbuement" in win._combo_chain_lbl.text()
    win._on_toggle_combo_mode()
    app.processEvents()
    assert win._last_combo is not None and win._last_combo.is_partial

    # Advance through step 6 (Dark Shroud + Poison Imbuement + Star Shards unlocked)
    for _ in range(4):
        win._on_mark_next_done()
    app.processEvents()
    assert win._last_combo is not None
    assert [s.skill for s in win._last_combo.combo_steps] == [
        "Dark Shroud",
        "Blade Shift",
        "Poison Imbuement",
        "Dance of Knives",
    ]
    assert "Star Shards" in win._combo_tip_lbl.text()

    # Verify Control Center build preview renders both Combo AND Season Blessings priority cleanly in EN and TR
    prev_en = _render_build_preview(build, "en", dlc_config=DlcConfig())
    prev_tr = _render_build_preview(build, "tr", dlc_config=DlcConfig())
    assert "Best Skill Combo" in prev_en and "Poison Imbuement" in prev_en
    assert "En İyi Yetenek Kombosu" in prev_tr and "Dance of Knives" in prev_tr
    assert "Urn of Tyrael" in prev_en and "Season Blessings" in prev_en
    assert "Sezon Lütufları" in prev_tr and "Urn of Masterworking" in prev_tr

    win.hide()
    win.close()
    win.deleteLater()
    app.processEvents()


def test_season_blessings_priorities_leveling_vs_endgame():
    from d4companion.data import build_season_blessing_trees, resolve_blessing_profile_for_build

    lvl_build = BuildProfile(
        id="rogue_lvl",
        name="Dance of Knives Leveling Rogue",
        class_name="Rogue",
        description="Imported from Maxroll (Leveling 1 - 70 variant)",
    )
    end_build = BuildProfile(
        id="barb_end",
        name="Whirlwind Barbarian Endgame",
        class_name="Barbarian",
        description="Imported from Maxroll (Endgame variant)",
    )

    p_lvl = resolve_blessing_profile_for_build(lvl_build, lang="en")
    p_end = resolve_blessing_profile_for_build(end_build, lang="en")
    assert p_lvl.mode == "leveling" and p_lvl.total_ashes == 20
    assert [e.name for e in p_lvl.entries] == [
        "Urn of Tyrael's Blessing",
        "Urn of Reclamation",
        "Urn of Ancestral Whispers",
        "Urn of Masterworking",
        "Urn of Glyphs",
    ]
    assert p_end.mode == "endgame" and p_end.total_ashes == 20
    assert [e.name for e in p_end.entries] == [
        "Urn of Tyrael's Blessing",
        "Urn of Masterworking",
        "Urn of Glyphs",
        "Urn of Ancestral Whispers",
        "Urn of Reclamation",
    ]

    trees_lvl = build_season_blessing_trees(lvl_build, lang="tr")
    assert len(trees_lvl) == 2
    assert trees_lvl[0].id == "Season16_Blessings_Leveling" and trees_lvl[0].category == "blessings"
    assert trees_lvl[1].id == "Season16_Blessings_Endgame"


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget test")
def test_control_center_is_non_modal_and_helpers_stay_interactive(tmp_path: Path):
    import shutil
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from d4companion.overlay.app import CompanionController

    app = QApplication.instance() or QApplication([])

    d4_dir = tmp_path / "d4_builds"
    p2_dir = tmp_path / "poe2_builds"
    d4_dir.mkdir()
    p2_dir.mkdir()
    shutil.copy(BUILDS_DIR / "barbarian_earthquake_berserker.yaml", d4_dir / "01_barb.yaml")
    shutil.copy(ROOT / "builds" / "poe2" / "ranger_lightning_arrow_deadeye.yaml", p2_dir / "01_ranger.yaml")

    ctrl = CompanionController(
        app=app,
        builds_dir=d4_dir,
        poe2_builds_dir=p2_dir,
        ledger_path=tmp_path / "gear.json",
        settings_path=tmp_path / "settings.json",
        lang="en",
    )

    # Opening Control Center must NOT block or enter an application-modal loop
    ctrl.open_control_center(initial_page=0)
    app.processEvents()
    cc = ctrl._control_center
    assert cc is not None and cc.isVisible()
    assert not cc.isModal()
    assert cc.windowModality() == Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None

    # Open Skill Helper & Paragon Helper while Control Center is open — both must remain fully interactive!
    ctrl.toggle_skill_helper()
    ctrl.toggle_paragon_helper()
    app.processEvents()
    assert ctrl.skill_helper.isVisible()
    assert ctrl.paragon_helper.isVisible()

    # Interact with Skill Helper slider, tab switch, and close while Control Center stays open
    ctrl.skill_helper._opacity.setValue(72)
    ctrl.skill_helper._tabs.setCurrentIndex(1)
    app.processEvents()
    assert ctrl.skill_helper.windowOpacity() == pytest.approx(0.72, abs=0.02)
    assert ctrl.skill_helper._tabs.currentIndex() == 1
    assert ctrl.skill_helper.close()
    app.processEvents()
    assert not ctrl.skill_helper.isVisible()
    assert cc.isVisible()

    # Interact with Paragon Helper slider and close while Control Center stays open
    ctrl.paragon_helper._opacity.setValue(80)
    app.processEvents()
    assert ctrl.paragon_helper.windowOpacity() == pytest.approx(0.80, abs=0.02)
    assert ctrl.paragon_helper.close()
    app.processEvents()
    assert not ctrl.paragon_helper.isVisible()
    assert cc.isVisible()

    # Re-opening Control Center reuses the existing non-modal window and switches page cleanly
    ctrl.open_control_center(initial_page=1)
    app.processEvents()
    assert ctrl._control_center is cc
    assert cc._current_page == 1

    # Closing Control Center clears the controller reference cleanly
    cc.close()
    app.processEvents()
    assert ctrl._control_center is None

    ctrl._event_timer.stop()
    ctrl._game_detect_timer.stop()
    ctrl.tray.hide()


def test_leveling_stage_ip_trap_fix_upgrade_deltas_and_source_url(tmp_path: Path):
    from d4companion.builds import (
        AffixPriority,
        SlotRules,
        StageConfig,
        compare_items,
        evaluate_item,
        extract_build_source_url,
    )
    from d4companion.models import Affix, Item

    # 1. Existing saved YAML without 'leveling' stage gets 'leveling' auto-synthesized at index 0
    barb = load_build_profile(BUILDS_DIR / "barbarian_earthquake_berserker.yaml")
    assert "leveling" in barb.stages
    assert next(iter(barb.stages.keys())) == "leveling"
    assert barb.stages["leveling"].min_item_power == 0

    # 2. Level 36 Pants (IP 284) with 3 matching affixes:
    #    - Endgame IP floor (750): SALVAGE with accurate IP-gate headline (NOT 'Only 3/3 desired affixes')
    #    - Leveling stage (min_item_power=0): KEEP!
    rogue_lvl = BuildProfile(
        id="rogue_lvl_ip_test",
        name="Dance of Knives Leveling Rogue",
        class_name="Rogue",
        description="Imported from Maxroll (Leveling 1 - 70 variant): https://maxroll.gg/d4/build-guides/dance-of-knives-rogue-leveling-guide",
        min_item_power=750,
        stages={
            "leveling": StageConfig(id="leveling", label="Leveling (Lv 1-60)", min_item_power=0, min_rarity="rare", min_matches_keep=2, min_ga=0, ignore_uniques=True),
            "endgame": StageConfig(id="endgame", label="Endgame", min_item_power=800, min_rarity="legendary", min_matches_keep=3, min_ga=1),
        },
        slots={
            "pants": SlotRules(
                slot="pants",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("dexterity", "core", display_name="Dexterity"),
                    AffixPriority("maximum_life", "core", display_name="Maximum Life"),
                    AffixPriority("armor", "high", display_name="Armor"),
                ],
            )
        },
    )
    pants = Item(
        name="EXCEPTIONAL LEGGINGS",
        rarity="legendary",
        slot="pants",
        item_type="Legendary Pants",
        item_power=284,
        affixes=[
            Affix("dexterity", "Dexterity", "+14 Dexterity", value=14.0),
            Affix("maximum_life", "Maximum Life", "+98 Maximum Life", value=98.0),
            Affix("armor", "Armor", "+200 Armor", value=200.0),
        ],
    )
    ev_strict = evaluate_item(pants, rogue_lvl, lang="en")
    assert ev_strict.verdict == "SALVAGE"
    assert "Good affixes (3/3)" in ev_strict.headline and "284" in ev_strict.headline

    ev_lvl = evaluate_item(pants, rogue_lvl.with_stage("leveling"), lang="en")
    assert ev_lvl.verdict == "KEEP"

    # 3. Item Power tie-breaker (+60 IP with same matched affixes -> UPGRADE + prominent Item Power delta)
    eq_pants = Item(
        name="OLD LEGGINGS",
        rarity="rare",
        slot="pants",
        item_type="Rare Pants",
        item_power=220,
        is_equipped=True,
        affixes=[
            Affix("dexterity", "Dexterity", "+14 Dexterity", value=14.0),
            Affix("maximum_life", "Maximum Life", "+98 Maximum Life", value=98.0),
            Affix("armor", "Armor", "+200 Armor", value=200.0),
        ],
    )
    cmp_res = compare_items(pants, eq_pants, rogue_lvl.with_stage("leveling"), lang="en")
    assert cmp_res.status == "UPGRADE"
    assert any("Item Power: +64" in d for d in cmp_res.deltas)

    # 4. Source URL extraction for 1-Click Refresh
    assert (
        extract_build_source_url(rogue_lvl)
        == "https://maxroll.gg/d4/build-guides/dance-of-knives-rogue-leveling-guide"
    )
    assert extract_build_source_url(barb) is None


@pytest.mark.skipif(sys.platform != "win32", reason="PySide6 Windows widget test")
def test_f4_mini_mode_layout_persistence_and_control_center_stage_refresh(tmp_path: Path):
    from PySide6.QtWidgets import QApplication

    from d4companion.builds import StageConfig
    from d4companion.data import DlcConfig
    from d4companion.overlay.control_center import ControlCenterDialog
    from d4companion.overlay.paragon_helper import ParagonHelperWindow
    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
    from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings

    app = QApplication.instance() or QApplication([])
    prog = ProgressStore(tmp_path / "prog_mini.json")
    settings_path = tmp_path / "user_settings_mini.json"
    settings = UserSettings.load(settings_path)

    build = BuildProfile(
        id="rogue_mini_ui",
        name="Dance of Knives Leveling Rogue",
        class_name="Rogue",
        description="Imported from Maxroll: https://maxroll.gg/d4/build-guides/dance-of-knives-rogue-leveling-guide",
        stages={
            "leveling": StageConfig(id="leveling", label="Leveling (Lv 1-60)", min_item_power=0, min_rarity="rare", min_matches_keep=2),
            "endgame": StageConfig(id="endgame", label="Endgame", min_item_power=800, min_rarity="legendary", min_matches_keep=3, min_ga=1),
        },
        skills=SkillBuildSpec(
            skill_bar=["Shadow Step", "Dash", "Shadow Clone", "Dance of Knives", "Dark Shroud", "Poison Imbuement"],
            phases=[
                SkillPhase(
                    name="Getting Started",
                    steps=[
                        SkillStep(step=1, skill="Blade Shift", cluster="Basic", action="active", rank=1, max_rank=1),
                        SkillStep(step=2, skill="Dance of Knives", cluster="Agility", action="active", rank=1, max_rank=5),
                        SkillStep(step=3, skill="Dash", cluster="Agility", action="active", rank=1, max_rank=1),
                    ],
                )
            ],
        ),
    )

    def _save_lo(key: str, lo: dict[str, int]) -> None:
        settings.window_layouts[key] = dict(lo)
        settings.save(settings_path)

    win = SkillTreeHelperWindow(
        progress=prog,
        dlc_config=DlcConfig(),
        lang="en",
        on_layout_changed=lambda lo: _save_lo("skill_helper", lo),
    )
    win.set_context(build, DlcConfig(), "en")
    win.show()
    app.processEvents()

    # Toggle Mini Combat Bar -> shrinks cleanly, hides tabs, shows Next Skill + Combo
    win.set_mini_mode(True)
    app.processEvents()
    assert win.is_mini_mode
    assert win._mini_panel.isVisible()
    assert not win._tabs.isVisible()
    assert win.height() <= 230
    assert "Blade Shift" in win._mini_next_lbl.text()

    # Clicking Next inside Mini Mode advances step & updates Mini Combo live
    win._on_mark_next_done()
    app.processEvents()
    assert "Dance of Knives" in win._mini_next_lbl.text()

    # Adjust opacity & save layout -> reload UserSettings -> restore on fresh window!
    win._opacity.setValue(82)
    win.move(90, 110)
    win._schedule_layout_save(immediate=True)
    reloaded = UserSettings.load(settings_path)
    assert reloaded.window_layouts["skill_helper"]["opacity"] == 82
    assert reloaded.window_layouts["skill_helper"]["mini"] == 1

    win2 = SkillTreeHelperWindow(progress=prog, dlc_config=DlcConfig(), lang="en")
    win2.set_context(build, DlcConfig(), "en")
    win2.apply_saved_layout(reloaded.window_layouts["skill_helper"])
    assert win2.is_mini_mode
    assert win2._opacity.value() == 82
    win2.set_mini_mode(False)
    assert not win2.is_mini_mode and win2.height() >= 480

    # Paragon helper layout save/restore
    pwin = ParagonHelperWindow(
        progress=prog,
        lang="en",
        on_layout_changed=lambda lo: _save_lo("paragon_helper", lo),
    )
    pwin._opacity.setValue(77)
    pwin._schedule_layout_save(immediate=True)
    reloaded2 = UserSettings.load(settings_path)
    assert reloaded2.window_layouts["paragon_helper"]["opacity"] == 77

    # Control Center top-bar Stage dropdown + Refresh button state
    bdir = tmp_path / "cc_builds"
    bdir.mkdir()
    (bdir / "01_rogue.yaml").write_text(
        "schema_version: '1.2'\nid: rogue_mini_ui\nname: Dance of Knives Leveling Rogue\nclass: Rogue\n"
        "description: 'Imported from Maxroll: https://maxroll.gg/d4/build-guides/dance-of-knives-rogue-leveling-guide'\n"
        "slots:\n  helm:\n    affixes:\n      - key: dexterity\n",
        encoding="utf-8",
    )
    stage_hits: list[str | None] = []
    cc = ControlCenterDialog(
        builds_dir=bdir,
        active_build=build.with_stage("leveling"),
        dlc_config=DlcConfig(),
        progress=prog,
        ledger=GearLedger(tmp_path / "g.json"),
        town_checklist=TownChecklist(),
        lang="en",
        initial_page=1,
        on_set_stage=lambda s: stage_hits.append(s),
    )
    assert hasattr(cc, "_stage_cb") and cc._stage_cb.currentData() == "leveling"
    assert hasattr(cc, "_btn_refresh_build") and cc._btn_refresh_build.isEnabled()
    cc._stage_cb.setCurrentIndex(2)  # switch to 'endgame'
    app.processEvents()
    assert stage_hits == ["endgame"]

    for w in (win, win2, pwin, cc):
        w.hide()
        w.close()
        w.deleteLater()
    app.processEvents()
