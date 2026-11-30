from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any


SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class NumericRange:
    min_value: float
    max_value: float


@dataclass
class ItemStat:
    kind: str  # armor | dps | damage_per_hit | attacks_per_second | implicit | other
    raw_text: str
    value: float | None = None
    range: NumericRange | None = None
    comparison_delta: float | None = None
    comparison_unit: str | None = None  # e.g. "% Toughness", "dps"


@dataclass
class Affix:
    canonical_name: str
    display_name: str
    raw_text: str
    value: float | None = None
    is_percent: bool = False
    is_multiplicative: bool = False
    roll_range: NumericRange | None = None
    is_greater_affix: bool = False
    is_tempered: bool = False
    is_enchanted: bool = False
    match_score: float = 0.0
    slot_scope: str | None = None  # For Gems: "weapon" | "armor" | "jewelry"


@dataclass
class Aspect:
    text: str
    is_imprinted: bool = False
    is_unique_power: bool = False
    values: list[float] = field(default_factory=list)
    matched_name: str | None = None


@dataclass
class SocketEntry:
    display_name: str
    raw_text: str
    canonical_name: str | None = None
    value: float | None = None
    is_percent: bool = False
    is_multiplicative: bool = False


@dataclass
class Item:
    name: str
    rarity: str  # common | magic | rare | legendary | unique | mythic | gem | unknown
    slot: str  # helm | chest | gloves | pants | boots | amulet | ring | one_handed_weapon | two_handed_weapon | offhand | gem | unknown
    item_type: str
    schema_version: str = SCHEMA_VERSION
    is_ancestral: bool = False
    is_sacred: bool = False
    is_equipped: bool = False
    item_power: int | None = None
    item_power_bonus: int | None = None
    quality: int | None = None
    quality_max: int | None = None
    upgrades_current: int | None = None
    upgrades_max: int | None = None
    required_level: int | None = None
    tempers_current: int | None = None
    tempers_max: int | None = None
    stats: list[ItemStat] = field(default_factory=list)
    affixes: list[Affix] = field(default_factory=list)
    aspect: Aspect | None = None
    sockets: list[SocketEntry] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)
    raw_ocr_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)
