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
class Poe2LevelingStep:
    step: int
    level: int
    act: str
    category: str  # skill_gem | support_gem | spirit_gem | notable | ascendancy | keystone | anoint
    title: str
    note_en: str = ""
    note_tr: str = ""

    def level_label(self, lang: str = "en") -> str:
        return f"Sv {self.level}" if lang == "tr" else f"Lv {self.level}"

    def category_label(self, lang: str = "en") -> str:
        tr_map = {
            "skill_gem": "YETENEK GEMİ",
            "support_gem": "DESTEK GEMİ",
            "spirit_gem": "SPIRIT AURA",
            "notable": "PASİF NOTABLE",
            "ascendancy": "ASCENDANCY",
            "keystone": "KEYSTONE",
            "anoint": "KOLYE ANOINT",
        }
        en_map = {
            "skill_gem": "SKILL GEM",
            "support_gem": "SUPPORT GEM",
            "spirit_gem": "SPIRIT GEM",
            "notable": "NOTABLE",
            "ascendancy": "ASCENDANCY",
            "keystone": "KEYSTONE",
            "anoint": "ANOINT",
        }
        table = tr_map if lang == "tr" else en_map
        return table.get(self.category, self.category.upper())

    def note(self, lang: str = "en") -> str:
        return self.note_tr if (lang == "tr" and self.note_tr) else (self.note_en or self.note_tr)


def _act_for_level(level: int) -> str:
    if level <= 16:
        return "Act 1"
    if level <= 31:
        return "Act 2"
    if level <= 45:
        return "Act 3"
    if level <= 63:
        return "Cruel"
    return "Endgame"


