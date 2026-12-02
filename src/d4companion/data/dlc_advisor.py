from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from rapidfuzz import fuzz, process

from d4companion.i18n import slot_label

from .drop_sources import is_dlc_rune, localize_source_text, resolve_socket_recommendations

DlcId = Literal["voh", "loh"]
DlcCategory = Literal["class", "skill", "unique", "runeword", "farming", "buffing", "affix_mod", "trading"]

_DLC_CATALOG_PATH = Path(__file__).resolve().parent / "dlc_catalog.yaml"


@dataclass(frozen=True)
class DlcConfig:
    """Granular Diablo IV expansion ownership configuration (default: Base Game Only)."""

    vessel_of_hatred: bool = False
    lord_of_hatred: bool = False

    @property
    def any_dlc(self) -> bool:
        return self.vessel_of_hatred or self.lord_of_hatred

    def owns(self, dlc_id: str) -> bool:
        key = dlc_id.strip().lower()
        if key in ("voh", "vessel_of_hatred"):
            return self.vessel_of_hatred
        if key in ("loh", "lord_of_hatred"):
            return self.lord_of_hatred
        return self.any_dlc

    @classmethod
    def from_bool(cls, owns_dlc: bool) -> DlcConfig:
        """Backwards-compatible helper: maps a single bool to both expansion flags."""
        return cls(vessel_of_hatred=owns_dlc, lord_of_hatred=owns_dlc)

    def label(self, lang: str = "en") -> str:
        if self.vessel_of_hatred and self.lord_of_hatred:
            return "Tüm DLC'ler (VoH + LoH)" if lang == "tr" else "All Expansions (VoH + LoH)"
        if self.vessel_of_hatred:
            return "Vessel of Hatred Aktif" if lang == "tr" else "Vessel of Hatred Owned"
        if self.lord_of_hatred:
            return "Lord of Hatred Aktif" if lang == "tr" else "Lord of Hatred Owned"
        return "Temel Oyun (DLC Yok)" if lang == "tr" else "Base Game Only (No DLC)"


@dataclass(frozen=True)
class DlcAlternativeAdvice:
    category: DlcCategory
    dlc: DlcId
    title: str
    dlc_item_or_system: str
    alternative: str
    is_owned: bool = False


@dataclass
class BuildDlcAudit:
    dlc_config: DlcConfig
    lang: str = "en"
    build_specific: list[DlcAlternativeAdvice] = field(default_factory=list)
    system_guides: list[DlcAlternativeAdvice] = field(default_factory=list)

    @property
    def missing_dlc_count(self) -> int:
        return sum(1 for item in self.build_specific if not item.is_owned)


@lru_cache(maxsize=1)
def _load_dlc_catalog() -> dict[str, Any]:
    if not _DLC_CATALOG_PATH.exists():
        return {
            "dlc_classes": {},
            "dlc_skills": {},
            "dlc_uniques": {},
            "runes": {},
            "system_alternatives": [],
        }
    return yaml.safe_load(_DLC_CATALOG_PATH.read_text(encoding="utf-8")) or {}


def _pick_lang(entry: dict[str, Any], base_key: str, lang: str = "en") -> str:
    if lang == "tr" and entry.get(f"{base_key}_tr"):
        return str(entry[f"{base_key}_tr"])
    return str(entry.get(f"{base_key}_en") or "")


def lookup_dlc_class(class_name: str, dlc_cfg: DlcConfig, lang: str = "en") -> DlcAlternativeAdvice | None:
    cat = _load_dlc_catalog().get("dlc_classes") or {}
    entry = cat.get(class_name.strip().lower())
    if not entry:
        return None
    dlc_id: DlcId = entry["dlc"]
    owned = dlc_cfg.owns(dlc_id)
    dlc_label = entry.get("dlc_name", dlc_id.upper())
    return DlcAlternativeAdvice(
        category="class",
        dlc=dlc_id,
        title=f"{class_name} ({dlc_label})",
        dlc_item_or_system=f"{class_name} [{dlc_label}]",
        alternative=_pick_lang(entry, "base_alternative", lang),
        is_owned=owned,
    )


