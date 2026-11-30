from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal

BUILD_SCHEMA_VERSION = "1.1"

AffixPriorityLevel = Literal["core", "high", "useful"]


@dataclass(frozen=True)
class AffixPriority:
    key: str
    priority: AffixPriorityLevel = "high"
    min_value: float | None = None
    display_name: str | None = None


@dataclass(frozen=True)
class UniqueTarget:
    name: str
    min_aspect_value: float | None = None
    notes: str | None = None
    source: str | None = None  # Explicit boss/event override; falls back to drop_sources.yaml


@dataclass(frozen=True)
class AspectTarget:
    name: str
    match_phrases: tuple[str, ...]
    min_value: float | None = None
    source: str | None = None  # Explicit dungeon/obol override; falls back to drop_sources.yaml


@dataclass
class SlotRules:
    slot: str
    affixes: list[AffixPriority] = field(default_factory=list)
    preferred_uniques: list[UniqueTarget] = field(default_factory=list)
    preferred_aspects: list[AspectTarget] = field(default_factory=list)
    min_rarity: str = "rare"  # magic | rare | legendary | unique
    min_matches_keep: int = 2
    min_ga: int = 0  # Minimum Greater Affix matches required for KEEP (e.g. 1 in Endgame stage)
    allow_enchant: bool = True
    recommended_tempers: list[str] = field(default_factory=list)
    recommended_gems: list[str] = field(default_factory=list)
    masterwork_targets: list[str] = field(default_factory=list)
    notes: str | None = None


@dataclass
class StageConfig:
    id: str
    label: str
    description: str = ""
    min_item_power: int | None = None
    min_rarity: str | None = None
    min_matches_keep: int | None = None
    min_ga: int | None = None
    ignore_uniques: bool = False  # True for early Starter stage when budget Legendaries are fine
    slot_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class BuildProfile:
    id: str
    name: str
    class_name: str
    description: str = ""
    schema_version: str = BUILD_SCHEMA_VERSION
    min_item_power: int = 750
    slots: dict[str, SlotRules] = field(default_factory=dict)
    stages: dict[str, StageConfig] = field(default_factory=dict)
    active_stage: str | None = None

    def get_slot_rules(self, slot: str) -> SlotRules | None:
        return self.slots.get(slot.lower())

    @property
    def stage_label(self) -> str | None:
        if self.active_stage and self.active_stage in self.stages:
            return self.stages[self.active_stage].label
        return self.active_stage

    def with_stage(self, stage_id: str | None) -> BuildProfile:
        """Return a new BuildProfile with the requested progression stage applied."""
        if not stage_id:
            return self
        key = stage_id.strip().lower()
        if key not in self.stages:
            raise ValueError(
                f"Unknown stage '{stage_id}' for build '{self.id}'. Available: {list(self.stages.keys())}"
            )
        st = self.stages[key]
        resolved = deepcopy(self)
        resolved.active_stage = key
        if st.min_item_power is not None:
            resolved.min_item_power = st.min_item_power

        for slot_name, rules in resolved.slots.items():
            if st.min_rarity is not None:
                rules.min_rarity = st.min_rarity
            if st.min_matches_keep is not None:
                rules.min_matches_keep = st.min_matches_keep
            if st.min_ga is not None:
                rules.min_ga = st.min_ga
            if st.ignore_uniques:
                rules.preferred_uniques = []
            ov = st.slot_overrides.get(slot_name)
            if ov:
                if "min_rarity" in ov:
                    rules.min_rarity = str(ov["min_rarity"]).lower()
                if "min_matches_keep" in ov:
                    rules.min_matches_keep = int(ov["min_matches_keep"])
                if "min_ga" in ov:
                    rules.min_ga = int(ov["min_ga"])
                if "notes" in ov:
                    rules.notes = str(ov["notes"])
        return resolved
