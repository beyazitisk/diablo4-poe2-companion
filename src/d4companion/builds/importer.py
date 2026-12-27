from __future__ import annotations

import html as html_lib
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz, process

from d4companion.data.drop_sources import _load_catalog, is_dlc_rune, lookup_aspect_source, lookup_unique_source
from d4companion.parsing.affix_catalog import GEM_NAMES, match_affix_label, slugify_affix

from .d4builds_importer import dump_js_rendered_dom, import_d4builds_url, is_d4builds_url, parse_d4builds_dom
from .loader import load_build_profile
from .maxroll_importer import import_maxroll_url, is_maxroll_url
from .mobalytics_importer import (
    enrich_build_dict_from_mobalytics_dom_or_text,
    is_mobalytics_url,
    parse_mobalytics_html,
)
from .schema import BuildProfile

_SOURCE_URL_RE = re.compile(r"https?://[^\s'\"<>)\]]+", re.I)


def extract_build_source_url(profile: BuildProfile | None) -> str | None:
    """Extract the original Maxroll / D4Builds URL stored in a BuildProfile description, if present."""
    if profile is None or not profile.description:
        return None
    m = _SOURCE_URL_RE.search(profile.description)
    return m.group(0).rstrip(".,;:") if m else None

_ABBREV_MAP: dict[str, str] = {
    "cdr": "Cooldown Reduction",
    "csc": "Critical Strike Chance",
    "crit chance": "Critical Strike Chance",
    "crit": "Critical Strike Chance",
    "csd": "Critical Strike Damage",
    "crit dmg": "Critical Strike Damage",
    "crit damage": "Critical Strike Damage",
    "max life": "Maximum Life",
    "life": "Maximum Life",
    "str": "Strength",
    "int": "Intelligence",
    "dex": "Dexterity",
    "will": "Willpower",
    "wil": "Willpower",
    "rcr": "Resource Cost Reduction",
    "as": "Attack Speed",
    "ias": "Attack Speed",
    "ms": "Movement Speed",
    "move speed": "Movement Speed",
    "all res": "Resistance to All Elements",
    "all resistance": "Resistance to All Elements",
    "lhc": "Lucky Hit Chance",
    "lucky hit": "Lucky Hit Chance",
    "vuln": "Vulnerable Damage",
    "vuln dmg": "Vulnerable Damage",
    "vuln damage": "Vulnerable Damage",
    "op": "Overpower Damage",
    "op dmg": "Overpower Damage",
    "dr": "Damage Reduction",
    "all dmg": "All Damage Multiplier",
    "fire dmg": "Fire Damage Multiplier",
    "phys dmg": "Physical Damage Multiplier",
    "weapon dmg": "Weapon Damage",
    "max fury": "Maximum Fury",
    "max mana": "Maximum Mana",
    "max spirit": "Maximum Spirit",
    "max energy": "Maximum Energy",
    "max essence": "Maximum Essence",
    "max resource": "Maximum Resource",
}

_CLASS_PRIMARY_STAT: dict[str, str] = {
    "barbarian": "Strength",
    "paladin": "Strength",
    "sorcerer": "Intelligence",
    "necromancer": "Intelligence",
    "warlock": "Intelligence",
    "rogue": "Dexterity",
    "spiritborn": "Dexterity",
    "druid": "Willpower",
}

