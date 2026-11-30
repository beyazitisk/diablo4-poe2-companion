from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

BUILD_SCHEMA_VERSION = "1.0"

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


@dataclass(frozen=True)
class AspectTarget:
    name: str
    match_phrases: tuple[str, ...]
    min_value: float | None = None


@dataclass
class SlotRules:
    slot: str
    affixes: list[AffixPriority] = field(default_factory=list)
    preferred_uniques: list[UniqueTarget] = field(default_factory=list)
    preferred_aspects: list[AspectTarget] = field(default_factory=list)
    min_rarity: str = "rare"  # magic | rare | legendary | unique
    min_matches_keep: int = 2
    allow_enchant: bool = True
    notes: str | None = None


@dataclass
class BuildProfile:
    id: str
    name: str
    class_name: str
    description: str = ""
    schema_version: str = BUILD_SCHEMA_VERSION
    min_item_power: int = 750
    slots: dict[str, SlotRules] = field(default_factory=dict)

    def get_slot_rules(self, slot: str) -> SlotRules | None:
        return self.slots.get(slot.lower())
