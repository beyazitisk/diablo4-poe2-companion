from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz, process

from d4companion.data.drop_sources import _load_catalog, lookup_aspect_source, lookup_unique_source
from d4companion.parsing.affix_catalog import match_affix_label, slugify_affix

from .loader import load_build_profile
from .schema import BuildProfile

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

_SLOT_HEADER_ALIASES: tuple[tuple[str, str], ...] = (
    ("two-handed", "two_handed_weapon"),
    ("two handed", "two_handed_weapon"),
    ("2h weapon", "two_handed_weapon"),
    ("2h bludgeoning", "two_handed_weapon"),
    ("2h slashing", "two_handed_weapon"),
    ("2h mace", "two_handed_weapon"),
    ("2h sword", "two_handed_weapon"),
    ("2h axe", "two_handed_weapon"),
    ("bludgeoning", "two_handed_weapon"),
    ("slashing", "two_handed_weapon"),
    ("polearm", "two_handed_weapon"),
    ("staff", "two_handed_weapon"),
    ("crossbow", "two_handed_weapon"),
    ("bow", "two_handed_weapon"),
    ("one-handed", "one_handed_weapon"),
    ("one handed", "one_handed_weapon"),
    ("1h weapon", "one_handed_weapon"),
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

_CLASS_NAMES = (
    "Barbarian",
    "Druid",
    "Necromancer",
    "Rogue",
    "Sorcerer",
    "Spiritborn",
)

_BOT_BLOCK_MARKERS = (
    "cf-browser-verification",
    "just a moment...",
    "attention required! | cloudflare",
    "verify you are human",
    "g-recaptcha",
    "hcaptcha",
    "turnstile",
)


@dataclass
class ImportResult:
    success: bool
    profile: BuildProfile | None = None
    output_path: Path | None = None
    source_kind: str = "text"  # text | json | url
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def _normalize_affix_token(raw_token: str) -> tuple[str, str, bool]:
    """Return (canonical_key, display_name, recognized)."""
    tok = re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", raw_token).strip()
    # Strip leading GA / numeric hints like '(GA)', '+15%', '[Core]'
    tok = re.sub(r"\([^)]*\)", "", tok).strip()
    tok = re.sub(r"\[[^\]]*\]", "", tok).strip()
    tok = re.sub(r"^[+xX]?\d[\d,\.]*%?\s*", "", tok).strip()
    if not tok:
        return "", "", False

    low = tok.lower()
    if low in _ABBREV_MAP:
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

    # Check known uniques first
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

    # Heuristic: if explicitly tagged "(Unique)" or "(Mythic)"
    if re.search(r"\b(?:unique|mythic)\b", low):
        return "unique", re.sub(r"\s*\((?:unique|mythic)\)", "", cleaned, flags=re.I).strip()

    return "aspect", cleaned


def _default_aspect_phrases(aspect_name: str) -> list[str]:
    """Derive reasonable match_phrases from an aspect name when full text isn't provided."""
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
        # Deduplicate affixes preserving order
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
    """Parse pasted Maxroll/Mobalytics/D4Builds/plain-text build notes into a build profile dict."""
    warnings: list[str] = []
    build_name = default_name
    class_name = default_class or ""
    description = ""

    # Infer class from anywhere in text if not specified
    if not class_name:
        for cls in _CLASS_NAMES:
            if re.search(rf"\b{cls}\b", text, re.I):
                class_name = cls
                break
    if not class_name:
        class_name = "Barbarian"
        warnings.append("Could not detect class from text; defaulted to 'Barbarian' (edit YAML if needed).")

    slots_acc: dict[str, dict[str, Any]] = {}
    current_slot: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        # Top-level metadata
        m_title = re.match(r"^(?:build|name|title)\s*:\s*(.+)$", line, re.I)
        if m_title:
            build_name = m_title.group(1).strip()
            continue
        m_cls = re.match(r"^class\s*:\s*(.+)$", line, re.I)
        if m_cls:
            class_name = m_cls.group(1).strip().title()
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
                        k, d, ok = _normalize_affix_token(tok)
                        if k:
                            bucket["affixes"].append((k, d))
                            if not ok:
                                warnings.append(f"[{sl}] Unrecognized affix '{tok.strip()}' kept as '{k}'.")
                if len(cols) >= 4 and cols[3]:
                    bucket["tempers"].extend([t.strip() for t in re.split(r"[,;/]+", cols[3]) if t.strip()])
                continue

        # Sub-fields belonging to the current slot
        if current_slot is not None:
            bucket = slots_acc[current_slot]
            m_aff = re.match(r"^(?:affixes|stats|priorities)\s*:\s*(.+)$", line, re.I)
            if m_aff:
                for tok in re.split(r"[,;/]+", m_aff.group(1)):
                    k, d, ok = _normalize_affix_token(tok)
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

        # Slot heading: 'Helm: Tuskhelm of Joritz the Mighty' or '[Gloves]' or 'Pants:'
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

        # Bullet affix line directly under a slot ('- Strength', '* +Attack Speed')
        if current_slot is not None and re.match(r"^[\-\*\u2022]\s+", line):
            bucket = slots_acc[current_slot]
            k, d, ok = _normalize_affix_token(line)
            if k:
                bucket["affixes"].append((k, d))
                if not ok:
                    warnings.append(f"[{current_slot}] Unrecognized affix '{line}' kept as '{k}'.")
            continue

    return _build_yaml_dict(build_name, class_name, description, slots_acc), warnings


def _extract_from_html_or_next_data(html_text: str, url: str) -> tuple[dict[str, Any] | None, list[str], str | None]:
    low = html_text.lower()
    for marker in _BOT_BLOCK_MARKERS:
        if marker in low:
            return (
                None,
                [],
                "The planner website presented bot protection / CAPTCHA. "
                "Please copy the gear table text in your browser and paste it into Import Build instead.",
            )

    # Extract <title>
    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    page_title = re.sub(r"\s+", " ", m_title.group(1)).strip() if m_title else "Imported Planner Build"
    page_title = re.sub(r"\s*[\-|–|]\s*(?:Maxroll|Mobalytics|D4Builds).*$", "", page_title, flags=re.I).strip()

    # Strip tags to plain text lines and attempt text parser
    text_only = re.sub(r"<(script|style)[^>]*>.*?</\1>", "\n", html_text, flags=re.I | re.S)
    text_only = re.sub(r"<[^>]+>", "\n", text_only)
    text_only = re.sub(r"\n{2,}", "\n", text_only)

    data, warnings = parse_build_text(text_only, default_name=page_title or "Imported Build")
    if not data.get("slots"):
        return (
            None,
            warnings,
            f"Fetched '{url}', but the page uses client-side JS and did not expose static slot data. "
            "Copy the gear priority list from your browser and paste it into Import Build.",
        )
    data["description"] = f"Imported from {url}"
    return data, warnings, None


def import_build(
    source: str | Path,
    builds_dir: str | Path,
    override_name: str | None = None,
    timeout_s: float = 12.0,
) -> ImportResult:
    """Import a Diablo IV build from a planner URL, local text/JSON/YAML file, or pasted build text."""
    out_dir = Path(builds_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = str(source).strip()
    if not raw:
        return ImportResult(success=False, error="Import source cannot be empty.")

    source_kind = "text"
    warnings: list[str] = []
    data: dict[str, Any] | None = None

    # 1. URL fetch (Maxroll / Mobalytics / D4Builds / raw YAML/JSON URL)
    if raw.startswith("http://") or raw.startswith("https://"):
        source_kind = "url"
        req = urllib.request.Request(
            raw,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) D4BuildCompanion/0.1",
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
                        "Copy the build gear text from your browser and paste it directly into Import Build."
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
            if err:
                return ImportResult(success=False, source_kind="url", warnings=warnings, error=err)
        else:
            data, warnings = parse_build_text(body_strip)
    else:
        # 2. Local file path or pasted raw text/JSON
        p = Path(raw)
        if "\n" not in raw and len(raw) < 260 and p.exists() and p.is_file():
            content = p.read_text(encoding="utf-8")
            if p.suffix.lower() in (".yaml", ".yml"):
                data = yaml.safe_load(content)
                source_kind = "yaml"
            elif p.suffix.lower() == ".json":
                data = json.loads(content)
                source_kind = "json"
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
                "Could not find any recognizable equipment slots (e.g. 'Helm:', 'Gloves:', 'Pants:', '1H Weapon:') "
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
