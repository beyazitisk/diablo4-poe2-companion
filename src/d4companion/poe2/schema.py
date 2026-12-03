from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Poe2ModPriority:
    key: str
    display_name: str
    priority: str = "high"  # core | high | useful
    affix_kind: str = "any"  # prefix | suffix | any
    min_value: float | None = None


@dataclass
class Poe2SlotTarget:
    slot: str
    preferred_uniques: list[str] = field(default_factory=list)
    target_base_types: list[str] = field(default_factory=list)
    recommended_runes: list[str] = field(default_factory=list)
    mods: list[Poe2ModPriority] = field(default_factory=list)
    notes: str = ""


@dataclass
class Poe2SkillGroup:
    skill_name: str
    supports: list[str] = field(default_factory=list)
    spirit_cost: int = 0
    weapon_set: str = "I + II"
    role_en: str = ""
    role_tr: str = ""

    def role(self, lang: str = "en") -> str:
        return self.role_tr if (lang == "tr" and self.role_tr) else (self.role_en or self.role_tr)


@dataclass
class Poe2BuildProfile:
    id: str
    name: str
    class_name: str
    ascendancy: str = ""
    defense_layer: str = "hybrid"  # life | es | evasion | armour | hybrid
    description: str = ""
    min_item_level: int = 65
    target_spirit: int = 100
    target_str: int = 0
    target_dex: int = 0
    target_int: int = 0
    ascendancy_order: list[str] = field(default_factory=list)
    keystones: list[str] = field(default_factory=list)
    notables: list[str] = field(default_factory=list)
    anoint_notable: str = ""
    anoint_emotions: list[str] = field(default_factory=list)
    atlas_priorities: list[str] = field(default_factory=list)
    avoid_waystone_mods: list[str] = field(default_factory=list)
    slots: dict[str, Poe2SlotTarget] = field(default_factory=dict)
    skill_groups: list[Poe2SkillGroup] = field(default_factory=list)
    source_url: str = ""
    schema_version: str = "poe2-1.0"

    @property
    def total_spirit_used(self) -> int:
        return sum(max(0, g.spirit_cost) for g in self.skill_groups)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "name": self.name,
            "class_name": self.class_name,
            "ascendancy": self.ascendancy,
            "defense_layer": self.defense_layer,
            "description": self.description,
            "min_item_level": self.min_item_level,
            "target_spirit": self.target_spirit,
            "target_str": self.target_str,
            "target_dex": self.target_dex,
            "target_int": self.target_int,
            "ascendancy_order": list(self.ascendancy_order),
            "keystones": list(self.keystones),
            "notables": list(self.notables),
            "anoint_notable": self.anoint_notable,
            "anoint_emotions": list(self.anoint_emotions),
            "atlas_priorities": list(self.atlas_priorities),
            "avoid_waystone_mods": list(self.avoid_waystone_mods),
            "source_url": self.source_url,
            "skill_groups": [
                {
                    "skill_name": g.skill_name,
                    "supports": list(g.supports),
                    "spirit_cost": g.spirit_cost,
                    "weapon_set": g.weapon_set,
                    "role_en": g.role_en,
                    "role_tr": g.role_tr,
                }
                for g in self.skill_groups
            ],
            "slots": {
                k: {
                    "preferred_uniques": list(v.preferred_uniques),
                    "target_base_types": list(v.target_base_types),
                    "recommended_runes": list(v.recommended_runes),
                    "notes": v.notes,
                    "mods": [
                        {
                            "key": m.key,
                            "display_name": m.display_name,
                            "priority": m.priority,
                            "affix_kind": m.affix_kind,
                            "min_value": m.min_value,
                        }
                        for m in v.mods
                    ],
                }
                for k, v in self.slots.items()
            },
        }


def load_poe2_build(path: Path) -> Poe2BuildProfile:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid PoE 2 build profile: {path}")

    slots: dict[str, Poe2SlotTarget] = {}
    for sname, sraw in (raw.get("slots") or {}).items():
        if not isinstance(sraw, dict):
            continue
        mods: list[Poe2ModPriority] = []
        for m in sraw.get("mods") or []:
            if isinstance(m, str):
                mods.append(Poe2ModPriority(key=m, display_name=m.replace("_", " ").title()))
            elif isinstance(m, dict) and m.get("key"):
                mods.append(
                    Poe2ModPriority(
                        key=str(m["key"]),
                        display_name=str(m.get("display_name") or str(m["key"]).replace("_", " ").title()),
                        priority=str(m.get("priority", "high")),
                        affix_kind=str(m.get("affix_kind", "any")),
                        min_value=float(m["min_value"]) if m.get("min_value") is not None else None,
                    )
                )
        slots[str(sname)] = Poe2SlotTarget(
            slot=str(sname),
            preferred_uniques=[str(u) for u in (sraw.get("preferred_uniques") or [])],
            target_base_types=[str(b) for b in (sraw.get("target_base_types") or [])],
            recommended_runes=[str(r) for r in (sraw.get("recommended_runes") or [])],
            mods=mods,
            notes=str(sraw.get("notes") or ""),
        )

    skill_groups: list[Poe2SkillGroup] = []
    for sg in raw.get("skill_groups") or []:
        if not isinstance(sg, dict) or not sg.get("skill_name"):
            continue
        skill_groups.append(
            Poe2SkillGroup(
                skill_name=str(sg["skill_name"]),
                supports=[str(x) for x in (sg.get("supports") or [])],
                spirit_cost=int(sg.get("spirit_cost", 0)),
                weapon_set=str(sg.get("weapon_set", "I + II")),
                role_en=str(sg.get("role_en") or ""),
                role_tr=str(sg.get("role_tr") or ""),
            )
        )

    return Poe2BuildProfile(
        id=str(raw.get("id") or path.stem),
        name=str(raw.get("name") or path.stem),
        class_name=str(raw.get("class_name") or "Unknown"),
        ascendancy=str(raw.get("ascendancy") or ""),
        defense_layer=str(raw.get("defense_layer") or "hybrid"),
        description=str(raw.get("description") or ""),
        min_item_level=int(raw.get("min_item_level", 65)),
        target_spirit=int(raw.get("target_spirit", 100)),
        target_str=int(raw.get("target_str", 0)),
        target_dex=int(raw.get("target_dex", 0)),
        target_int=int(raw.get("target_int", 0)),
        ascendancy_order=[str(x) for x in (raw.get("ascendancy_order") or [])],
        keystones=[str(x) for x in (raw.get("keystones") or [])],
        notables=[str(x) for x in (raw.get("notables") or [])],
        anoint_notable=str(raw.get("anoint_notable") or ""),
        anoint_emotions=[str(x) for x in (raw.get("anoint_emotions") or [])],
        atlas_priorities=[str(x) for x in (raw.get("atlas_priorities") or [])],
        avoid_waystone_mods=[str(x) for x in (raw.get("avoid_waystone_mods") or [])],
        slots=slots,
        skill_groups=skill_groups,
        source_url=str(raw.get("source_url") or ""),
        schema_version=str(raw.get("schema_version") or "poe2-1.0"),
    )


def discover_poe2_builds(builds_dir: Path) -> list[tuple[Path, Poe2BuildProfile]]:
    profiles: list[tuple[Path, Poe2BuildProfile]] = []
    if not builds_dir.exists():
        return profiles
    for path in sorted(
        list(builds_dir.glob("*.yaml"))
        + list(builds_dir.glob("*.yml"))
        + list(builds_dir.glob("*.json"))
    ):
        try:
            profiles.append((path, load_poe2_build(path)))
        except Exception:
            continue
    return profiles