_SLOT_HEADER_ALIASES: tuple[tuple[str, str], ...] = (
    ("two-handed", "two_handed_weapon"),
    ("two handed", "two_handed_weapon"),
    ("2h weapon", "two_handed_weapon"),
    ("2h bludgeoning", "two_handed_weapon"),
    ("2h slashing", "two_handed_weapon"),
    ("2h mace", "two_handed_weapon"),
    ("2h sword", "two_handed_weapon"),
    ("2h axe", "two_handed_weapon"),
    ("bludgeoning weapon", "two_handed_weapon"),
    ("slashing weapon", "two_handed_weapon"),
    ("bludgeoning", "two_handed_weapon"),
    ("slashing", "two_handed_weapon"),
    ("polearm", "two_handed_weapon"),
    ("staff", "two_handed_weapon"),
    ("crossbow", "two_handed_weapon"),
    ("bow", "two_handed_weapon"),
    ("one-handed", "one_handed_weapon"),
    ("one handed", "one_handed_weapon"),
    ("1h weapon", "one_handed_weapon"),
    ("dual-wield weapon 1", "one_handed_weapon"),
    ("dual-wield weapon 2", "one_handed_weapon"),
    ("dual-wield", "one_handed_weapon"),
    ("dual wield", "one_handed_weapon"),
    ("main hand", "one_handed_weapon"),
    ("1h mace", "one_handed_weapon"),
    ("1h sword", "one_handed_weapon"),
    ("1h axe", "one_handed_weapon"),
    ("weapon", "one_handed_weapon"),
    ("offhand", "offhand"),
    ("off-hand", "offhand"),
    ("off hand", "offhand"),
    ("focus", "offhand"),
    ("shield", "offhand"),
    ("totem", "offhand"),
    ("helm", "helm"),
    ("head", "helm"),
    ("chest armor", "chest"),
    ("chest", "chest"),
    ("torso", "chest"),
    ("gloves", "gloves"),
    ("hands", "gloves"),
    ("pants", "pants"),
    ("legs", "pants"),
    ("boots", "boots"),
    ("feet", "boots"),
    ("amulet", "amulet"),
    ("neck", "amulet"),
    ("ring 1", "ring"),
    ("ring 2", "ring"),
    ("ring", "ring"),
)

_EXACT_STANDALONE_SLOTS: dict[str, str] = {alias: slot for alias, slot in _SLOT_HEADER_ALIASES}

_CLASS_NAMES = (
    "Barbarian",
    "Druid",
    "Necromancer",
    "Paladin",
    "Rogue",
    "Sorcerer",
    "Spiritborn",
    "Warlock",
)

_SECTION_STOP_HEADERS: frozenset[str] = frozenset(
    {
        "skills",
        "skill tree",
        "skill bar",
        "skill rotation",
        "rotation",
        "leveling progression",
        "leveling guide",
        "paragon",
        "paragon boards",
        "paragon board",
        "specialization",
        "class mechanic",
        "spirit boons",
        "soul shards",
        "mercenaries",
        "mercenary",
        "gameplay",
        "how to play",
        "faq",
        "frequently asked questions",
        "comments",
        "leave a comment",
        "similar builds",
        "more builds",
        "changelog",
    }
)

_BOT_BLOCK_MARKERS = (
    "cf-browser-verification",
    "_cf_chl_opt",
    "challenge-platform",
    "just a moment...",
    "bir dakika lütfen",
    "attention required! | cloudflare",
    "verify you are human",
    "g-recaptcha",
    "hcaptcha",
    "turnstile",
)

_NOISE_PASTE_LINES = {
    "transfigure",
    "horadric affix",
    "masterworking",
    "stat priorities",
    "item stat priorities",
    "gear & aspects",
    "equipment",
    "sign in",
    "log in",
    "register",
    "tier list",
    "builds",
    "build guides",
    "paragon",
    "skills",
    "skill tree",
    "changelog",
    "guides",
    "cookie policy",
    "privacy policy",
    "terms of service",
    "mobalytics",
    "d4builds",
    "maxroll",
    "diablo 4",
    "diablo iv",
    "overview",
    "gameplay",
    "leveling",
    "endgame",
    "pit push",
    "speedfarming",
    "copy link",
    "share",
}

_GEM_NAMES_LOWER = {g.lower() for g in GEM_NAMES}


def _looks_like_gem_or_rune(line: str) -> str | None:
    cleaned = line.strip()
    if not cleaned or len(cleaned) > 32:
        return None
    if cleaned.lower() in _GEM_NAMES_LOWER or is_dlc_rune(cleaned):
        return cleaned
    return None


