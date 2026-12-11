from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from d4companion.paths import get_runtime_root

_DEFAULT_PROGRESS_PATH = get_runtime_root() / "character_progress.json"

DEFAULT_WAR_PLAN_ORDER: tuple[str, ...] = (
    "Helltide",
    "Nightmare Dungeon",
    "Tree of Whispers",
    "The Pit",
    "Lair Boss",
)


class ProgressStore:
    """Persists Skill Tree checkmarks, Paragon board progress, Pit Glyph levels, War Plan sequence, and Boss Mats."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or _DEFAULT_PROGRESS_PATH
        self._data: dict[str, Any] = {
            "builds": {},
            "setup_checklist": [],
            "milestones": [],
            "poe2_campaign_bonuses": [],
            "poe2_milestones": [],
            "poe2_builds": {},
            "war_plan_sequence": [
                {"activity": name, "done": False} for name in DEFAULT_WAR_PLAN_ORDER
            ],
            "boss_mat_counts": {},
        }
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data["builds"] = dict(raw.get("builds") or {})
                self._data["setup_checklist"] = list(raw.get("setup_checklist") or [])
                self._data["milestones"] = list(raw.get("milestones") or [])
                self._data["poe2_campaign_bonuses"] = list(raw.get("poe2_campaign_bonuses") or [])
                self._data["poe2_milestones"] = list(raw.get("poe2_milestones") or [])
                self._data["poe2_builds"] = dict(raw.get("poe2_builds") or {})
                raw_wp = raw.get("war_plan_sequence")
                if isinstance(raw_wp, list) and raw_wp:
                    self._data["war_plan_sequence"] = [
                        {"activity": str(s.get("activity") or ""), "done": bool(s.get("done"))}
                        for s in raw_wp
                        if isinstance(s, dict) and s.get("activity")
                    ]
                raw_bm = raw.get("boss_mat_counts")
                if isinstance(raw_bm, dict):
                    self._data["boss_mat_counts"] = {
                        str(k): max(0, int(v)) for k, v in raw_bm.items()
                    }
        except Exception:
            pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _build_entry(self, build_id: str) -> dict[str, Any]:
        builds = self._data.setdefault("builds", {})
        entry = builds.setdefault(
            build_id,
            {"checked_skills": [], "completed_boards": [], "glyph_levels": {}},
        )
        return entry

    # --- Skill Tree progress ---
    def get_checked_skills(self, build_id: str) -> set[str]:
        return set(self._build_entry(build_id).get("checked_skills") or [])

    def set_skill_checked(self, build_id: str, skill_name: str, checked: bool) -> None:
        cur = self.get_checked_skills(build_id)
        if checked:
            cur.add(skill_name)
        else:
            cur.discard(skill_name)
        self._build_entry(build_id)["checked_skills"] = sorted(cur)
        self._save()

    def reset_skills(self, build_id: str) -> None:
        entry = self._build_entry(build_id)
        entry["checked_skills"] = []
        entry["step_progress"] = {}
        self._save()

    # --- Step-by-Step Leveling Skill Order progress (per build + phase) ---
    def get_skill_steps_done(self, build_id: str, phase: str = "default") -> set[int]:
        sp = self._build_entry(build_id).get("step_progress") or {}
        return {int(x) for x in (sp.get(phase) or [])}

    def set_skill_step_done(self, build_id: str, step_num: int, done: bool, phase: str = "default") -> None:
        sp = self._build_entry(build_id).setdefault("step_progress", {})
        cur = {int(x) for x in (sp.get(phase) or [])}
        if done:
            cur.add(int(step_num))
        else:
            cur.discard(int(step_num))
        sp[phase] = sorted(cur)
        self._save()

    def set_skill_steps_upto(self, build_id: str, upto_step: int, phase: str = "default") -> None:
        """Mark steps 1..upto_step done (handy when jumping straight to your current character level)."""
        sp = self._build_entry(build_id).setdefault("step_progress", {})
        sp[phase] = list(range(1, max(0, int(upto_step)) + 1))
        self._save()

    def reset_skill_steps(self, build_id: str, phase: str | None = None) -> None:
        entry = self._build_entry(build_id)
        if phase is None:
            entry["step_progress"] = {}
        else:
            sp = entry.setdefault("step_progress", {})
            sp[phase] = []
        self._save()

    # --- Seasonal & Activity Tree Progression (War Plans / Tyrael's Boons) ---
    def get_activity_nodes_done(self, build_id: str, tree_id: str) -> set[str]:
        at = self._build_entry(build_id).get("activity_trees") or {}
        return set(at.get(tree_id) or [])

    def set_activity_node_done(self, build_id: str, tree_id: str, node_name: str, done: bool) -> None:
        at = self._build_entry(build_id).setdefault("activity_trees", {})
        cur = set(at.get(tree_id) or [])
        if done:
            cur.add(node_name)
        else:
            cur.discard(node_name)
        at[tree_id] = sorted(cur)
        self._save()

    def reset_activity_tree(self, build_id: str, tree_id: str | None = None) -> None:
        entry = self._build_entry(build_id)
        if tree_id is None:
            entry["activity_trees"] = {}
        else:
            at = entry.setdefault("activity_trees", {})
            at[tree_id] = []
        self._save()

    # --- Paragon board & Glyph levels ---
    def get_completed_boards(self, build_id: str) -> set[int]:
        return {int(x) for x in (self._build_entry(build_id).get("completed_boards") or [])}

    def set_board_completed(self, build_id: str, board_index: int, completed: bool) -> None:
        cur = self.get_completed_boards(build_id)
        if completed:
            cur.add(int(board_index))
        else:
            cur.discard(int(board_index))
        self._build_entry(build_id)["completed_boards"] = sorted(cur)
        self._save()

    def get_glyph_level(self, build_id: str, glyph_name: str) -> int:
        lvls = self._build_entry(build_id).get("glyph_levels") or {}
        return int(lvls.get(glyph_name, 1))

    def set_glyph_level(self, build_id: str, glyph_name: str, level: int) -> None:
        lvls = self._build_entry(build_id).setdefault("glyph_levels", {})
        lvls[glyph_name] = max(1, min(100, int(level)))
        self._save()

    def next_glyph_to_level(
        self,
        build_id: str,
        glyph_priority: list[str],
        lang: str = "en",
    ) -> tuple[str | None, str]:
        """Recommend the next Glyph to upgrade at the end of a Pit run (all to 15 -> all to 46 -> 100)."""
        if not glyph_priority:
            return None, ("Tanımlı Glyph yok." if lang == "tr" else "No glyphs defined.")
        levels = [(g, self.get_glyph_level(build_id, g)) for g in glyph_priority]
        for g, lv in levels:
            if lv < 15:
                msg = (
                    f"Önce {g} Glyph'ini Sv {lv} -> 15 yap (etki alanını büyütür)."
                    if lang == "tr"
                    else f"Push {g} (Lv {lv} -> 15) first to expand radius!"
                )
                return g, msg
        for g, lv in levels:
            if lv < 46:
                msg = (
                    f"{g} Glyph'ini Sv {lv} -> 46 yap (Legendary etki alanı ve x% hasar açılır)."
                    if lang == "tr"
                    else f"Push {g} (Lv {lv} -> 46) to unlock Legendary radius & x% damage bonus!"
                )
                return g, msg
        for g, lv in levels:
            if lv < 100:
                msg = (
                    f"Endgame Pit ölçeklemesi için {g} (Sv {lv} -> 100) yükselt."
                    if lang == "tr"
                    else f"Push {g} (Lv {lv} -> 100) for Endgame Pit scaling."
                )
                return g, msg
        return glyph_priority[0], ("Tüm Glyph'ler Sv 100 oldu!" if lang == "tr" else "All Glyphs are Level 100!")

    # --- Beginner Setup Checklist ---
    def get_setup_checklist_done(self) -> set[str]:
        return set(self._data.get("setup_checklist") or [])

    def set_setup_item_done(self, item_id: str, done: bool) -> None:
        cur = self.get_setup_checklist_done()
        if done:
            cur.add(item_id)
        else:
            cur.discard(item_id)
        self._data["setup_checklist"] = sorted(cur)
        self._save()

    # --- Level 1 -> 60 -> Torment 4 Progression Milestones ---
    def get_milestones_done(self) -> set[str]:
        return set(self._data.get("milestones") or [])

    def set_milestone_done(self, milestone_id: str, done: bool) -> None:
        cur = self.get_milestones_done()
        if done:
            cur.add(milestone_id)
        else:
            cur.discard(milestone_id)
        self._data["milestones"] = sorted(cur)
        self._save()

    # --- Path of Exile 2 Campaign Permanent Bonuses, Milestones & Step-by-Step Order ---
    def get_poe2_campaign_bonuses_done(self) -> set[str]:
        return set(self._data.get("poe2_campaign_bonuses") or [])

    def set_poe2_campaign_bonus_done(self, bonus_id: str, done: bool) -> None:
        cur = self.get_poe2_campaign_bonuses_done()
        if done:
            cur.add(bonus_id)
        else:
            cur.discard(bonus_id)
        self._data["poe2_campaign_bonuses"] = sorted(cur)
        self._save()

    def get_poe2_milestones_done(self) -> set[str]:
        return set(self._data.get("poe2_milestones") or [])

    def set_poe2_milestone_done(self, milestone_id: str, done: bool) -> None:
        cur = self.get_poe2_milestones_done()
        if done:
            cur.add(milestone_id)
        else:
            cur.discard(milestone_id)
        self._data["poe2_milestones"] = sorted(cur)
        self._save()

    def _poe2_build_entry(self, build_id: str) -> dict[str, Any]:
        builds = self._data.setdefault("poe2_builds", {})
        return builds.setdefault(build_id, {"checked_gems": [], "checked_nodes": [], "steps_done": []})

    def get_poe2_checked_gems(self, build_id: str) -> set[str]:
        return set(self._poe2_build_entry(build_id).get("checked_gems") or [])

    def set_poe2_gem_checked(self, build_id: str, gem_name: str, checked: bool) -> None:
        cur = self.get_poe2_checked_gems(build_id)
        if checked:
            cur.add(gem_name)
        else:
            cur.discard(gem_name)
        self._poe2_build_entry(build_id)["checked_gems"] = sorted(cur)
        self._save()

    def reset_poe2_gems(self, build_id: str) -> None:
        entry = self._poe2_build_entry(build_id)
        entry["checked_gems"] = []
        self._save()

    def get_poe2_steps_done(self, build_id: str) -> set[int]:
        return {int(x) for x in (self._poe2_build_entry(build_id).get("steps_done") or [])}

    def set_poe2_step_done(self, build_id: str, step_num: int, done: bool) -> None:
        cur = self.get_poe2_steps_done(build_id)
        if done:
            cur.add(int(step_num))
        else:
            cur.discard(int(step_num))
        self._poe2_build_entry(build_id)["steps_done"] = sorted(cur)
        self._save()

    def set_poe2_steps_upto(self, build_id: str, upto_step: int) -> None:
        self._poe2_build_entry(build_id)["steps_done"] = list(range(1, max(0, int(upto_step)) + 1))
        self._save()

    def reset_poe2_steps(self, build_id: str) -> None:
        self._poe2_build_entry(build_id)["steps_done"] = []
        self._save()

    def get_poe2_checked_nodes(self, build_id: str) -> set[str]:
        return set(self._poe2_build_entry(build_id).get("checked_nodes") or [])

    def set_poe2_node_checked(self, build_id: str, node_name: str, checked: bool) -> None:
        cur = self.get_poe2_checked_nodes(build_id)
        if checked:
            cur.add(node_name)
        else:
            cur.discard(node_name)
        self._poe2_build_entry(build_id)["checked_nodes"] = sorted(cur)
        self._save()

    def get_poe2_survival_stats(self, character: str = "Default") -> dict[str, float]:
        ch = (character or "Default").strip() or "Default"
        raw = self._data.get("poe2_survival_stats", {}).get(ch)
        return dict(raw) if isinstance(raw, dict) else {}

    def set_poe2_survival_stats(self, stats: dict[str, float], character: str = "Default") -> None:
        ch = (character or "Default").strip() or "Default"
        tbl = self._data.setdefault("poe2_survival_stats", {})
        tbl[ch] = {k: float(v) for k, v in stats.items()}
        self._save()

    def reset_poe2_nodes(self, build_id: str) -> None:
        self._poe2_build_entry(build_id)["checked_nodes"] = []
        self._save()

    # --- Season 16 War Plan Strict-Order Sequence Tracker ---
    def get_war_plan_sequence(self) -> list[dict[str, Any]]:
        seq = self._data.get("war_plan_sequence")
        if not isinstance(seq, list) or not seq:
            seq = [{"activity": name, "done": False} for name in DEFAULT_WAR_PLAN_ORDER]
            self._data["war_plan_sequence"] = seq
        return [dict(item) for item in seq]

    def set_war_plan_sequence(self, steps: list[dict[str, Any]]) -> None:
        cleaned = [
            {"activity": str(s.get("activity") or "").strip(), "done": bool(s.get("done"))}
            for s in steps
            if str(s.get("activity") or "").strip()
        ]
        if cleaned:
            self._data["war_plan_sequence"] = cleaned
            self._save()

    def advance_war_plan_step(self, index: int, done: bool) -> bool:
        """Toggle a War Plan step while strictly enforcing sequential order (step i requires i-1 done)."""
        seq = self.get_war_plan_sequence()
        if index < 0 or index >= len(seq):
            return False
        if done:
            # Strict order check: every previous step must already be completed!
            if index > 0 and not all(bool(seq[j].get("done")) for j in range(index)):
                return False
            seq[index]["done"] = True
        else:
            # Unchecking step i also unchecks subsequent steps to keep sequence valid
            for j in range(index, len(seq)):
                seq[j]["done"] = False
        self._data["war_plan_sequence"] = seq
        self._save()
        return True

    def reset_war_plan_sequence(self) -> None:
        seq = self.get_war_plan_sequence()
        for s in seq:
            s["done"] = False
        self._data["war_plan_sequence"] = seq
        self._save()

    # --- Boss Materials & Lair Run Calculator Persistence ---
    def get_boss_mat_counts(self) -> dict[str, int]:
        raw = self._data.get("boss_mat_counts")
        if not isinstance(raw, dict):
            return {}
        return {str(k): max(0, int(v)) for k, v in raw.items()}

    def set_boss_mat_count(self, key: str, count: int) -> None:
        counts = self._data.setdefault("boss_mat_counts", {})
        counts[str(key)] = max(0, int(count))
        self._save()
