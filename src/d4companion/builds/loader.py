from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .schema import (
    ActivityNodeAlloc,
    ActivityTreeSpec,
    AffixPriority,
    AspectTarget,
    BuildProfile,
    ClassSpecializationSpec,
    MercenarySpec,
    ParagonBoardSpec,
    ParagonBuildSpec,
    SkillAllocation,
    SkillBuildSpec,
    SkillPhase,
    SkillStep,
    SlotRules,
    SpecializationChoice,
    StageConfig,
    TalismanSpec,
    UniqueTarget,
)

_VALID_PRIORITIES = {"core", "high", "useful"}


def _str_list(val: Any) -> list[str]:
    if not val:
        return []
    if isinstance(val, str):
        return [val.strip()] if val.strip() else []
    return [str(x).strip() for x in val if str(x).strip()]


def _parse_slot_rules(slot: str, raw: dict[str, Any]) -> SlotRules:
    affixes: list[AffixPriority] = []
    for entry in raw.get("affixes", []):
        if isinstance(entry, str):
            affixes.append(AffixPriority(key=entry.strip().lower()))
        elif isinstance(entry, dict):
            prio = str(entry.get("priority", "high")).strip().lower()
            if prio not in _VALID_PRIORITIES:
                raise ValueError(
                    f"Invalid priority '{prio}' in slot '{slot}'. Expected one of {_VALID_PRIORITIES}."
                )
            affixes.append(
                AffixPriority(
                    key=str(entry["key"]).strip().lower(),
                    priority=prio,  # type: ignore[arg-type]
                    min_value=float(entry["min_value"]) if entry.get("min_value") is not None else None,
                    display_name=entry.get("display_name"),
                )
            )
        else:
            raise ValueError(f"Invalid affix entry in slot '{slot}': {entry!r}")

    uniques: list[UniqueTarget] = []
    for u in raw.get("preferred_uniques", []):
        if isinstance(u, str):
            uniques.append(UniqueTarget(name=u.strip()))
        elif isinstance(u, dict):
            uniques.append(
                UniqueTarget(
                    name=str(u["name"]).strip(),
                    min_aspect_value=float(u["min_aspect_value"]) if u.get("min_aspect_value") is not None else None,
                    notes=u.get("notes"),
                    source=u.get("source"),
                )
            )

    aspects: list[AspectTarget] = []
    for a in raw.get("preferred_aspects", []):
        if isinstance(a, dict):
            phrases = tuple(str(p).strip() for p in a.get("match_phrases", []) if str(p).strip())
            if not phrases:
                raise ValueError(f"Aspect '{a.get('name')}' in slot '{slot}' must define at least one match_phrase.")
            aspects.append(
                AspectTarget(
                    name=str(a["name"]).strip(),
                    match_phrases=phrases,
                    min_value=float(a["min_value"]) if a.get("min_value") is not None else None,
                    source=a.get("source"),
                )
            )

    return SlotRules(
        slot=slot.lower(),
        affixes=affixes,
        preferred_uniques=uniques,
        preferred_aspects=aspects,
        min_rarity=str(raw.get("min_rarity", "rare")).strip().lower(),
        min_matches_keep=int(raw.get("min_matches_keep", 2)),
        min_ga=int(raw.get("min_ga", 0)),
        allow_enchant=bool(raw.get("allow_enchant", True)),
        recommended_tempers=_str_list(raw.get("recommended_tempers")),
        recommended_gems=_str_list(raw.get("recommended_gems")),
        masterwork_targets=_str_list(raw.get("masterwork_targets")),
        notes=raw.get("notes") or raw.get("slot_notes"),
    )


