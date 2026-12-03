from __future__ import annotations

import base64
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from d4companion.paths import get_poe2_builds_dir, get_poe2_game_planner_dir
from d4companion.poe2.clipboard_parser import parse_poe2_clipboard
from d4companion.poe2.schema import (
    Poe2BuildProfile,
    Poe2ModPriority,
    Poe2SkillGroup,
    Poe2SlotTarget,
    load_poe2_build,
)

_POE2_CLASSES: tuple[str, ...] = (
    "Ranger",
    "Sorceress",
    "Warrior",
    "Monk",
    "Mercenary",
    "Witch",
    "Huntress",
    "Druid",
)

_POE2_ASCENDANCIES: dict[str, str] = {
    "deadeye": "Ranger",
    "pathfinder": "Ranger",
    "stormweaver": "Sorceress",
    "chronomancer": "Sorceress",
    "titan": "Warrior",
    "warbringer": "Warrior",
    "smith of kitava": "Warrior",
    "invoker": "Monk",
    "acolyte of chayula": "Monk",
    "witchhunter": "Mercenary",
    "gemling legionnaire": "Mercenary",
    "tactician": "Mercenary",
    "infernalist": "Witch",
    "blood mage": "Witch",
    "lich": "Witch",
    "amazon": "Huntress",
    "ritualist": "Huntress",
}

_SLOT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("helmet", "helmet"),
    ("helm", "helmet"),
    ("body armour", "body_armour"),
    ("body armor", "body_armour"),
    ("chest", "body_armour"),
    ("gloves", "gloves"),
    ("boots", "boots"),
    ("belt", "belt"),
    ("amulet", "amulet"),
    ("ring", "ring"),
    ("quiver", "quiver"),
    ("shield", "shield"),
    ("buckler", "shield"),
    ("focus", "focus"),
    ("sceptre", "sceptre"),
    ("weapon", "weapon"),
    ("bow", "weapon"),
    ("crossbow", "weapon"),
    ("wand", "weapon"),
    ("staff", "weapon"),
    ("quarterstaff", "weapon"),
    ("mace", "weapon"),
    ("spear", "weapon"),
    ("jewel", "jewel"),
)