@dataclass
class ImportResult:
    success: bool
    profile: BuildProfile | None = None
    output_path: Path | None = None
    source_kind: str = "text"  # text | json | yaml | maxroll | d4builds | url
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def _normalize_affix_token(raw_token: str, primary_stat: str = "Strength") -> tuple[str, str, bool]:
    """Return (canonical_key, display_name, recognized)."""
    tok = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", raw_token).strip()
    tok = re.sub(r"\([^)]*\)", "", tok).strip()
    tok = re.sub(r"\[[^\]]*\]", "", tok).strip()
    tok = re.sub(r"^[+xX]?\d[\d,\.]*%?\s*", "", tok).strip()
    if not tok:
        return "", "", False

    low = tok.lower()
    if low == "primary core stat":
        tok = primary_stat
    elif low in _ABBREV_MAP:
        tok = _ABBREV_MAP[low]

    key, display, score = match_affix_label(tok, score_cutoff=80.0)
    return key, display or tok, score >= 80.0


def _detect_slot_from_heading(text: str) -> str | None:
    low = text.lower().strip()
    for alias, slot in _SLOT_HEADER_ALIASES:
        if re.search(rf"\b{re.escape(alias)}\b", low):
            return slot
    return None


def _classify_item_or_aspect(label: str) -> tuple[str, str]:
    """Classify a slot's target label as ('unique', name) or ('aspect', name)."""
    cleaned = label.strip().strip("-•*").strip()
    low = cleaned.lower()
    cat = _load_catalog()

    uniques = list(cat["uniques"].keys())
    if uniques:
        hit = process.extractOne(low, [u.lower() for u in uniques], scorer=fuzz.WRatio)
        if hit is not None and hit[1] >= 86.0:
            matched_idx = [u.lower() for u in uniques].index(hit[0])
            return "unique", uniques[matched_idx]

    if "aspect" in low:
        aspects = list(cat["aspects"].keys())
        if aspects:
            hit = process.extractOne(low, [a.lower() for a in aspects], scorer=fuzz.WRatio)
            if hit is not None and hit[1] >= 86.0:
                matched_idx = [a.lower() for a in aspects].index(hit[0])
                return "aspect", aspects[matched_idx]
        return "aspect", cleaned

    aspects = list(cat["aspects"].keys())
    if aspects:
        hit = process.extractOne(low, [a.lower() for a in aspects], scorer=fuzz.WRatio)
        if hit is not None and hit[1] >= 88.0:
            matched_idx = [a.lower() for a in aspects].index(hit[0])
            return "aspect", aspects[matched_idx]

    if re.search(r"\b(?:unique|mythic)\b", low):
        return "unique", re.sub(r"\s*\((?:unique|mythic)\)", "", cleaned, flags=re.I).strip()

    return "aspect", cleaned


def _looks_like_known_unique_or_aspect(label: str) -> tuple[str, str] | None:
    """Strict matcher used for bare lines copied straight from a website without 'Aspect:'/'Unique:' prefixes."""
    cleaned = label.strip()
    low = cleaned.lower()
    if len(cleaned) > 62 or "?" in cleaned or "cannot farm" in low or "no longer exists" in low:
        return None
    if "aspect" in low or re.search(r"\((?:unique|mythic)\)", low):
        return _classify_item_or_aspect(cleaned)
    cat = _load_catalog()
    uniques = list(cat["uniques"].keys())
    if uniques:
        hit = process.extractOne(low, [u.lower() for u in uniques], scorer=fuzz.WRatio)
        if hit is not None and hit[1] >= 88.0:
            return "unique", uniques[[u.lower() for u in uniques].index(hit[0])]
    aspects = list(cat["aspects"].keys())
    if aspects:
        hit = process.extractOne(low, [a.lower() for a in aspects], scorer=fuzz.WRatio)
        if hit is not None and hit[1] >= 88.0:
            return "aspect", aspects[[a.lower() for a in aspects].index(hit[0])]
    return None


def _default_aspect_phrases(aspect_name: str) -> list[str]:
    stripped = re.sub(r"\b(?:aspect|of|the)\b", "", aspect_name, flags=re.I)
    words = [w.strip("'s") for w in re.findall(r"[A-Za-z]{4,}", stripped)]
    if words:
        return words[:3]
    return [aspect_name]