def _parse_stages(raw_stages: dict[str, Any]) -> dict[str, StageConfig]:
    stages: dict[str, StageConfig] = {}
    for stage_id, cfg in (raw_stages or {}).items():
        if not isinstance(cfg, dict):
            continue
        key = str(stage_id).strip().lower()
        stages[key] = StageConfig(
            id=key,
            label=str(cfg.get("label", key.title())).strip(),
            description=str(cfg.get("description", "")).strip(),
            min_item_power=int(cfg["min_item_power"]) if cfg.get("min_item_power") is not None else None,
            min_rarity=str(cfg["min_rarity"]).strip().lower() if cfg.get("min_rarity") is not None else None,
            min_matches_keep=int(cfg["min_matches_keep"]) if cfg.get("min_matches_keep") is not None else None,
            min_ga=int(cfg["min_ga"]) if cfg.get("min_ga") is not None else None,
            ignore_uniques=bool(cfg.get("ignore_uniques", False)),
            slot_overrides={
                str(k).strip().lower(): dict(v)
                for k, v in (cfg.get("slot_overrides") or {}).items()
                if isinstance(v, dict)
            },
        )
    # Auto-provide a Leveling (Lv 1-60) stage (min_item_power=0) on any multi-stage build
    # so pre-Torment players never get false SALVAGE verdicts from the 700/750 Item Power floor.
    if stages and "leveling" not in stages:
        lvl_stage = StageConfig(
            id="leveling",
            label="Leveling (Lv 1-60)",
            description="Pre-Torment leveling (no Item Power floor, Rare+ accepted).",
            min_item_power=0,
            min_rarity="rare",
            min_matches_keep=2,
            min_ga=0,
            ignore_uniques=True,
        )
        stages = {"leveling": lvl_stage, **stages}
    return stages


def _int_list(val: Any) -> list[int]:
    if not val:
        return []
    out: list[int] = []
    for x in val:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _parse_skill_step(entry: Any, default_idx: int) -> SkillStep | None:
    if not isinstance(entry, dict) or not entry.get("skill"):
        return None
    act = str(entry.get("action", "active")).strip().lower()
    if act not in ("active", "upgrade", "passive", "key_passive"):
        act = "active"
    return SkillStep(
        step=int(entry.get("step", default_idx)),
        skill=str(entry["skill"]).strip(),
        cluster=str(entry.get("cluster", "Core")).strip(),
        action=act,  # type: ignore[arg-type]
        rank=int(entry["rank"]) if entry.get("rank") is not None else None,
        max_rank=int(entry["max_rank"]) if entry.get("max_rank") is not None else None,
        upgrade_name=str(entry["upgrade_name"]).strip() if entry.get("upgrade_name") else None,
        phase=str(entry["phase"]).strip() if entry.get("phase") else None,
    )


def _parse_skills(raw: Any) -> SkillBuildSpec | None:
    if not isinstance(raw, dict):
        return None
    allocs: list[SkillAllocation] = []
    for entry in raw.get("allocations") or []:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        kind = str(entry.get("kind", "active")).strip().lower()
        if kind not in ("active", "upgrade", "passive", "key_passive"):
            kind = "active"
        allocs.append(
            SkillAllocation(
                name=str(entry["name"]).strip(),
                cluster=str(entry.get("cluster", "Core")).strip(),
                points=int(entry.get("points", 1)),
                max_points=int(entry["max_points"]) if entry.get("max_points") is not None else None,
                kind=kind,  # type: ignore[arg-type]
                upgrades=_str_list(entry.get("upgrades")),
                note=str(entry["note"]).strip() if entry.get("note") else None,
            )
        )
    leveling_order: list[SkillStep] = []
    for idx, st_raw in enumerate(raw.get("leveling_order") or [], start=1):
        st = _parse_skill_step(st_raw, idx)
        if st is not None:
            leveling_order.append(st)

    phases: list[SkillPhase] = []
    for ph_raw in raw.get("phases") or []:
        if not isinstance(ph_raw, dict) or not ph_raw.get("name"):
            continue
        ph_steps: list[SkillStep] = []
        for idx, st_raw in enumerate(ph_raw.get("steps") or [], start=1):
            st = _parse_skill_step(st_raw, idx)
            if st is not None:
                ph_steps.append(st)
        if ph_steps:
            phases.append(
                SkillPhase(
                    name=str(ph_raw["name"]).strip(),
                    steps=ph_steps,
                    respec_removed=_str_list(ph_raw.get("respec_removed")),
                )
            )

    skill_bar = _str_list(raw.get("skill_bar"))
    class_mech = dict(raw.get("class_mechanic") or {}) if isinstance(raw.get("class_mechanic"), dict) else {}
    if not skill_bar and not allocs and not class_mech and not leveling_order and not phases:
        return None
    return SkillBuildSpec(
        skill_bar=skill_bar,
        allocations=allocs,
        leveling_order=leveling_order,
        phases=phases,
        class_mechanic=class_mech,
        rotation=_str_list(raw.get("rotation")),
        notes=str(raw["notes"]).strip() if raw.get("notes") else None,
    )


