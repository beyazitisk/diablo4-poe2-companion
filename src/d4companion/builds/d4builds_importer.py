from __future__ import annotations

import html as html_lib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from d4companion.data import lookup_aspect_source, lookup_unique_source
from d4companion.parsing.affix_catalog import match_affix_label, slugify_affix

_CLASS_PRIMARY_STAT: dict[str, str] = {
    "barbarian": "Strength",
    "sorcerer": "Intelligence",
    "necromancer": "Intelligence",
    "warlock": "Intelligence",
    "rogue": "Dexterity",
    "spiritborn": "Dexterity",
    "druid": "Willpower",
}

_SLOT_NAME_MAP: dict[str, str] = {
    "helm": "helm",
    "chest armor": "chest",
    "chest": "chest",
    "gloves": "gloves",
    "pants": "pants",
    "boots": "boots",
    "amulet": "amulet",
    "ring 1": "ring",
    "ring 2": "ring",
    "ring": "ring",
    "weapon": "one_handed_weapon",
    "bludgeoning weapon": "two_handed_weapon",
    "slashing weapon": "two_handed_weapon",
    "two-handed weapon": "two_handed_weapon",
    "dual-wield weapon 1": "one_handed_weapon",
    "dual-wield weapon 2": "one_handed_weapon",
    "ranged weapon": "two_handed_weapon",
    "offhand": "offhand",
    "off-hand": "offhand",
    "focus": "offhand",
    "shield": "offhand",
    "totem": "offhand",
}

_SKIP_PLACEHOLDERS = {
    "transfigure",
    "horadric affix",
    "select stat",
    "choose stat",
    "wand",
    "dagger",
    "sword",
    "axe",
    "mace",
    "staff",
    "bow",
    "crossbow",
    "polearm",
    "focus",
    "shield",
    "totem",
}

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


def find_local_chromium_browser() -> Path | None:
    """Locate Microsoft Edge or Google Chrome on Windows/Linux for clean JS SPA rendering."""
    candidates: list[Path] = []
    if sys.platform == "win32":
        candidates.extend(
            [
                Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            ]
        )
    else:
        for exe in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(exe)
            if found:
                candidates.append(Path(found))

    for p in candidates:
        if p.exists():
            return p
    return None


def dump_js_rendered_dom(url: str, timeout_s: float = 20.0) -> tuple[str | None, str | None]:
    """Render a JS SPA page using the user's locally installed Edge/Chrome (`--headless=new --dump-dom`).

    Never bypasses CAPTCHAs or Cloudflare challenges — immediately reports a block if encountered.
    """
    browser = find_local_chromium_browser()
    if browser is None:
        return (
            None,
            "No local Edge/Chrome browser found for rendering JS build planners. "
            "Copy the gear table text from your browser and paste it directly into Import Build.",
        )

    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--disable-extensions",
        "--virtual-time-budget=9000",
        "--dump-dom",
        url,
    ]
    creationflags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired:
        return None, f"Timed out waiting for local browser to render {url}."
    except Exception as exc:
        return None, f"Failed launching local browser: {exc}"

    dom = proc.stdout or ""
    if not dom.strip():
        return None, f"Local browser returned empty DOM for {url}."

    low = dom.lower()
    for marker in _BOT_BLOCK_MARKERS:
        if marker in low:
            return (
                None,
                "This website displayed a Cloudflare / anti-bot challenge. "
                "Open the build in your normal browser, copy the gear & affix list (Ctrl+C), and paste it here.",
            )
    return dom, None


def is_d4builds_url(url: str) -> bool:
    return "d4builds.gg/" in url.lower()


def _detect_class_from_title(text: str) -> str:
    for cls in ("Barbarian", "Sorcerer", "Druid", "Necromancer", "Rogue", "Spiritborn", "Warlock"):
        if re.search(rf"\b{cls}\b", text, re.I):
            return cls
    return "Barbarian"


def _default_phrases(aspect_name: str) -> list[str]:
    stripped = re.sub(r"\b(?:aspect|of|the)\b", "", aspect_name, flags=re.I)
    words = [w.strip("'s") for w in re.findall(r"[A-Za-z]{4,}", stripped)]
    return words[:3] or [aspect_name]


