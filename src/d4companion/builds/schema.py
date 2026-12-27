from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal

BUILD_SCHEMA_VERSION = "1.2"

AffixPriorityLevel = Literal["core", "high", "useful"]
SkillKind = Literal["active", "upgrade", "passive", "key_passive"]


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
class SkillAllocation:
    name: str
    cluster: str = "Core"
    points: int = 1
    max_points: int | None = None
    kind: SkillKind = "active"
    upgrades: list[str] = field(default_factory=list)
    note: str | None = None


@dataclass
class SkillStep:
    step: int  # 1-based point order (1, 2, 3, ...)
    skill: str
    cluster: str = "Core"
    action: SkillKind = "active"  # active | upgrade | passive | key_passive
    rank: int | None = None
    max_rank: int | None = None
    upgrade_name: str | None = None
    phase: str | None = None

    def level_label(self, lang: str = "en") -> str:
        # Diablo IV grants skill points at Lv 2..60 (points 1..59), then Renown/Bonus points (60+)
        if self.step <= 59:
            return f"Sv {self.step + 1}" if lang == "tr" else f"Lv {self.step + 1}"
        bonus = self.step - 59
        return f"Bölge +{bonus}" if lang == "tr" else f"Bonus +{bonus}"

    def action_title(self, lang: str = "en") -> str:
        if self.upgrade_name:
            return f"{self.skill} → {self.upgrade_name}"
        if self.action == "key_passive":
            return f"{self.skill} [{'Ana Pasif' if lang == 'tr' else 'Key Passive'}]"
        if self.rank is not None:
            if self.max_rank:
                return f"{self.skill}  ({self.rank}/{self.max_rank})"
            return f"{self.skill}  ({self.rank})"
        return self.skill


@dataclass
class SkillPhase:
    name: str
    steps: list[SkillStep] = field(default_factory=list)
    respec_removed: list[str] = field(default_factory=list)


_FALLBACK_CLUSTER_PRIORITY: tuple[str, ...] = (
    "Basic",
    "Core",
    "Fury",
    "Spirit",
    "Minor Destruction",
    "Major Destruction",
    "Combat",
    "Essence",
    "Focus",
    "Aura",
    "Defensive",
    "Brawling",
    "Subterfuge",
    "Conjuration",
    "Wrath",
    "Summoning",
    "Archfiend",
    "Valor",
    "Potency",
    "Macabre",
    "Weapon Mastery",
    "Mastery",
    "Imbuement",
    "Agility",
    "Companion",
    "Corruption",
    "Sigil",
    "Justice",
    "Ultimate",
    "Key Passive",
    "Passive",
    "Active Skill",
)


def _cluster_rank(cluster: str) -> int:
    try:
        return _FALLBACK_CLUSTER_PRIORITY.index(cluster)
    except ValueError:
        return 99


def generate_smart_skill_order(skills: SkillBuildSpec) -> list[SkillStep]:
    """Generate a realistic 1-by-1 leveling order from summary allocations when explicit order isn't stored.

    Follows natural Diablo IV unlock progression:
      Pass 1: Unlock each active skill (1 point) + its upgrades in cluster order, then Key Passive.
      Pass 2: Max the primary damage skill (Core/Combat/first skill-bar active) point-by-point.
      Pass 3: Invest remaining ranks into passives & secondary skills point-by-point in cluster order.
    """
    if not skills.allocations:
        return []

    ordered = sorted(skills.allocations, key=lambda a: (_cluster_rank(a.cluster), 0 if a.kind == "active" else 1))
    steps: list[SkillStep] = []
    spent: dict[str, int] = {a.name: 0 for a in ordered}
    step_num = 0

    def _add(alloc: SkillAllocation, upgrade: str | None = None) -> None:
        nonlocal step_num
        step_num += 1
        if upgrade:
            steps.append(
                SkillStep(
                    step=step_num,
                    skill=alloc.name,
                    cluster=alloc.cluster,
                    action="upgrade",
                    upgrade_name=upgrade,
                )
            )
        else:
            spent[alloc.name] = spent.get(alloc.name, 0) + 1
            steps.append(
                SkillStep(
                    step=step_num,
                    skill=alloc.name,
                    cluster=alloc.cluster,
                    action=alloc.kind,
                    rank=spent[alloc.name],
                    max_rank=alloc.max_points or alloc.points,
                )
            )

    # Pass 1: Unlock actives (1 pt + upgrades) in cluster order, plus 1st point of early passives
    for alloc in ordered:
        if alloc.kind == "key_passive":
            continue
        if alloc.points >= 1:
            _add(alloc)
        for up in alloc.upgrades:
            _add(alloc, upgrade=up)

    # Key Passive as soon as tree unlocks
    for alloc in ordered:
        if alloc.kind == "key_passive" and spent[alloc.name] < max(1, alloc.points):
            _add(alloc)

    # Pass 2: Prioritize primary damage skill (Core / Combat / Fury / Spirit or 1st high-rank active)
    primaries = [
        a
        for a in ordered
        if a.kind == "active"
        and a.points > spent[a.name]
        and a.cluster in ("Core", "Combat", "Fury", "Spirit", "Major Destruction")
    ]
    for alloc in primaries:
        while spent[alloc.name] < alloc.points:
            _add(alloc)

    # Pass 3: Remaining points across passives and supporting actives
    for alloc in ordered:
        while spent[alloc.name] < alloc.points:
            _add(alloc)

    return steps