def generate_poe2_leveling_order(build: Poe2BuildProfile) -> list[Poe2LevelingStep]:
    """Build a realistic Act 1 -> Endgame chronological step-by-step leveling order for any PoE 2 build."""
    raw: list[tuple[int, int, str, str, str, str]] = []
    # tuple: (level, tie_breaker, category, title, note_en, note_tr)

    active_groups = [g for g in build.skill_groups if g.spirit_cost <= 0]
    spirit_groups = [g for g in build.skill_groups if g.spirit_cost > 0]

    # 1. Active Skill Gems + staggered Support Gems (2-link -> 3-link -> 4-link -> 5-link)
    base_act_levels = [1, 6, 14, 22, 31, 41]
    sup_offsets = [2, 6, 18, 34, 50]
    for g_idx, grp in enumerate(active_groups):
        unlock_lv = base_act_levels[g_idx] if g_idx < len(base_act_levels) else 45 + (g_idx - 5) * 4
        raw.append(
            (
                unlock_lv,
                10 + g_idx,
                "skill_gem",
                grp.skill_name,
                grp.role_en or f"Cut & equip {grp.skill_name} (Set {grp.weapon_set}).",
                grp.role_tr or f"{grp.skill_name} yetenek taşını kesip tak (Set {grp.weapon_set}).",
            )
        )
        for s_idx, sup in enumerate(grp.supports):
            off = sup_offsets[s_idx] if s_idx < len(sup_offsets) else 52 + s_idx * 3
            s_lv = min(68, unlock_lv + off + g_idx * 2)
            link_hint_en = (
                "Use a Lesser Jeweller's Orb (4-link) to add this support."
                if s_idx == 2
                else ("Use a Greater Jeweller's Orb (5-link) in maps." if s_idx >= 3 else f"Link {sup} into {grp.skill_name}.")
            )
            link_hint_tr = (
                "4. soket için Lesser Jeweller's Orb kullanıp bu desteği tak."
                if s_idx == 2
                else (
                    "Haritalarda Greater Jeweller's Orb ile 5. soketi açıp tak."
                    if s_idx >= 3
                    else f"{sup} destek taşını {grp.skill_name} içine bağla."
                )
            )
            raw.append((s_lv, 20 + g_idx * 5 + s_idx, "support_gem", f"{grp.skill_name} + {sup}", link_hint_en, link_hint_tr))

    # 2. Spirit Reservation Auras (Act 1 Freythorn +30 Spirit -> Act 3 Bog +30 -> Cruel +40)
    spirit_levels = [14, 28, 42, 54, 62]
    for sp_idx, grp in enumerate(spirit_groups):
        sp_lv = spirit_levels[sp_idx] if sp_idx < len(spirit_levels) else 64 + sp_idx * 2
        sp_en = grp.role_en or f"Enable {grp.skill_name} ({grp.spirit_cost} Spirit) in the Skills panel ('G')."
        sp_tr = grp.role_tr or f"Yetenekler ('G') ekranından {grp.skill_name} ({grp.spirit_cost} Spirit) aurasını aktif et."
        if sp_idx == 0:
            sp_en += " (Unlocks after King in the Mists +30 Spirit in Act 1 Freythorn.)"
            sp_tr += " (Act 1 Freythorn bossundan +30 Spirit alınca açılır.)"
        raw.append((sp_lv, 30 + sp_idx, "spirit_gem", f"{grp.skill_name} ({grp.spirit_cost} Spirit)", sp_en, sp_tr))
        for s_idx, sup in enumerate(grp.supports[:3]):
            raw.append(
                (
                    min(66, sp_lv + 3 + s_idx * 10),
                    35 + sp_idx * 4 + s_idx,
                    "support_gem",
                    f"{grp.skill_name} + {sup}",
                    f"Socket {sup} into {grp.skill_name}.",
                    f"{sup} destek taşını {grp.skill_name} içine tak.",
                )
            )

    # 3. Priority Passive Notables spread smoothly across campaign levels
    notable_levels = [10, 18, 26, 35, 44, 50, 56, 60]
    for n_idx, notable in enumerate(build.notables):
        n_lv = notable_levels[n_idx] if n_idx < len(notable_levels) else 62 + n_idx
        raw.append(
            (
                n_lv,
                40 + n_idx,
                "notable",
                notable,
                "Path directly toward this key Passive Notable on the Passive Tree ('P').",
                "Pasif Ağacında ('P') doğrudan bu ana Notable düğümüne doğru ilerle.",
            )
        )

    # 4. Ascendancy Trials (1st: Sv 22 Sekhemas, 2nd: Sv 38 Chaos, 3rd: Sv 55, 4th: Sv 72)
    asc_levels = [22, 38, 55, 72]
    asc_trials_en = [
        "1st Ascendancy (2 pts) — Complete Trial of the Sekhemas in Act 2.",
        "2nd Ascendancy (4 pts) — Complete Trial of Chaos in Act 3.",
        "3rd Ascendancy (6 pts) — Complete 3-floor Sekhemas or 10-room Trial of Chaos.",
        "4th Ascendancy (8 pts) — Complete 4-floor Sekhemas or Trialmaster in Endgame.",
    ]
    asc_trials_tr = [
        "1. Ascendancy (2 puan) — Act 2 Trial of the Sekhemas'ı tamamla.",
        "2. Ascendancy (4 puan) — Act 3 Trial of Chaos'u tamamla.",
        "3. Ascendancy (6 puan) — 3 katlı Sekhemas veya 10 odalı Trial of Chaos'u tamamla.",
        "4. Ascendancy (8 puan) — Endgame 4 katlı Sekhemas veya Trialmaster'ı kes.",
    ]
    for a_idx, asc in enumerate(build.ascendancy_order):
        a_lv = asc_levels[a_idx] if a_idx < len(asc_levels) else 72
        t_en = asc_trials_en[a_idx] if a_idx < len(asc_trials_en) else "Allocate Ascendancy node."
        t_tr = asc_trials_tr[a_idx] if a_idx < len(asc_trials_tr) else "Ascendancy puanını ver."
        raw.append((a_lv, 5 + a_idx, "ascendancy", asc, t_en, t_tr))

    # 5. Build-defining Keystones (mid-to-late once gear/stats support them)
    for k_idx, ks in enumerate(build.keystones):
        k_lv = 52 + k_idx * 6
        raw.append(
            (
                k_lv,
                50 + k_idx,
                "keystone",
                ks,
                "Allocate this build-defining Keystone once your gear meets its requirements.",
                "Ekipmanın gerekli eşiğe ulaştığında bu ana Keystone düğümünü aç.",
            )
        )

    # 6. Amulet Anoint (Instill with Distilled Emotions)
    if build.anoint_notable:
        emo = " + ".join(build.anoint_emotions) if build.anoint_emotions else "3x Distilled Emotions"
        raw.append(
            (
                66,
                60,
                "anoint",
                f"Anoint: {build.anoint_notable}",
                f"Instill your endgame Amulet with: {emo}.",
                f"Endgame kolyene şu Distilled Emotion sırasıyla bas: {emo}.",
            )
        )

    raw.sort(key=lambda r: (r[0], r[1]))
    steps: list[Poe2LevelingStep] = []
    for idx, (lv, _tie, cat, title, n_en, n_tr) in enumerate(raw, start=1):
        steps.append(
            Poe2LevelingStep(
                step=idx,
                level=lv,
                act=_act_for_level(lv),
                category=cat,
                title=title,
                note_en=n_en,
                note_tr=n_tr,
            )
        )
    return steps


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
    leveling_order: list[Poe2LevelingStep] = field(default_factory=list)
    source_url: str = ""
    schema_version: str = "poe2-1.0"

    @property
    def total_spirit_used(self) -> int:
        return sum(max(0, g.spirit_cost) for g in self.skill_groups)

    def resolve_leveling_order(self) -> list[Poe2LevelingStep]:
        if self.leveling_order:
            return list(self.leveling_order)
        return generate_poe2_leveling_order(self)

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
            "leveling_order": [
                {
                    "step": st.step,
                    "level": st.level,
                    "act": st.act,
                    "category": st.category,
                    "title": st.title,
                    "note_en": st.note_en,
                    "note_tr": st.note_tr,
                }
                for st in self.leveling_order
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

    leveling_order: list[Poe2LevelingStep] = []
    for idx, st in enumerate(raw.get("leveling_order") or [], start=1):
        if not isinstance(st, dict) or not st.get("title"):
            continue
        lv = int(st.get("level", idx))
        leveling_order.append(
            Poe2LevelingStep(
                step=int(st.get("step", idx)),
                level=lv,
                act=str(st.get("act") or _act_for_level(lv)),
                category=str(st.get("category") or "skill_gem"),
                title=str(st["title"]),
                note_en=str(st.get("note_en") or ""),
                note_tr=str(st.get("note_tr") or ""),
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
        leveling_order=leveling_order,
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
