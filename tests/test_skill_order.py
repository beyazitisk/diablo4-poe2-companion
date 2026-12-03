from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from d4companion.builds import (
    BuildProfile,
    SkillAllocation,
    SkillBuildSpec,
    SkillPhase,
    SkillStep,
    generate_smart_skill_order,
    load_build_profile,
)
from d4companion.builds.maxroll_importer import _extract_maxroll_skills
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
