from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Poe2Mod:
    raw_text: str
    canonical_key: str
    display_name: str
    section: str = "explicit"  # implicit | explicit | rune | enchant | fractured | waystone
    affix_kind: str | None = None  # prefix | suffix | implicit | None
    mod_name: str | None = None
    tier: int | None = None
    tags: list[str] = field(default_factory=list)
    values: list[float] = field(default_factory=list)
    is_percent: bool = False
    is_fractured: bool = False


@dataclass
class Poe2Item:
    item_class: str
    slot: str
    rarity: str  # normal | magic | rare | unique | currency | gem | quest | unknown
    name: str
    base_type: str
    item_level: int | None = None
    quality: int = 0
    sockets_total: int = 0
    sockets_filled: int = 0
    armour: int | None = None
    evasion: int | None = None
    energy_shield: int | None = None
    block_chance: float | None = None
    spirit_base: int | None = None
    pdps: float | None = None
    edps: float | None = None
    total_dps: float | None = None
    aps: float | None = None
    crit_chance: float | None = None
    req_level: int | None = None
    req_str: int | None = None
    req_dex: int | None = None
    req_int: int | None = None
    waystone_tier: int | None = None
    waystone_drop_chance: int | None = None
    is_corrupted: bool = False
    is_mirrored: bool = False
    is_unidentified: bool = False
    has_advanced_info: bool = False
    prefixes_count: int | None = None
    suffixes_count: int | None = None
    implicits: list[Poe2Mod] = field(default_factory=list)
    explicits: list[Poe2Mod] = field(default_factory=list)
    rune_mods: list[Poe2Mod] = field(default_factory=list)
    enchants: list[Poe2Mod] = field(default_factory=list)
    raw_text: str = ""

    @property
    def is_waystone(self) -> bool:
        return self.slot == "waystone" or "waystone" in self.item_class.lower()

    @property
    def max_affixes_per_side(self) -> int:
        if self.rarity == "magic":
            return 1
        if self.rarity == "rare":
            return 2 if self.slot == "jewel" else 3
        return 0

    @property
    def open_prefixes(self) -> int | None:
        if self.prefixes_count is None or self.max_affixes_per_side == 0:
            return None
        return max(0, self.max_affixes_per_side - self.prefixes_count)

    @property
    def open_suffixes(self) -> int | None:
        if self.suffixes_count is None or self.max_affixes_per_side == 0:
            return None
        return max(0, self.max_affixes_per_side - self.suffixes_count)

    @property
    def all_combat_mods(self) -> list[Poe2Mod]:
        return [*self.implicits, *self.explicits, *self.rune_mods, *self.enchants]

    @property
    def total_elemental_res(self) -> float:
        total = 0.0
        for m in self.all_combat_mods:
            val = m.values[0] if m.values else 0.0
            if m.canonical_key in ("fire_resistance", "cold_resistance", "lightning_resistance"):
                total += val
            elif m.canonical_key == "all_elemental_resistances":
                total += val * 3.0
        return round(total, 1)

    @property
    def chaos_res(self) -> float:
        return round(
            sum(m.values[0] for m in self.all_combat_mods if m.canonical_key == "chaos_resistance" and m.values),
            1,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