def _parse_paragon(raw: Any) -> ParagonBuildSpec | None:
    if not isinstance(raw, dict):
        return None
    boards: list[ParagonBoardSpec] = []
    for idx, b in enumerate(raw.get("boards") or []):
        if not isinstance(b, dict) or not b.get("name"):
            continue
        boards.append(
            ParagonBoardSpec(
                index=int(b.get("index", idx + 1)),
                board_id=str(b.get("board_id", f"board_{idx + 1}")).strip(),
                name=str(b["name"]).strip(),
                rotation=int(b.get("rotation", 0)) % 360,
                glyph=str(b["glyph"]).strip() if b.get("glyph") else None,
                glyph_target_level=int(b.get("glyph_target_level", 46)),
                legendary_node=str(b["legendary_node"]).strip() if b.get("legendary_node") else None,
                rare_nodes=_str_list(b.get("rare_nodes")),
                allocated_indices=_int_list(b.get("allocated_indices")),
                socket_index=int(b["socket_index"]) if b.get("socket_index") is not None else None,
                legendary_index=int(b["legendary_index"]) if b.get("legendary_index") is not None else None,
                rare_indices=_int_list(b.get("rare_indices")),
                gate_indices=_int_list(b.get("gate_indices")),
            )
        )
    glyph_prio = _str_list(raw.get("glyph_priority"))
    if not glyph_prio and boards:
        glyph_prio = [b.glyph for b in boards if b.glyph]
    if not boards and not glyph_prio:
        return None
    return ParagonBuildSpec(
        boards=boards,
        glyph_priority=glyph_prio,
        notes=str(raw["notes"]).strip() if raw.get("notes") else None,
    )


def _parse_mercenary(raw: Any) -> MercenarySpec | None:
    if not isinstance(raw, dict):
        return None
    primary = str(raw["primary"]).strip() if raw.get("primary") else None
    reinf = str(raw["reinforcement"]).strip() if raw.get("reinforcement") else None
    if not primary and not reinf:
        return None
    return MercenarySpec(
        primary=primary,
        primary_skills=_str_list(raw.get("primary_skills")),
        reinforcement=reinf,
        reinforcement_skill=str(raw["reinforcement_skill"]).strip() if raw.get("reinforcement_skill") else None,
        trigger=str(raw["trigger"]).strip() if raw.get("trigger") else None,
    )


def _parse_talisman(raw: Any) -> TalismanSpec | None:
    if not isinstance(raw, dict):
        return None
    seal = str(raw["seal"]).strip() if raw.get("seal") else None
    charms = _str_list(raw.get("charms"))
    charm_sets = _str_list(raw.get("charm_sets"))
    if not seal and not charms and not charm_sets:
        return None
    return TalismanSpec(
        seal=seal,
        charms=charms,
        charm_sets=charm_sets,
        cube_notes=str(raw["cube_notes"]).strip() if raw.get("cube_notes") else None,
    )


def _parse_specialization(
    raw: Any,
    class_name: str,
    skills: SkillBuildSpec | None,
) -> ClassSpecializationSpec | None:
    if isinstance(raw, dict):
        choices: list[SpecializationChoice] = []
        for ch in raw.get("choices") or []:
            if not isinstance(ch, dict) or not ch.get("name"):
                continue
            choices.append(
                SpecializationChoice(
                    slot=str(ch.get("slot") or "Specialization").strip(),
                    name=str(ch["name"]).strip(),
                    detail=str(ch.get("detail") or "").strip(),
                    is_bonded=bool(ch.get("is_bonded", False)),
                )
            )
        weps = (
            {str(k).strip(): str(v).strip() for k, v in (raw.get("weapon_assignments") or {}).items()}
            if isinstance(raw.get("weapon_assignments"), dict)
            else {}
        )
        notes = str(raw.get("notes") or "").strip()
        if choices or weps or notes:
            return ClassSpecializationSpec(
                system_name=str(raw.get("system_name") or f"{class_name} Specialization").strip(),
                choices=choices,
                weapon_assignments=weps,
                notes=notes,
            )

    # Backwards-compatible synthesis from legacy skills.class_mechanic (e.g. Barbarian technique/arsenal)
    if skills and skills.class_mechanic:
        cm = skills.class_mechanic
        choices = []
        if cm.get("technique"):
            choices.append(SpecializationChoice(slot="Technique Slot", name=str(cm["technique"]).strip()))
        for k, v in cm.items():
            if k in ("technique", "weapon_assignments"):
                continue
            if isinstance(v, list):
                for idx, item in enumerate(v, 1):
                    choices.append(SpecializationChoice(slot=f"{k.replace('_', ' ').title()} {idx}", name=str(item)))
            elif v:
                choices.append(SpecializationChoice(slot=k.replace("_", " ").title(), name=str(v)))
        weps = (
            {str(k).strip(): str(v).strip() for k, v in cm["weapon_assignments"].items()}
            if isinstance(cm.get("weapon_assignments"), dict)
            else {}
        )
        if choices or weps:
            sys_name = "Barbarian Arsenal & Technique" if class_name.lower() == "barbarian" else f"{class_name} Specialization"
            return ClassSpecializationSpec(system_name=sys_name, choices=choices, weapon_assignments=weps)
    return None