def parse_d4builds_dom(html_text: str, url: str = "") -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Parse a rendered D4Builds.gg build page DOM into our YAML build dict."""
    warnings: list[str] = []

    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.I | re.S)
    raw_title = html_lib.unescape(m_title.group(1)).strip() if m_title else "D4Builds Imported Build"
    build_name = re.sub(r"\s*(?:Build Guide\s*-\s*Diablo 4.*|[·|–-]\s*D4\s*Builds.*)$", "", raw_title, flags=re.I).strip()
    if not build_name or "page not found" in build_name.lower():
        return None, warnings, f"D4Builds URL returned '{raw_title}' (build not found)."

    class_name = _detect_class_from_title(raw_title + " " + html_text[:3000])
    primary_stat = _CLASS_PRIMARY_STAT.get(class_name.lower(), "Strength")

    slots_acc: dict[str, dict[str, Any]] = {}

    def _bucket(slot: str) -> dict[str, Any]:
        return slots_acc.setdefault(
            slot,
            {"affixes": [], "uniques": [], "aspects": [], "tempers": [], "gems": []},
        )

    # 1. Parse Gear Items (Uniques / Mythics / Aspects + Gems/Runes)
    gear_chunks = re.split(r'<div class="builder__gear__item\b', html_text)[1:]
    for chunk in gear_chunks:
        chunk = chunk[:3500]
        if chunk.startswith(' disabled'):
            continue
        m_slot = re.search(r'<div class="builder__gear__slot"[^>]*>(.*?)</div>', chunk, re.S)
        m_name = re.search(r'<div class="builder__gear__name([^"]*)"[^>]*>(.*?)</div>', chunk, re.S)
        if not m_slot or not m_name:
            continue
        slot_raw = html_lib.unescape(re.sub(r"<[^>]+>", "", m_slot.group(1))).strip().lower()
        slot = _SLOT_NAME_MAP.get(slot_raw)
        if not slot:
            continue
        name_cls = m_name.group(1).lower()
        item_name = html_lib.unescape(re.sub(r"<[^>]+>", "", m_name.group(2))).strip()
        if not item_name:
            continue

        b = _bucket(slot)
        is_unique_or_mythic = ("--unique" in name_cls) or ("--mythic" in name_cls) or (
            "aspect" not in item_name.lower() and "uniques/" in chunk.lower()
        )
        if is_unique_or_mythic:
            b["uniques"].append({"name": item_name, "source": lookup_unique_source(item_name)})
        else:
            b["aspects"].append(
                {
                    "name": item_name,
                    "match_phrases": _default_phrases(item_name),
                    "source": lookup_aspect_source(item_name),
                }
            )

        # Gems / Runes inside this gear card
        for m_gem in re.finditer(r'builder__gem__icon[^>]*><img[^>]+alt="([^"]+)"', chunk):
            gname = html_lib.unescape(m_gem.group(1)).strip()
            if gname:
                b["gems"].append(gname)

    # 2. Parse Stat Priority Groups (Affixes, Greater Affix priority, and Tempering Stats)
    stat_groups = re.split(r'<div class="builder__stats__group\b', html_text)[1:]
    for grp in stat_groups:
        grp = grp[:12000]
        m_slot = re.search(r'<div class="builder__stats__slot"[^>]*>(.*?)</div>', grp, re.S)
        if not m_slot:
            continue
        slot_raw = html_lib.unescape(re.sub(r"<[^>]+>", "", m_slot.group(1))).strip().lower()
        slot = _SLOT_NAME_MAP.get(slot_raw)
        if not slot:
            continue
        b = _bucket(slot)

        stat_blocks = re.split(r'<div class="builder__stat">', grp)[1:]
        for sb in stat_blocks:
            sb = sb[:1500]
            m_span = re.search(r"<span>(.*?)</span>", sb, re.S)
            if not m_span:
                continue
            stat_txt = html_lib.unescape(re.sub(r"<[^>]+>", "", m_span.group(1))).strip()
            if not stat_txt or stat_txt.lower() in _SKIP_PLACEHOLDERS:
                continue
            if stat_txt.lower() == "primary core stat":
                stat_txt = primary_stat

            is_ga_prio = "greater__affix__button--filled" in sb
            is_temper = 'alt="Tempering Stat"' in sb or ("(" in stat_txt and " - " in stat_txt)

            if is_temper:
                # Strip manual suffix like 'Maximum Life (Worldly Endurance - Defensive)' -> keep readable
                clean_t = re.sub(r"\s*\([^)]*\)\s*$", "", stat_txt).strip() or stat_txt
                b["tempers"].append(clean_t)
                continue

            # D4Builds Horadric/Transfigure stat slots can hold a Legendary Aspect name (e.g. 'Aspect of Anger Management')
            if "aspect" in stat_txt.lower():
                b["aspects"].append(
                    {
                        "name": stat_txt,
                        "match_phrases": _default_phrases(stat_txt),
                        "source": lookup_aspect_source(stat_txt),
                    }
                )
                continue

            key, disp, score = match_affix_label(stat_txt, score_cutoff=78.0)
            if key and key != "unknown_affix":
                b["affixes"].append((key, disp or stat_txt, is_ga_prio))
                if score < 78.0:
                    warnings.append(f"[{slot}] D4Builds affix '{stat_txt}' kept as '{key}'.")

    if not slots_acc:
        return None, warnings, "Could not find any gear or stat priority blocks in D4Builds page."

    out_slots: dict[str, Any] = {}
    for slot, cfg in slots_acc.items():
        seen_k: set[str] = set()
        affixes_list: list[dict[str, Any]] = []
        # Sort GA-flagged affixes to the front while preserving order
        ordered = sorted(enumerate(cfg["affixes"]), key=lambda pair: (0 if pair[1][2] else 1, pair[0]))
        for idx, (_orig, (k, d, is_ga)) in enumerate(ordered):
            if k in seen_k:
                continue
            seen_k.add(k)
            prio = "core" if (is_ga or idx < 2) else ("high" if idx < 4 else "useful")
            affixes_list.append({"key": k, "priority": prio, "display_name": d})

        slot_obj: dict[str, Any] = {
            "min_rarity": "legendary" if cfg["uniques"] else "rare",
            "min_matches_keep": min(3, max(2, len(affixes_list) - 1)) if affixes_list else 2,
            "affixes": affixes_list[:6],
        }
        if cfg["uniques"]:
            seen_u: set[str] = set()
            slot_obj["preferred_uniques"] = [
                u for u in cfg["uniques"] if not (u["name"] in seen_u or seen_u.add(u["name"]))
            ]
        if cfg["aspects"]:
            seen_a: set[str] = set()
            slot_obj["preferred_aspects"] = [
                a for a in cfg["aspects"] if not (a["name"] in seen_a or seen_a.add(a["name"]))
            ]
        if cfg["tempers"]:
            slot_obj["recommended_tempers"] = list(dict.fromkeys(cfg["tempers"]))[:3]
        if cfg["gems"]:
            slot_obj["recommended_gems"] = list(dict.fromkeys(cfg["gems"]))[:2]
        out_slots[slot] = slot_obj

    # 3. Optional Skill Bar & Mercenary extraction from D4Builds DOM (when present)
    skill_bar: list[str] = []
    for m_sk in re.finditer(r'skill__bar__slot[^>]*>.*?<img[^>]+alt="([^"]+)"', html_text, re.S):
        sk_name = html_lib.unescape(m_sk.group(1)).strip()
        if sk_name and sk_name not in skill_bar:
            skill_bar.append(sk_name)

    build_id = slugify_affix(f"{class_name}_{build_name}")[:48]
    result_dict: dict[str, Any] = {
        "schema_version": "1.2",
        "id": build_id,
        "name": build_name,
        "class": class_name,
        "description": f"Imported from D4Builds: {url}" if url else "Imported from D4Builds.",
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
    if skill_bar:
        result_dict["skills"] = {
            "skill_bar": skill_bar[:6],
            "allocations": [
                {"name": sk, "cluster": "Active Skill", "points": 5, "max_points": 5, "kind": "active"}
                for sk in skill_bar[:6]
            ],
        }
    return result_dict, warnings, None


def import_d4builds_url(url: str, timeout_s: float = 25.0) -> tuple[dict[str, Any] | None, list[str], str | None]:
    dom, err = dump_js_rendered_dom(url, timeout_s=timeout_s)
    if err or not dom:
        return None, [], err or "Failed rendering D4Builds page."
    return parse_d4builds_dom(dom, url=url)