def _build_yaml_dict(
    build_name: str,
    class_name: str,
    description: str,
    slots_acc: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    build_id = slugify_affix(f"{class_name}_{build_name}")[:48]
    out_slots: dict[str, Any] = {}
    for slot, cfg in slots_acc.items():
        seen_keys: set[str] = set()
        affixes_list: list[dict[str, Any]] = []
        for idx, (key, disp) in enumerate(cfg["affixes"]):
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            prio = "core" if idx < 2 else ("high" if idx < 4 else "useful")
            affixes_list.append({"key": key, "priority": prio, "display_name": disp})

        slot_obj: dict[str, Any] = {
            "min_rarity": "legendary" if cfg["uniques"] else "rare",
            "min_matches_keep": min(3, max(2, len(affixes_list) - 1)) if affixes_list else 2,
            "affixes": affixes_list,
        }
        if cfg["uniques"]:
            slot_obj["preferred_uniques"] = [
                {"name": u, "source": lookup_unique_source(u)} for u in dict.fromkeys(cfg["uniques"])
            ]
        if cfg["aspects"]:
            slot_obj["preferred_aspects"] = [
                {
                    "name": a,
                    "match_phrases": _default_aspect_phrases(a),
                    "source": lookup_aspect_source(a),
                }
                for a in dict.fromkeys(cfg["aspects"])
            ]
        if cfg["tempers"]:
            slot_obj["recommended_tempers"] = list(dict.fromkeys(cfg["tempers"]))
        if cfg["gems"]:
            slot_obj["recommended_gems"] = list(dict.fromkeys(cfg["gems"]))
        if cfg["masterwork"]:
            slot_obj["masterwork_targets"] = list(dict.fromkeys(cfg["masterwork"]))
        if cfg["notes"]:
            slot_obj["notes"] = cfg["notes"]
        out_slots[slot] = slot_obj

    return {
        "schema_version": "1.1",
        "id": build_id,
        "name": build_name,
        "class": class_name,
        "description": description or f"Imported {class_name} build profile.",
        "min_item_power": 750,
        "stages": {
            "starter": {
                "label": "Starter (Leveling / T1)",
                "min_item_power": 700,
                "min_rarity": "rare",
                "min_matches_keep": 2,
                "min_ga": 0,
                "ignore_uniques": True,
            },
            "ancestral": {
                "label": "Ancestral (Torment 2-3)",
                "min_item_power": 750,
                "min_rarity": "legendary",
                "min_matches_keep": 2,
                "min_ga": 0,
            },
            "endgame": {
                "label": "Endgame (Torment 4 / Pit Push)",
                "min_item_power": 800,
                "min_rarity": "legendary",
                "min_matches_keep": 3,
                "min_ga": 1,
            },
        },
        "slots": out_slots,
    }


def _empty_slot_bucket() -> dict[str, Any]:
    return {
        "affixes": [],
        "uniques": [],
        "aspects": [],
        "tempers": [],
        "gems": [],
        "masterwork": [],
        "notes": "",
    }


def parse_build_text(
    text: str,
    default_name: str = "Imported Build",
    default_class: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Parse pasted Maxroll/Mobalytics/D4Builds/plain-text build notes into a build profile dict.

    Supports:
    - Structured notes ('Helm: Tuskhelm...', 'Affixes: Str, Max Life, CDR', 'Tempers: ...')
    - Pipe-separated tables ('Helm | Tuskhelm | Str, Max Life | Max Life')
    - Raw colon-less browser copy-paste ('Helm\\nTuskhelm of Joritz the Mighty\\nStrength\\nMaximum Life')
    """
    warnings: list[str] = []
    build_name = default_name
    class_name = default_class or ""
    description = ""

    if not class_name:
        for cls in _CLASS_NAMES:
            if re.search(rf"\b{cls}\b", text, re.I):
                class_name = cls
                break
    if not class_name:
        class_name = "Barbarian"
        warnings.append("Could not detect class from text; defaulted to 'Barbarian' (edit YAML if needed).")

    primary_stat = _CLASS_PRIMARY_STAT.get(class_name.lower(), "Strength")
    slots_acc: dict[str, dict[str, Any]] = {}
    current_slot: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        low_heading = re.sub(r"\s*\(\d+\)\s*$", "", line.lower().strip(": -•*"))
        if low_heading in ("faq", "frequently asked questions", "comments", "leave a comment", "similar builds"):
            if len(slots_acc) >= 3:
                break
            current_slot = None
            continue
        if low_heading in _SECTION_STOP_HEADERS:
            current_slot = None
            continue
        if line.lower() in _NOISE_PASTE_LINES:
            continue

        # Top-level metadata
        m_title = re.match(r"^(?:build|name|title)\s*:\s*(.+)$", line, re.I)
        if m_title:
            build_name = m_title.group(1).strip()
            continue
        m_cls = re.match(r"^class\s*:\s*(.+)$", line, re.I)
        if m_cls:
            class_name = m_cls.group(1).strip().title()
            primary_stat = _CLASS_PRIMARY_STAT.get(class_name.lower(), "Strength")
            continue
        m_desc = re.match(r"^description\s*:\s*(.+)$", line, re.I)
        if m_desc:
            description = m_desc.group(1).strip()
            continue

        # Pipe-separated table row: 'Helm | Tuskhelm of Joritz the Mighty | Strength, Max Life, CDR'
        if "|" in line and line.count("|") >= 2:
            cols = [c.strip() for c in line.strip("|").split("|")]
            sl = _detect_slot_from_heading(cols[0])
            if sl:
                current_slot = sl
                bucket = slots_acc.setdefault(sl, _empty_slot_bucket())
                if cols[1]:
                    kind, label = _classify_item_or_aspect(cols[1])
                    bucket["uniques" if kind == "unique" else "aspects"].append(label)
                if len(cols) >= 3 and cols[2]:
                    for tok in re.split(r"[,;/]+", cols[2]):
                        k, d, ok = _normalize_affix_token(tok, primary_stat=primary_stat)
                        if k:
                            bucket["affixes"].append((k, d))
                            if not ok:
                                warnings.append(f"[{sl}] Unrecognized affix '{tok.strip()}' kept as '{k}'.")
                if len(cols) >= 4 and cols[3]:
                    bucket["tempers"].extend([t.strip() for t in re.split(r"[,;/]+", cols[3]) if t.strip()])
                continue

        # Tab-separated row (copied straight from HTML tables on Mobalytics/Maxroll)
        if "\t" in line:
            cols = [c.strip() for c in line.split("\t") if c.strip()]
            if cols and cols[0].lower() in _EXACT_STANDALONE_SLOTS:
                sl = _EXACT_STANDALONE_SLOTS[cols[0].lower()]
                current_slot = sl
                bucket = slots_acc.setdefault(sl, _empty_slot_bucket())
                for extra in cols[1:]:
                    ua = _looks_like_known_unique_or_aspect(extra)
                    if ua:
                        bucket["uniques" if ua[0] == "unique" else "aspects"].append(ua[1])
                    else:
                        for tok in re.split(r"[,;/]+", extra):
                            k, d, ok = _normalize_affix_token(tok, primary_stat=primary_stat)
                            if k and ok:
                                bucket["affixes"].append((k, d))
                continue

        # Standalone colon-less slot heading (browser Ctrl+C from Mobalytics / D4Builds / Maxroll)
        low_clean = re.sub(r"[\[\]:]+", "", line).strip().lower()
        if low_clean in _EXACT_STANDALONE_SLOTS and ":" not in line:
            current_slot = _EXACT_STANDALONE_SLOTS[low_clean]
            slots_acc.setdefault(current_slot, _empty_slot_bucket())
            continue

        # Sub-fields belonging to the current slot
        if current_slot is not None:
            bucket = slots_acc[current_slot]
            m_aff = re.match(r"^(?:affixes|stats|priorities)\s*:\s*(.+)$", line, re.I)
            if m_aff:
                for tok in re.split(r"[,;/]+", m_aff.group(1)):
                    k, d, ok = _normalize_affix_token(tok, primary_stat=primary_stat)
                    if k:
                        bucket["affixes"].append((k, d))
                        if not ok:
                            warnings.append(f"[{current_slot}] Unrecognized affix '{tok.strip()}' kept as '{k}'.")
                continue

            m_tmp = re.match(r"^(?:tempers?|tempering)\s*:\s*(.+)$", line, re.I)
            if m_tmp:
                bucket["tempers"].extend([t.strip() for t in re.split(r"[,;/]+", m_tmp.group(1)) if t.strip()])
                continue

            m_gem = re.match(r"^(?:gems?|runes?|sockets?)\s*:\s*(.+)$", line, re.I)
            if m_gem:
                bucket["gems"].extend([g.strip() for g in re.split(r"[,;/]+", m_gem.group(1)) if g.strip()])
                continue

            m_mw = re.match(r"^(?:masterwork(?:ing)?|mw)\s*:\s*(.+)$", line, re.I)
            if m_mw:
                bucket["masterwork"].extend([m.strip() for m in re.split(r"[,;/]+", m_mw.group(1)) if m.strip()])
                continue

            m_asp = re.match(r"^(?:aspect|unique|item)\s*:\s*(.+)$", line, re.I)
            if m_asp:
                kind, label = _classify_item_or_aspect(m_asp.group(1))
                bucket["uniques" if kind == "unique" else "aspects"].append(label)
                continue

            m_note = re.match(r"^(?:note|tip)\s*:\s*(.+)$", line, re.I)
            if m_note:
                bucket["notes"] = m_note.group(1).strip()
                continue

        # Slot heading with colon: 'Helm: Tuskhelm of Joritz the Mighty' or 'Pants:'
        m_slot = re.match(r"^\[?([A-Za-z0-9 \-]+?)\]?\s*:\s*(.*)$", line)
        if m_slot:
            sl = _detect_slot_from_heading(m_slot.group(1))
            if sl:
                current_slot = sl
                bucket = slots_acc.setdefault(sl, _empty_slot_bucket())
                rhs = m_slot.group(2).strip()
                if rhs:
                    kind, label = _classify_item_or_aspect(rhs)
                    bucket["uniques" if kind == "unique" else "aspects"].append(label)
                continue

        # Lines directly under a slot (bulleted OR bare lines from browser Ctrl+C!)
        if current_slot is not None:
            bucket = slots_acc[current_slot]
            # Temper line copied from D4Builds ('Maximum Life (Worldly Endurance - Defensive)')
            if "(" in line and " - " in line and len(line) < 90:
                clean_t = re.sub(r"\s*\([^)]*\)\s*$", "", line).strip()
                if clean_t:
                    bucket["tempers"].append(clean_t)
                    continue

            # Explicit bullet line
            if re.match(r"^[\-\*\u2022]\s+", line):
                k, d, ok = _normalize_affix_token(line, primary_stat=primary_stat)
                if k:
                    bucket["affixes"].append((k, d))
                    if not ok:
                        warnings.append(f"[{current_slot}] Unrecognized affix '{line}' kept as '{k}'.")
                continue

            # Bare Unique / Aspect line copied from browser
            ua = _looks_like_known_unique_or_aspect(line)
            if ua is not None:
                bucket["uniques" if ua[0] == "unique" else "aspects"].append(ua[1])
                continue

            # Bare Gem or Rune line copied from browser (e.g. 'Ruby', 'Grand Diamond', 'Igni', 'Bac+Tec')
            gr = _looks_like_gem_or_rune(line)
            if gr is not None:
                bucket["gems"].append(gr)
                continue

            # Bare known affix line copied from browser (e.g. 'Strength', 'Cooldown Reduction', 'Primary Core Stat')
            if len(line) <= 65 and not re.match(r"^to\s+rank\s+\d+$", line, re.I):
                k, d, ok = _normalize_affix_token(line, primary_stat=primary_stat)
                if k and ok and not k.startswith("to_rank_"):
                    bucket["affixes"].append((k, d))
                    continue

    # Prune empty slot buckets accidentally triggered by sidebar nav labels (e.g. 'Weapon' in top menu)
    non_empty_slots = {
        sl: b
        for sl, b in slots_acc.items()
        if b["affixes"] or b["uniques"] or b["aspects"] or b["tempers"] or b["gems"]
    }
    return _build_yaml_dict(build_name, class_name, description, non_empty_slots or slots_acc), warnings


def _extract_from_local_html(html_text: str, filename_stem: str) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Parse a user-saved local browser HTML file (Ctrl+S) without any network requests."""
    if "builder__gear__item" in html_text or "builder__stats__group" in html_text:
        d4_data, d4_warns, d4_err = parse_d4builds_dom(html_text, url=f"local:{filename_stem}")
        if d4_data and not d4_err:
            d4_data["description"] = f"Imported from local saved HTML ({filename_stem})"
            return d4_data, d4_warns, None

    if "userGeneratedDocumentBySlug" in html_text or (
        "__PRELOADED_STATE__" in html_text and "mobalytics" in html_text.lower()
    ):
        m_data, m_warns, m_err = parse_mobalytics_html(html_text, url=f"local:{filename_stem}")
        if m_data and not m_err:
            m_data["description"] = f"Imported from local saved Mobalytics HTML ({filename_stem})"
            return m_data, m_warns, None

    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    page_title = (
        html_lib.unescape(re.sub(r"\s+", " ", m_title.group(1))).strip()
        if m_title
        else filename_stem.replace("_", " ").title()
    )
    page_title = re.sub(r"\s*[\-|–|·]\s*(?:Maxroll|Mobalytics|D4\s*Builds|Diablo\s*4).*$", "", page_title, flags=re.I).strip()

    cleaned = re.sub(r"<(script|style|nav|footer|svg|noscript)[^>]*>.*?</\1>", "\n", html_text, flags=re.I | re.S)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    cleaned = html_lib.unescape(cleaned)
    cleaned = re.sub(r"\n{2,}", "\n", cleaned)

    data, warnings = parse_build_text(cleaned, default_name=page_title or filename_stem)
    if "mobalytics" in html_text.lower():
        data = enrich_build_dict_from_mobalytics_dom_or_text(data, text=cleaned, html_text=html_text)
    if not data.get("slots") and not data.get("skills") and not data.get("paragon"):
        return (
            None,
            warnings,
            "Could not extract gear slots from the saved HTML file. "
            "Try opening the build in your browser, pressing Ctrl+A then Ctrl+C, and pasting the text directly.",
        )
    data["description"] = f"Imported from local saved HTML ({filename_stem})"
    return data, warnings, None


def _extract_from_html_or_next_data(html_text: str, url: str) -> tuple[dict[str, Any] | None, list[str], str | None]:
    low = html_text.lower()
    for marker in _BOT_BLOCK_MARKERS:
        if marker in low:
            return (
                None,
                [],
                "The planner website presented bot protection / CAPTCHA. "
                "Please copy the gear table text in your browser (Ctrl+C) and paste it into Import Build instead.",
            )

    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    page_title = re.sub(r"\s+", " ", m_title.group(1)).strip() if m_title else "Imported Planner Build"
    page_title = re.sub(r"\s*[\-|–|·]\s*(?:Maxroll|Mobalytics|D4\s*Builds).*$", "", page_title, flags=re.I).strip()

    text_only = re.sub(r"<(script|style)[^>]*>.*?</\1>", "\n", html_text, flags=re.I | re.S)
    text_only = re.sub(r"<[^>]+>", "\n", text_only)
    text_only = re.sub(r"\n{2,}", "\n", text_only)

    data, warnings = parse_build_text(text_only, default_name=page_title or "Imported Build")
    if not data.get("slots"):
        return (
            None,
            warnings,
            f"Fetched '{url}', but could not extract gear slots from the page. "
            "Highlight the gear/affix list in your browser (Ctrl+C) and paste it into Import Build.",
        )
    data["description"] = f"Imported from {url}"
    return data, warnings, None


def import_build(
    source: str | Path,
    builds_dir: str | Path,
    override_name: str | None = None,
    timeout_s: float = 20.0,
) -> ImportResult:
    """Import a Diablo IV build from Maxroll, D4Builds, generic URL, local file, or pasted text."""
    out_dir = Path(builds_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = str(source).strip()
    if not raw:
        return ImportResult(success=False, error="Import source cannot be empty.")

    source_kind = "text"
    warnings: list[str] = []
    data: dict[str, Any] | None = None

    # 1. URL handling (site-specific native importers first!)
    if raw.startswith("http://") or raw.startswith("https://"):
        # 1a. Maxroll native JSON/Remix importer (zero JS needed!)
        if is_maxroll_url(raw):
            source_kind = "maxroll"
            data, warnings, err = import_maxroll_url(raw, timeout_s=timeout_s)
            if err:
                return ImportResult(success=False, source_kind="maxroll", warnings=warnings, error=err)

        # 1b. D4Builds JS-rendered DOM importer (uses local Edge/Chrome --dump-dom)
        elif is_d4builds_url(raw):
            source_kind = "d4builds"
            data, warnings, err = import_d4builds_url(raw, timeout_s=max(timeout_s, 25.0))
            if err:
                return ImportResult(success=False, source_kind="d4builds", warnings=warnings, error=err)

        # 1c. Mobalytics & generic URLs (try standard HTTP first, never bypass Cloudflare/CAPTCHA)
        else:
            source_kind = "url"
            if "mobalytics.gg" in raw.lower() or is_mobalytics_url(raw):
                return ImportResult(
                    success=False,
                    source_kind="url",
                    error=(
                        "Mobalytics protects pages with Cloudflare anti-bot verification (automated bypass is disabled). "
                        "Use the 1-Click Browser Bookmarklet on the open Mobalytics tab (or Save Page Ctrl+S as .html, "
                        "or Ctrl+A then Ctrl+C) to import Gear, Skills, Specialization & 21x21 Paragon Boards!"
                    ),
                )
            req = urllib.request.Request(
                raw,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "text/html,application/json,text/plain,*/*",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                    body = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as exc:
                if exc.code in (403, 429, 503):
                    return ImportResult(
                        success=False,
                        source_kind="url",
                        error=(
                            f"Planner site returned HTTP {exc.code} (rate-limit / bot protection). "
                            "Copy the build gear text from your browser (Ctrl+C) and paste it directly here."
                        ),
                    )
                return ImportResult(success=False, source_kind="url", error=f"HTTP error {exc.code} fetching {raw}")
            except Exception as exc:
                return ImportResult(success=False, source_kind="url", error=f"Network error fetching {raw}: {exc}")

            body_strip = body.strip()
            if body_strip.startswith("{"):
                source_kind = "json"
                data = json.loads(body_strip)
            elif "<html" in body_strip.lower() or "<!doctype" in body_strip.lower():
                data, warnings, err = _extract_from_html_or_next_data(body_strip, raw)
                if err and "bot protection" not in err.lower():
                    # Retry once with local Edge/Chrome JS rendering for non-blocked SPAs
                    dom, dom_err = dump_js_rendered_dom(raw, timeout_s=max(timeout_s, 20.0))
                    if dom and not dom_err:
                        data, warnings, err = _extract_from_html_or_next_data(dom, raw)
                    elif dom_err:
                        err = dom_err
                if err:
                    return ImportResult(success=False, source_kind="url", warnings=warnings, error=err)
            else:
                data, warnings = parse_build_text(body_strip)
    else:
        # 2. Local file path or pasted raw text/JSON
        p = Path(raw)
        if "\n" not in raw and len(raw) < 260 and p.exists() and p.is_file():
            content = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix.lower() in (".yaml", ".yml"):
                data = yaml.safe_load(content)
                source_kind = "yaml"
            elif p.suffix.lower() == ".json":
                data = json.loads(content)
                source_kind = "json"
            elif p.suffix.lower() in (".html", ".htm"):
                data, warnings, err = _extract_from_local_html(content, p.stem)
                source_kind = "html"
                if err:
                    return ImportResult(success=False, source_kind="html", warnings=warnings, error=err)
            else:
                data, warnings = parse_build_text(content, default_name=p.stem.replace("_", " ").title())
                source_kind = "text"
        else:
            if raw.startswith("{"):
                source_kind = "json"
                data = json.loads(raw)
            else:
                source_kind = "text"
                data, warnings = parse_build_text(raw)

    if not isinstance(data, dict) or not data.get("slots"):
        return ImportResult(
            success=False,
            source_kind=source_kind,
            warnings=warnings,
            error=(
                "Could not find any recognizable equipment slots (e.g. 'Helm', 'Gloves', 'Pants', 'Weapon') "
                "in the provided build input."
            ),
        )

    if override_name:
        data["name"] = override_name.strip()
        data["id"] = slugify_affix(f"{data.get('class', 'd4')}_{override_name}")[:48]

    out_path = out_dir / f"{data['id']}.yaml"
    out_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    profile = load_build_profile(out_path)
    return ImportResult(
        success=True,
        profile=profile,
        output_path=out_path,
        source_kind=source_kind,
        warnings=warnings,
    )