_MOD_TEXT_MAP: tuple[tuple[re.Pattern[str], str, str, str], ...] = (
    (re.compile(r"\+?\d*\s*(?:to\s+)?level\s+of\s+all\s+spell", re.I), "level_all_spell_skills", "+Level to All Spell Skills", "prefix"),
    (re.compile(r"\+?\d*\s*(?:to\s+)?level\s+of\s+all\s+minion", re.I), "level_all_minion_skills", "+Level to All Minion Skills", "prefix"),
    (re.compile(r"\+?\d*\s*(?:to\s+)?level\s+of\s+all\s+projectile", re.I), "level_all_projectile_skills", "+Level to All Projectile Skills", "suffix"),
    (re.compile(r"\+?\d*\s*(?:to\s+)?level\s+of\s+all\s+melee", re.I), "level_all_melee_skills", "+Level to All Melee Skills", "suffix"),
    (re.compile(r"movement\s+speed", re.I), "movement_speed", "Movement Speed", "prefix"),
    (re.compile(r"\bspirit\b", re.I), "spirit", "Spirit", "prefix"),
    (re.compile(r"maximum\s+life|\blife\b", re.I), "maximum_life", "Maximum Life", "prefix"),
    (re.compile(r"energy\s+shield", re.I), "maximum_energy_shield", "Maximum Energy Shield", "prefix"),
    (re.compile(r"maximum\s+mana|\bmana\b", re.I), "maximum_mana", "Maximum Mana", "prefix"),
    (re.compile(r"chaos\s+res", re.I), "chaos_resistance", "Chaos Resistance", "suffix"),
    (re.compile(r"(?:elemental|all)\s+res|fire\s+res|cold\s+res|lightning\s+res", re.I), "all_elemental_resistances", "Elemental Resistances", "suffix"),
    (re.compile(r"attack\s+speed", re.I), "attack_speed", "Attack Speed", "suffix"),
    (re.compile(r"cast\s+speed", re.I), "cast_speed", "Cast Speed", "suffix"),
    (re.compile(r"crit(?:ical)?\s+(?:hit\s+)?chance", re.I), "critical_hit_chance", "Critical Hit Chance", "suffix"),
    (re.compile(r"crit(?:ical)?\s+damage", re.I), "critical_damage_bonus", "Critical Damage Bonus", "suffix"),
    (re.compile(r"spell\s+damage", re.I), "spell_damage", "Spell Damage", "prefix"),
    (re.compile(r"physical\s+damage", re.I), "physical_damage", "Physical Damage", "prefix"),
    (re.compile(r"lightning\s+damage", re.I), "lightning_damage", "Lightning Damage", "prefix"),
    (re.compile(r"cold\s+damage", re.I), "cold_damage", "Cold Damage", "prefix"),
    (re.compile(r"fire\s+damage", re.I), "fire_damage", "Fire Damage", "prefix"),
    (re.compile(r"elemental\s+damage\s+with\s+attacks", re.I), "elemental_damage_attacks", "Elemental Damage with Attacks", "prefix"),
    (re.compile(r"\bstrength\b", re.I), "strength", "Strength", "suffix"),
    (re.compile(r"\bdexterity\b", re.I), "dexterity", "Dexterity", "suffix"),
    (re.compile(r"\bintelligence\b", re.I), "intelligence", "Intelligence", "suffix"),
    (re.compile(r"all\s+attributes", re.I), "all_attributes", "All Attributes", "suffix"),
    (re.compile(r"rarity\s+of\s+items|item\s+rarity", re.I), "rarity_of_items", "Item Rarity", "suffix"),
    (re.compile(r"mana\s+regen", re.I), "mana_regeneration", "Mana Regeneration", "suffix"),
    (re.compile(r"\barmour\b|\barmor\b", re.I), "armour", "Armour", "prefix"),
    (re.compile(r"\bevasion\b", re.I), "evasion", "Evasion Rating", "prefix"),
)


@dataclass
class Poe2ImportResult:
    success: bool
    profile: Poe2BuildProfile | None = None
    output_path: Path | None = None
    source_kind: str = "unknown"  # pob2 | ggg_build | maxroll | mobalytics | text | yaml
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s[:64] or "imported_poe2_build"


def is_poe2_url(url: str) -> bool:
    low = (url or "").strip().lower()
    return any(
        tok in low
        for tok in (
            "maxroll.gg/poe2",
            "mobalytics.gg/poe-2",
            "pobb.in/",
            "poe2db.tw/",
            "poe2.ninja/",
        )
    )


def decode_pob2_code(code: str) -> str | None:
    """Decode a Path of Building 2 share string (URL-safe base64 + zlib) into XML text."""
    clean = re.sub(r"\s+", "", code.strip())
    if len(clean) < 24:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_\-+/=]+", clean):
        return None
    # Pad base64 safely
    pad = (-len(clean)) % 4
    padded = clean + ("=" * pad)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        xml_bytes = zlib.decompress(raw)
        txt = xml_bytes.decode("utf-8", errors="replace")
        if "<PathOfBuilding" in txt or "<Build " in txt:
            return txt
    except Exception:
        return None
    return None


def encode_pob2_code(xml_text: str) -> str:
    """Helper (useful for tests & export) to encode PoB2 XML into a standard share code."""
    comp = zlib.compress(xml_text.encode("utf-8"), level=9)
    return base64.urlsafe_b64encode(comp).decode("ascii")