@dataclass
class SkillBuildSpec:
    skill_bar: list[str] = field(default_factory=list)
    allocations: list[SkillAllocation] = field(default_factory=list)
    leveling_order: list[SkillStep] = field(default_factory=list)
    phases: list[SkillPhase] = field(default_factory=list)
    class_mechanic: dict[str, Any] = field(default_factory=dict)
    rotation: list[str] = field(default_factory=list)
    notes: str | None = None

    def resolve_phases(self, lang: str = "en") -> list[SkillPhase]:
        """Return ordered leveling phases; falls back to leveling_order or smart 1-by-1 progression."""
        if self.phases:
            return list(self.phases)
        if self.leveling_order:
            lbl = "Seviye Atlama Sırası" if lang == "tr" else "Leveling Order"
            return [SkillPhase(name=lbl, steps=list(self.leveling_order))]
        generated = generate_smart_skill_order(self)
        if generated:
            lbl = "Önerilen Dağıtım Sırası" if lang == "tr" else "Recommended Order"
            return [SkillPhase(name=lbl, steps=generated)]
        return []


@dataclass
class ParagonBoardSpec:
    index: int
    board_id: str
    name: str
    rotation: int = 0  # Degrees clockwise: 0, 90, 180, 270
    glyph: str | None = None
    glyph_target_level: int = 46
    legendary_node: str | None = None
    rare_nodes: list[str] = field(default_factory=list)
    allocated_indices: list[int] = field(default_factory=list)
    socket_index: int | None = None
    legendary_index: int | None = None
    rare_indices: list[int] = field(default_factory=list)
    gate_indices: list[int] = field(default_factory=list)


@dataclass
class ParagonBuildSpec:
    boards: list[ParagonBoardSpec] = field(default_factory=list)
    glyph_priority: list[str] = field(default_factory=list)
    notes: str | None = None


@dataclass
class MercenarySpec:
    primary: str | None = None
    primary_skills: list[str] = field(default_factory=list)
    reinforcement: str | None = None
    reinforcement_skill: str | None = None
    trigger: str | None = None


@dataclass
class TalismanSpec:
    seal: str | None = None
    charms: list[str] = field(default_factory=list)
    charm_sets: list[str] = field(default_factory=list)
    cube_notes: str | None = None


@dataclass
class SpecializationChoice:
    slot: str
    name: str
    detail: str = ""
    is_bonded: bool = False


@dataclass
class ClassSpecializationSpec:
    system_name: str
    choices: list[SpecializationChoice] = field(default_factory=list)
    weapon_assignments: dict[str, str] = field(default_factory=dict)
    notes: str = ""


@dataclass
class ActivityNodeAlloc:
    order: int
    name: str
    points: int = 1
    max_points: int = 1
    description: str = ""


@dataclass
class ActivityTreeSpec:
    id: str
    name: str
    category: str = "activity"  # "seasonal" | "tactics" | "activity"
    total_points: int = 0
    nodes: list[ActivityNodeAlloc] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)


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
    skills: SkillBuildSpec | None = None
    paragon: ParagonBuildSpec | None = None
    mercenary: MercenarySpec | None = None
    talisman: TalismanSpec | None = None
    specialization: ClassSpecializationSpec | None = None
    activity_trees: list[ActivityTreeSpec] = field(default_factory=list)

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