def _parse_activity_trees(raw: Any) -> list[ActivityTreeSpec]:
    if not isinstance(raw, list):
        return []
    out: list[ActivityTreeSpec] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        nodes: list[ActivityNodeAlloc] = []
        for idx, nd in enumerate(item.get("nodes") or [], start=1):
            if not isinstance(nd, dict) or not nd.get("name"):
                continue
            pts = max(1, int(nd.get("points", 1)))
            mpts = max(pts, int(nd.get("max_points", pts)))
            nodes.append(
                ActivityNodeAlloc(
                    order=int(nd.get("order", idx)),
                    name=str(nd["name"]).strip(),
                    points=pts,
                    max_points=mpts,
                    description=str(nd.get("description") or "").strip(),
                )
            )
        steps = [dict(st) for st in (item.get("steps") or []) if isinstance(st, dict)]
        if not nodes and not steps:
            continue
        total_pts = int(item.get("total_points", sum(n.points for n in nodes)))
        out.append(
            ActivityTreeSpec(
                id=str(item.get("id") or item["name"]).strip(),
                name=str(item["name"]).strip(),
                category=str(item.get("category") or "activity").strip().lower(),
                total_points=total_pts,
                nodes=nodes,
                steps=steps,
            )
        )
    return out


def load_build_profile(path: str | Path, stage: str | None = None) -> BuildProfile:
    """Load and validate a YAML or JSON build profile, optionally applying a stage."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Build profile not found: {file_path}")

    raw_text = file_path.read_text(encoding="utf-8")
    if file_path.suffix.lower() == ".json":
        data = json.loads(raw_text)
    else:
        data = yaml.safe_load(raw_text)

    if not isinstance(data, dict):
        raise ValueError(f"Build profile must be a mapping, got {type(data).__name__}.")

    for req in ("id", "name", "class"):
        if not data.get(req):
            raise ValueError(f"Build profile '{file_path.name}' is missing required field '{req}'.")

    raw_slots = data.get("slots", {})
    if not isinstance(raw_slots, dict):
        raise ValueError(f"'slots' must be a mapping in '{file_path.name}'.")

    slots = {
        slot_name.strip().lower(): _parse_slot_rules(slot_name.strip().lower(), slot_cfg or {})
        for slot_name, slot_cfg in raw_slots.items()
    }
    stages = _parse_stages(data.get("stages") or {})

    skills_spec = _parse_skills(data.get("skills"))
    cls_name = str(data["class"]).strip()
    profile = BuildProfile(
        id=str(data["id"]).strip(),
        name=str(data["name"]).strip(),
        class_name=cls_name,
        description=str(data.get("description", "")).strip(),
        schema_version=str(data.get("schema_version", "1.1")),
        min_item_power=int(data.get("min_item_power", 750)),
        slots=slots,
        stages=stages,
        skills=skills_spec,
        paragon=_parse_paragon(data.get("paragon")),
        mercenary=_parse_mercenary(data.get("mercenary")),
        talisman=_parse_talisman(data.get("talisman")),
        specialization=_parse_specialization(data.get("specialization"), cls_name, skills_spec),
        activity_trees=_parse_activity_trees(data.get("activity_trees")),
    )
    if stage is not None:
        return profile.with_stage(stage)
    return profile