def _parse_pob2_xml(xml_text: str, override_name: str | None = None, source_url: str = "") -> tuple[Poe2BuildProfile, list[str]]:
    root = ET.fromstring(xml_text)
    warns: list[str] = []

    build_el = root.find("Build")
    cls = (build_el.attrib.get("className") if build_el is not None else "") or "Unknown"
    asc = (build_el.attrib.get("ascendClassName") if build_el is not None else "") or ""
    if asc.lower() in ("none", ""):
        asc = ""
    name = override_name or (f"{asc or cls} PoB2 Build").strip()

    # Extract Skill Groups
    skill_groups: list[Poe2SkillGroup] = []
    skills_el = root.find("Skills")
    if skills_el is not None:
        for sk in skills_el.findall(".//Skill"):
            if sk.attrib.get("enabled", "true").lower() == "false":
                continue
            gems = [g.attrib.get("nameSpec", "").strip() for g in sk.findall("Gem") if g.attrib.get("enabled", "true").lower() != "false"]
            gems = [g for g in gems if g]
            if not gems:
                continue
            main = gems[0]
            supps = [g for g in gems[1:] if g != main]
            skill_groups.append(Poe2SkillGroup(skill_name=main, supports=supps))

    # Extract Equipped Items -> derive target Uniques & slot priority mods
    slots: dict[str, Poe2SlotTarget] = {}
    items_el = root.find("Items")
    if items_el is not None:
        for item_el in items_el.findall("Item"):
            raw_txt = (item_el.text or "").strip()
            if not raw_txt:
                continue
            # PoB2 XML items sometimes omit "Item Class:" and start at "Rarity:"
            if "Item Class:" not in raw_txt and "Rarity:" in raw_txt:
                raw_txt = "Item Class: Unknown\n" + raw_txt
            parsed = parse_poe2_clipboard(raw_txt)
            slot = parsed.slot
            if slot == "unknown":
                # Infer from slot name or item base
                low_txt = raw_txt.lower()
                for kw, s_key in _SLOT_KEYWORDS:
                    if kw in low_txt:
                        slot = s_key
                        break
            if slot in ("unknown", "currency", "gem", "waystone"):
                continue
            st = slots.setdefault(slot, Poe2SlotTarget(slot=slot))
            if parsed.rarity == "unique" and parsed.name not in st.preferred_uniques:
                st.preferred_uniques.append(parsed.name)
            existing_keys = {m.key for m in st.mods}
            for mod in parsed.explicits:
                if mod.canonical_key not in existing_keys and mod.canonical_key != "other_mod":
                    existing_keys.add(mod.canonical_key)
                    st.mods.append(
                        Poe2ModPriority(
                            key=mod.canonical_key,
                            display_name=mod.display_name,
                            priority="core" if len(st.mods) < 2 else "high",
                            affix_kind=mod.affix_kind or "any",
                        )
                    )

    if not slots:
        warns.append("PoB2 XML contained no item slots; added Skill Gems & Class metadata.")

    prof = Poe2BuildProfile(
        id=_slugify(f"poe2_{asc or cls}_{name}"),
        name=name,
        class_name=cls,
        ascendancy=asc,
        skill_groups=skill_groups,
        slots=slots,
        source_url=source_url,
    )
    return prof, warns