def lookup_dlc_skill(skill_name: str, dlc_cfg: DlcConfig, lang: str = "en") -> DlcAlternativeAdvice | None:
    cat = _load_dlc_catalog().get("dlc_skills") or {}
    key = skill_name.strip().lower()
    entry = cat.get(key)
    if entry is None and cat:
        hit = process.extractOne(key, list(cat.keys()), scorer=fuzz.WRatio)
        if hit and hit[1] >= 88.0:
            entry = cat[hit[0]]
    if not entry:
        return None
    dlc_id: DlcId = entry["dlc"]
    owned = dlc_cfg.owns(dlc_id)
    dlc_name = "Vessel of Hatred" if dlc_id == "voh" else "Lord of Hatred"
    return DlcAlternativeAdvice(
        category="skill",
        dlc=dlc_id,
        title=f"{skill_name} [{dlc_name}]",
        dlc_item_or_system=_pick_lang(entry, "reason", lang) or f"{skill_name} ({dlc_name})",
        alternative=_pick_lang(entry, "base_alternative", lang),
        is_owned=owned,
    )


def lookup_dlc_unique(unique_name: str, dlc_cfg: DlcConfig, lang: str = "en") -> DlcAlternativeAdvice | None:
    cat = _load_dlc_catalog().get("dlc_uniques") or {}
    key = unique_name.strip().lower()
    entry = cat.get(key)
    if entry is None and cat:
        hit = process.extractOne(key, list(cat.keys()), scorer=fuzz.WRatio)
        if hit and hit[1] >= 86.0:
            entry = cat[hit[0]]
    if not entry:
        return None
    dlc_id: DlcId = entry["dlc"]
    owned = dlc_cfg.owns(dlc_id)
    dlc_name = "Vessel of Hatred" if dlc_id == "voh" else "Lord of Hatred"
    return DlcAlternativeAdvice(
        category="unique",
        dlc=dlc_id,
        title=f"{unique_name} [{dlc_name}]",
        dlc_item_or_system=f"{unique_name} ({entry.get('slot', 'gear')})",
        alternative=_pick_lang(entry, "base_alternative", lang),
        is_owned=owned,
    )


def explain_runeword(gems: list[str], lang: str = "en") -> str | None:
    """When Vessel of Hatred IS enabled, explain the Ritual (trigger) + Invocation (effect) Runeword."""
    runes_db = _load_dlc_catalog().get("runes") or {}
    parts: list[str] = []
    for raw in gems:
        for tok in raw.replace("+", " ").replace("/", " ").split():
            info = runes_db.get(tok.strip().lower())
            if info:
                kind_lbl = (
                    ("Tetikleyici" if info["kind"] == "ritual" else "Etki")
                    if lang == "tr"
                    else ("Trigger" if info["kind"] == "ritual" else "Effect")
                )
                eff = _pick_lang(info, "effect", lang)
                parts.append(f"{tok.title()} ({kind_lbl}): {eff}")
    return " | ".join(parts) if parts else None


def adapt_drop_source_for_dlc(source: str, dlc_cfg: DlcConfig, lang: str = "en") -> str:
    """Rewrite DLC-gated drop/crafting instructions (like Jeweler Rune Mythic crafting) for Base Game."""
    if not source:
        return source
    if not dlc_cfg.vessel_of_hatred:
        low = source.lower()
        if "sparks + runes" in low or ("rune" in low and "mythic" in low):
            if lang == "tr":
                return "Mythic Unique — Duriel / Andariel / Lair Boss'ları (DLC'siz üretim: Blacksmith -> 2 Resplendent Spark ile Mythic Cache)"
            return "Mythic Unique — Duriel, Andariel, or Lair Bosses (Base Game Craft: Blacksmith -> 2 Resplendent Sparks Mythic Cache)"
        if "undercity" in low:
            if lang == "tr":
                return f"{localize_source_text(source, lang)} [DLC'siz alternatif: Helltide / Infernal Hordes / Obols]"
            return f"{source} [No-DLC alt: Helltide / Infernal Hordes / Obols]"
    return localize_source_text(source, lang=lang)


