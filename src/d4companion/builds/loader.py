from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .schema import (
    AffixPriority,
    AspectTarget,
    BuildProfile,
    SlotRules,
    StageConfig,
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
    return stages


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

    profile = BuildProfile(
        id=str(data["id"]).strip(),
        name=str(data["name"]).strip(),
        class_name=str(data["class"]).strip(),
        description=str(data.get("description", "")).strip(),
        schema_version=str(data.get("schema_version", "1.1")),
        min_item_power=int(data.get("min_item_power", 750)),
        slots=slots,
        stages=stages,
    )
    if stage is not None:
        return profile.with_stage(stage)
    return profile