def _parse_ggg_build_json(raw_json: dict[str, Any], override_name: str | None = None) -> tuple[Poe2BuildProfile, list[str]]:
    """Parse official Path of Exile 2 in-game Build Planner (.build) JSON file."""
    warns: list[str] = []
    name = override_name or str(raw_json.get("name") or raw_json.get("title") or "PoE 2 Build Plan").strip()
    cls = str(raw_json.get("class") or raw_json.get("className") or "Unknown").strip()
    asc = str(raw_json.get("ascendancy") or raw_json.get("ascendancyName") or "").strip()

    skill_groups: list[Poe2SkillGroup] = []
    for sg in raw_json.get("skills") or raw_json.get("skillGroups") or []:
        if isinstance(sg, dict):
            sname = str(sg.get("name") or sg.get("skill") or sg.get("gem") or "").strip()
            supps = [str(s) for s in (sg.get("supports") or sg.get("supportGems") or []) if str(s).strip()]
            if sname:
                skill_groups.append(
                    Poe2SkillGroup(
                        skill_name=sname,
                        supports=supps,
                        spirit_cost=int(sg.get("spirit", sg.get("spirit_cost", 0)) or 0),
                    )
                )

    notables = [str(n) for n in (raw_json.get("notables") or raw_json.get("keyNodes") or []) if str(n).strip()]
    keystones = [str(k) for k in (raw_json.get("keystones") or []) if str(k).strip()]
    asc_order = [str(a) for a in (raw_json.get("ascendancyOrder") or raw_json.get("ascendancy_order") or []) if str(a).strip()]

    slots: dict[str, Poe2SlotTarget] = {}
    for sname, sinfo in (raw_json.get("items") or raw_json.get("slots") or {}).items():
        if not isinstance(sinfo, dict):
            continue
        norm_slot = str(sname).strip().lower().replace(" ", "_")
        st = Poe2SlotTarget(
            slot=norm_slot,
            preferred_uniques=[str(u) for u in (sinfo.get("uniques") or sinfo.get("preferred_uniques") or [])],
            recommended_runes=[str(r) for r in (sinfo.get("runes") or sinfo.get("recommended_runes") or [])],
            mods=[
                Poe2ModPriority(
                    key=str(m["key"] if isinstance(m, dict) else _slugify(str(m))),
                    display_name=str(m.get("display_name", m["key"]) if isinstance(m, dict) else m),
                    priority=str(m.get("priority", "high") if isinstance(m, dict) else "high"),
                )
                for m in (sinfo.get("mods") or [])
            ],
        )
        slots[norm_slot] = st

    prof = Poe2BuildProfile(
        id=_slugify(f"poe2_{asc or cls}_{name}"),
        name=name,
        class_name=cls,
        ascendancy=asc,
        ascendancy_order=asc_order,
        keystones=keystones,
        notables=notables,
        anoint_notable=str(raw_json.get("anoint") or raw_json.get("anoint_notable") or ""),
        skill_groups=skill_groups,
        slots=slots,
    )
    return prof, warns