def get_system_dlc_guides(dlc_cfg: DlcConfig, lang: str = "en") -> list[DlcAlternativeAdvice]:
    """Return all system-level DLC alternatives (Farming, Buffing, Affix Modification, Trading)."""
    rows = _load_dlc_catalog().get("system_alternatives") or []
    out: list[DlcAlternativeAdvice] = []
    for row in rows:
        dlc_id: DlcId = row["dlc"]
        owned = dlc_cfg.owns(dlc_id)
        feature = _pick_lang(row, "dlc_feature", lang)
        advice = _pick_lang(row, "when_dlc_owned", lang) if owned else _pick_lang(row, "base_alternative", lang)
        out.append(
            DlcAlternativeAdvice(
                category=row["category"],
                dlc=dlc_id,
                title=feature,
                dlc_item_or_system=feature,
                alternative=advice,
                is_owned=owned,
            )
        )
    return out


def analyze_build_dlc_gaps(build: Any, dlc_cfg: DlcConfig, lang: str = "en") -> BuildDlcAudit:
    """Inspect a BuildProfile for every DLC class, skill, unique, runeword, mercenary, or talisman
    and return concrete Base-Game alternatives (or active DLC guidance when owned)."""
    audit = BuildDlcAudit(dlc_config=dlc_cfg, lang=lang)

    # 1. DLC Class check
    cls_adv = lookup_dlc_class(getattr(build, "class_name", ""), dlc_cfg, lang=lang)
    if cls_adv is not None:
        audit.build_specific.append(cls_adv)

    # 2. DLC Skills check (BuildProfile.skills if present)
    skills_spec = getattr(build, "skills", None)
    if skills_spec is not None:
        seen_sk: set[str] = set()
        all_sk_names = list(getattr(skills_spec, "skill_bar", []) or [])
        for alloc in getattr(skills_spec, "allocations", []) or []:
            all_sk_names.append(getattr(alloc, "name", ""))
        for sk in all_sk_names:
            sk_low = sk.strip().lower()
            if not sk_low or sk_low in seen_sk:
                continue
            seen_sk.add(sk_low)
            sk_adv = lookup_dlc_skill(sk, dlc_cfg, lang=lang)
            if sk_adv is not None:
                audit.build_specific.append(sk_adv)

    # 3. DLC Uniques & Runewords across all gear slots
    seen_u: set[str] = set()
    for slot_name, rules in (getattr(build, "slots", {}) or {}).items():
        for u in getattr(rules, "preferred_uniques", []) or []:
            u_low = u.name.strip().lower()
            if u_low not in seen_u:
                seen_u.add(u_low)
                u_adv = lookup_dlc_unique(u.name, dlc_cfg, lang=lang)
                if u_adv is not None:
                    audit.build_specific.append(u_adv)

        gems = getattr(rules, "recommended_gems", []) or []
        dlc_runes = [g for g in gems if is_dlc_rune(g)]
        if dlc_runes:
            slot_lbl = slot_label(slot_name, lang)
            if dlc_cfg.vessel_of_hatred:
                expl = explain_runeword(dlc_runes, lang=lang) or ", ".join(dlc_runes)
                audit.build_specific.append(
                    DlcAlternativeAdvice(
                        category="runeword",
                        dlc="voh",
                        title=f"{slot_lbl}: {' + '.join(dlc_runes)}",
                        dlc_item_or_system=f"Runeword ({', '.join(dlc_runes)})",
                        alternative=expl,
                        is_owned=True,
                    )
                )
            else:
                resolved, _ = resolve_socket_recommendations(
                    gems, slot=slot_name, class_name=getattr(build, "class_name", ""), owns_dlc=False
                )
                alt_txt = (
                    f"DLC'siz Gem: {', '.join(resolved)} (Jeweler -> Add Sockets). "
                    "Eksik Runeword buff'ı için Alchemist İksir + Tütsü kullan."
                    if lang == "tr"
                    else f"Base-Game Gem: {', '.join(resolved)} (Jeweler -> Add Sockets). "
                    "Use Alchemist Elixirs + Incenses to cover lost Runeword utility."
                )
                audit.build_specific.append(
                    DlcAlternativeAdvice(
                        category="runeword",
                        dlc="voh",
                        title=f"{slot_lbl}: {' + '.join(dlc_runes)} [Vessel of Hatred]",
                        dlc_item_or_system=f"Runeword ({', '.join(dlc_runes)})",
                        alternative=alt_txt,
                        is_owned=False,
                    )
                )

    # 4. Mercenary spec (Vessel of Hatred)
    merc = getattr(build, "mercenary", None)
    if merc is not None and getattr(merc, "primary", None):
        if dlc_cfg.vessel_of_hatred:
            reinf = f" + Reinforcement: {merc.reinforcement} ({merc.reinforcement_skill or ''})" if merc.reinforcement else ""
            audit.build_specific.append(
                DlcAlternativeAdvice(
                    category="buffing",
                    dlc="voh",
                    title=f"Mercenary: {merc.primary}",
                    dlc_item_or_system=f"{merc.primary}{reinf}",
                    alternative=(
                        f"Aktif kurulum: {', '.join(merc.primary_skills)}{reinf}"
                        if lang == "tr"
                        else f"Active setup: {', '.join(merc.primary_skills)}{reinf}"
                    ),
                    is_owned=True,
                )
            )
        else:
            audit.build_specific.append(
                DlcAlternativeAdvice(
                    category="buffing",
                    dlc="voh",
                    title=f"Mercenary: {merc.primary} [Vessel of Hatred]",
                    dlc_item_or_system=f"Mercenary ({merc.primary})",
                    alternative=(
                        "DLC'siz Alternatif: Alchemist İksiri (Fortitude II / Advantage II) + 3 Tütsü "
                        "(Song of the Mountain + Reddamine Buzz + Soothing Spices) + Aspect of Disobedience/Might."
                        if lang == "tr"
                        else "Base-Game Alternative: Alchemist Elixir (Fortitude II / Advantage II) + 3 Incenses "
                        "(Song of the Mountain + Reddamine Buzz + Soothing Spices) + Aspect of Disobedience/Might."
                    ),
                    is_owned=False,
                )
            )

    # 5. Talisman / Charms / Horadric Cube (Lord of Hatred)
    talisman = getattr(build, "talisman", None)
    if talisman is not None and (getattr(talisman, "charms", None) or getattr(talisman, "charm_sets", None)):
        sets_str = ", ".join(getattr(talisman, "charm_sets", []) or getattr(talisman, "charms", [])[:3])
        if dlc_cfg.lord_of_hatred:
            audit.build_specific.append(
                DlcAlternativeAdvice(
                    category="buffing",
                    dlc="loh",
                    title=f"Talisman & Charms: {sets_str}",
                    dlc_item_or_system=sets_str,
                    alternative=(
                        "Talisman yuvalarına bu Charm Setlerini diz; fazla Charm'ları Horadric Cube ile 3->1 dönüştür."
                        if lang == "tr"
                        else "Equip these Charm Sets inside your Talisman; transmute spare Charms 3-to-1 in the Horadric Cube."
                    ),
                    is_owned=True,
                )
            )
        else:
            audit.build_specific.append(
                DlcAlternativeAdvice(
                    category="buffing",
                    dlc="loh",
                    title=f"Talisman / Charms ({sets_str}) [Lord of Hatred]",
                    dlc_item_or_system=sets_str,
                    alternative=(
                        "DLC'siz Alternatif: The Pit içinde 5 Paragon Glyph'ini Seviye 46+ yap, ana ofansif Aspect'i 2H Silaha (2x) veya Kolye'ye (1.5x) bas."
                        if lang == "tr"
                        else "Base-Game Alternative: Level all 5 Base-Game Paragon Glyphs to 46+ in The Pit and put your strongest offensive Aspect on a 2H Weapon (2x) or Amulet (1.5x)."
                    ),
                    is_owned=False,
                )
            )

    # 6. Always include full system-level alternatives (Farming, Buffing, Affix Mod, Trading)
    audit.system_guides = get_system_dlc_guides(dlc_cfg, lang=lang)
    return audit