def export_to_ggg_build_file(profile: Poe2BuildProfile, out_dir: Path | None = None) -> Path:
    """Export a Poe2BuildProfile into a clean JSON .build file compatible with PoE 2's BuildPlanner folder."""
    target_dir = out_dir or get_poe2_game_planner_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"{_slugify(profile.name)}.build"
    payload = {
        "name": profile.name,
        "class": profile.class_name,
        "ascendancy": profile.ascendancy,
        "ascendancyOrder": list(profile.ascendancy_order),
        "keystones": list(profile.keystones),
        "notables": list(profile.notables),
        "anoint": profile.anoint_notable,
        "skills": [
            {"name": g.skill_name, "supports": list(g.supports), "spirit": g.spirit_cost}
            for g in profile.skill_groups
        ],
        "slots": {
            k: {
                "uniques": list(v.preferred_uniques),
                "runes": list(v.recommended_runes),
                "mods": [{"key": m.key, "display_name": m.display_name, "priority": m.priority} for m in v.mods],
            }
            for k, v in profile.slots.items()
        },
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_path


def _parse_poe2_free_text(
    text: str,
    override_name: str | None = None,
    source_url: str = "",
) -> tuple[Poe2BuildProfile, list[str]]:
    """Parse pasted Maxroll PoE 2 / Mobalytics PoE 2 / guide page text into a Poe2BuildProfile."""
    warns: list[str] = []
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").splitlines() if ln.strip()]
    full_low = text.lower()

    # Detect class & ascendancy
    asc = ""
    cls = "Unknown"
    for asc_k, parent_cls in _POE2_ASCENDANCIES.items():
        if re.search(rf"\b{re.escape(asc_k)}\b", full_low):
            asc = asc_k.title()
            cls = parent_cls
            break
    if cls == "Unknown":
        for c in _POE2_CLASSES:
            if re.search(rf"\b{re.escape(c.lower())}\b", full_low):
                cls = c
                break

    name = override_name or (lines[0][:64] if lines else f"{asc or cls} PoE 2 Build")
    slots: dict[str, Poe2SlotTarget] = {}
    skill_groups: list[Poe2SkillGroup] = []
    cur_slot: str | None = None

    for ln in lines:
        ln_l = ln.lower()

        # Check explicit "Slot: details" lines
        if ":" in ln:
            lhs, rhs = ln.split(":", 1)
            lhs_l = lhs.strip().lower()
            matched_slot = None
            for kw, sk in _SLOT_KEYWORDS:
                if lhs_l == kw or lhs_l.startswith(kw + " "):
                    matched_slot = sk
                    break
            if matched_slot:
                cur_slot = matched_slot
                st = slots.setdefault(cur_slot, Poe2SlotTarget(slot=cur_slot))
                rhs_clean = rhs.strip()
                # Extract mods from rhs
                found_any_mod = False
                existing = {m.key for m in st.mods}
                for pat, mkey, mdisp, mkind in _MOD_TEXT_MAP:
                    if pat.search(rhs_clean):
                        found_any_mod = True
                        if mkey not in existing:
                            existing.add(mkey)
                            st.mods.append(
                                Poe2ModPriority(
                                    key=mkey,
                                    display_name=mdisp,
                                    priority="core" if len(st.mods) < 2 else "high",
                                    affix_kind=mkind,
                                )
                            )
                # If short proper-noun name without mod keywords, treat as target Unique
                if not found_any_mod and 3 <= len(rhs_clean) <= 45 and rhs_clean[0].isupper():
                    if rhs_clean not in st.preferred_uniques:
                        st.preferred_uniques.append(rhs_clean)
                continue

        # Detect Skill + Support lines like "Lightning Arrow — Martial Tempo, Primal Armament, Lightning Infusion"
        if "—" in ln or " - " in ln:
            sep = "—" if "—" in ln else " - "
            left, right = ln.split(sep, 1)
            if "," in right and 3 <= len(left.strip()) <= 36 and not any(k in left.lower() for k, _ in _SLOT_KEYWORDS):
                supps = [s.strip() for s in right.split(",") if 2 <= len(s.strip()) <= 34]
                if len(supps) >= 2:
                    skill_groups.append(Poe2SkillGroup(skill_name=left.strip(), supports=supps[:5]))
                    continue

        # Standalone slot header line (e.g. "Boots" followed by mod lines)
        for kw, sk in _SLOT_KEYWORDS:
            if ln_l == kw:
                cur_slot = sk
                slots.setdefault(cur_slot, Poe2SlotTarget(slot=cur_slot))
                break
        else:
            if cur_slot is not None:
                st = slots[cur_slot]
                existing = {m.key for m in st.mods}
                for pat, mkey, mdisp, mkind in _MOD_TEXT_MAP:
                    if pat.search(ln) and mkey not in existing:
                        existing.add(mkey)
                        st.mods.append(
                            Poe2ModPriority(
                                key=mkey,
                                display_name=mdisp,
                                priority="core" if len(st.mods) < 2 else "high",
                                affix_kind=mkind,
                            )
                        )

    if not slots:
        warns.append("Few structured gear slots detected — you can customize slots cleanly in the saved YAML file.")

    prof = Poe2BuildProfile(
        id=_slugify(f"poe2_{asc or cls}_{name}"),
        name=name,
        class_name=cls,
        ascendancy=asc,
        skill_groups=skill_groups,
        slots=slots,
        source_url=source_url,
    )
    return prof, warns


def import_poe2_build(
    source: str,
    builds_dir: Path | None = None,
    override_name: str | None = None,
    source_url: str = "",
) -> Poe2ImportResult:
    """Import a Path of Exile 2 build from PoB2 code/pobb.in/XML, GGG .build JSON, YAML, or Maxroll/Mobalytics text."""
    raw = (source or "").strip()
    if not raw:
        return Poe2ImportResult(success=False, error="Empty PoE 2 build source.")

    out_dir = Path(builds_dir) if builds_dir else get_poe2_builds_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    warns: list[str] = []
    source_kind = "text"
    profile: Poe2BuildProfile | None = None

    try:
        # 1. Local file path (.build / .yaml / .json / .xml / .html / .txt)
        if len(raw) < 280 and "\n" not in raw and Path(raw).exists() and Path(raw).is_file():
            p = Path(raw)
            content = p.read_text(encoding="utf-8", errors="replace").strip()
            ext = p.suffix.lower()
            if ext in (".yaml", ".yml"):
                profile = load_poe2_build(p)
                if override_name:
                    profile.name = override_name
                source_kind = "yaml"
            elif ext in (".build", ".json"):
                profile, warns = _parse_ggg_build_json(json.loads(content), override_name=override_name)
                source_kind = "ggg_build"
            elif ext == ".xml" or content.startswith("<PathOfBuilding"):
                profile, warns = _parse_pob2_xml(content, override_name=override_name)
                source_kind = "pob2"
            else:
                # Strip HTML tags if .html
                if ext in (".html", ".htm"):
                    content = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", content, flags=re.I)
                    content = re.sub(r"<[^>]+>", "\n", content)
                profile, warns = _parse_poe2_free_text(content, override_name=override_name)
                source_kind = "text"

        # 2. pobb.in URL -> fetch raw PoB2 code
        elif re.match(r"^https?://(?:www\.)?pobb\.in/[A-Za-z0-9_\-]+", raw, re.I):
            raw_url = raw.rstrip("/") + "/raw"
            req = urllib.request.Request(raw_url, headers={"User-Agent": "SanctumForge/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                code = resp.read().decode("utf-8", errors="replace").strip()
            xml_txt = decode_pob2_code(code)
            if not xml_txt:
                return Poe2ImportResult(success=False, error="Could not decode PoB2 share code from pobb.in.")
            profile, warns = _parse_pob2_xml(xml_txt, override_name=override_name, source_url=raw)
            source_kind = "pob2"

        # 3. Direct PoB2 base64+zlib code string
        elif "\n" not in raw and not raw.startswith(("http://", "https://", "{", "<")):
            xml_txt = decode_pob2_code(raw)
            if xml_txt:
                profile, warns = _parse_pob2_xml(xml_txt, override_name=override_name, source_url=source_url)
                source_kind = "pob2"
            else:
                return Poe2ImportResult(
                    success=False,
                    error="Unrecognized single-line input. Paste a PoB2 export code, pobb.in URL, GGG .build file, or page text.",
                )

        # 4. Raw PoB2 XML
        elif raw.startswith("<") and ("<PathOfBuilding" in raw or "<Build " in raw):
            profile, warns = _parse_pob2_xml(raw, override_name=override_name, source_url=source_url)
            source_kind = "pob2"

        # 5. Raw GGG .build JSON text
        elif raw.startswith("{"):
            profile, warns = _parse_ggg_build_json(json.loads(raw), override_name=override_name)
            source_kind = "ggg_build"

        # 6. Maxroll / Mobalytics URL (guidance if Cloudflare-gated, otherwise fetch or bookmarklet)
        elif raw.startswith(("http://", "https://")):
            return Poe2ImportResult(
                success=False,
                error=(
                    "For Maxroll/Mobalytics PoE 2 pages, open the build in your browser and click the "
                    "1-Click SanctumForge Bookmarklet (or press Ctrl+A -> Ctrl+C and click Paste Clipboard)."
                ),
            )

        # 7. Pasted Maxroll / Mobalytics / guide text
        else:
            profile, warns = _parse_poe2_free_text(raw, override_name=override_name, source_url=source_url)
            source_kind = "mobalytics" if "mobalytics" in source_url.lower() else ("maxroll" if "maxroll" in source_url.lower() else "text")

        if profile is None:
            return Poe2ImportResult(success=False, error="Could not extract a Path of Exile 2 build profile.")

        out_path = out_dir / f"{profile.id}.yaml"
        out_path.write_text(
            yaml.safe_dump(profile.to_dict(), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
        return Poe2ImportResult(
            success=True,
            profile=load_poe2_build(out_path),
            output_path=out_path,
            source_kind=source_kind,
            warnings=warns,
        )
    except Exception as exc:
        return Poe2ImportResult(success=False, error=str(exc))
