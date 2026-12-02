from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from d4companion.data import lookup_aspect_source, lookup_unique_source
from d4companion.parsing.affix_catalog import match_affix_label, slugify_affix
from d4companion.paths import get_runtime_root

_DATA_MIN_URL = "https://assets-ng.maxroll.gg/d4-tools/game/data.min.json"
_DATA_EN_URL = "https://assets-ng.maxroll.gg/d4-tools/game/data.enus.json"
_PLANNER_API_URL = "https://planners.maxroll.gg/profiles/d4/{profile_id}"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json,text/html,*/*",
}

# Maxroll D4Planner slot IDs -> canonical d4companion slots
_MAXROLL_SLOT_MAP: dict[str, str] = {
    "4": "helm",
    "5": "chest",
    "8": "two_handed_weapon",
    "9": "two_handed_weapon",
    "11": "one_handed_weapon",
    "12": "one_handed_weapon",
    "13": "gloves",
    "14": "pants",
    "15": "boots",
    "16": "ring",
    "17": "ring",
    "18": "amulet",
}

_OFFHAND_TYPES = {"shield", "focus", "totem", "offhand"}
_TWO_HAND_TYPES = {"mace2h", "sword2h", "axe2h", "polearm", "staff", "bow", "crossbow", "glaive", "quarterstaff"}

_RESOURCE_PARAM_NAMES = {
    0: "Mana",
    1: "Fury",
    2: "Energy",
    3: "Essence",
    4: "Spirit",
    5: "Spirit",
    6: "Vigor",
}


def _cache_path() -> Path:
    return get_runtime_root() / ".cache" / "maxroll_d4_lookup.json"


def _strip_d4_markup(text: str) -> str:
    """Clean Maxroll/Diablo template tokens like '{c_important}Basic{/c}', '[{value}|%|]'."""
    s = re.sub(r"\{/?c(?:_[^}]*)?\}", "", text)
    s = re.sub(r"\[\{?[^]]*\]", "", s)
    s = re.sub(r"\{value\d*\}", "", s)
    s = re.sub(r"^\s*[+xX%\-\s]+(?=[A-Za-z])", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _aspect_name_from_en(key: str, en_entry: dict[str, Any]) -> str:
    prefix = (en_entry.get("prefix") or "").strip()
    suffix = (en_entry.get("suffix") or "").strip()
    if suffix.lower().startswith("of "):
        return f"Aspect {suffix}"
    if prefix:
        return f"{prefix} Aspect" if "aspect" not in prefix.lower() else prefix
    if suffix:
        return f"{suffix} Aspect" if "aspect" not in suffix.lower() else suffix
    return key.replace("_", " ").title()


def _phrases_from_desc(desc: str, aspect_name: str) -> list[str]:
    clean = _strip_d4_markup(desc)
    # Pick 2-3 distinctive multi-word / long-word phrases from aspect description
    words = [w.strip(".,;:!?()'\"") for w in clean.split() if len(w.strip(".,;:!?()'\"")) >= 5]
    seen: list[str] = []
    stop = {"deals", "dealing", "increased", "damage", "seconds", "every", "while", "after", "using", "their", "enemies", "enemy", "grant", "grants", "bonus", "effect"}
    for w in words:
        wl = w.lower()
        if wl not in stop and wl not in {x.lower() for x in seen}:
            seen.append(w)
        if len(seen) >= 3:
            break
    if len(seen) >= 2:
        return seen
    # Fallback to words from aspect name
    fallback = [w for w in re.findall(r"[A-Za-z]{4,}", aspect_name) if w.lower() not in ("aspect", "with", "from")]
    return fallback[:3] or [aspect_name]


def load_maxroll_lookup(timeout_s: float = 20.0, force_refresh: bool = False) -> dict[str, Any]:
    """Download & distill Maxroll's public data.min.json + data.enus.json into a compact local cache."""
    cp = _cache_path()
    if not force_refresh and cp.exists():
        try:
            cached = json.loads(cp.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("version") == 2 and cached.get("nids"):
                return cached
        except Exception:
            pass

    req_min = urllib.request.Request(_DATA_MIN_URL, headers=_HEADERS)
    req_en = urllib.request.Request(_DATA_EN_URL, headers=_HEADERS)
    with urllib.request.urlopen(req_min, timeout=timeout_s) as r1:
        data_min = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req_en, timeout=timeout_s) as r2:
        data_en = json.loads(r2.read().decode("utf-8", errors="replace"))

    classes = {
        str(cid): str(cinfo.get("name", "")).strip()
        for cid, cinfo in (data_min.get("classes") or {}).items()
        if isinstance(cinfo, dict)
    }

    attrs = data_min.get("attributes") or {}
    attr_descs = data_en.get("attributeDescriptions") or {}
    en_affixes = data_en.get("affixes") or {}
    en_items = data_en.get("items") or {}
    en_skills = data_en.get("skills") or {}
    # Map numeric skill ID -> English skill name (resolves '+N to {value1}' skill-rank affixes!)
    skill_id_to_name: dict[int, str] = {}
    for sk_key, sk_obj in (data_min.get("skills") or {}).items():
        if isinstance(sk_obj, dict) and "id" in sk_obj:
            en_sk = en_skills.get(sk_key) or {}
            sname = str(en_sk.get("name") or "").strip()
            if sname:
                skill_id_to_name[int(sk_obj["id"])] = sname

    nids: dict[str, dict[str, Any]] = {}
    for aff_key, aff_obj in (data_min.get("affixes") or {}).items():
        if not isinstance(aff_obj, dict) or "id" not in aff_obj:
            continue
        nid = str(aff_obj["id"])
        is_aspect = aff_obj.get("magicType") == 1 or aff_obj.get("affixType") == 1 or bool(aff_obj.get("power"))
        is_temper = "temper" in aff_key.lower() or aff_obj.get("category") == -1

        if is_aspect:
            en_entry = en_affixes.get(aff_key) or {}
            name = _aspect_name_from_en(aff_key, en_entry)
            desc = str(en_entry.get("desc") or "")
            nids[nid] = {
                "kind": "aspect",
                "name": name,
                "phrases": _phrases_from_desc(desc, name),
            }
            continue

        # Derive human affix label from attributeDescriptions
        label = ""
        aff_attrs = aff_obj.get("attributes") or []
        if aff_attrs and isinstance(aff_attrs[0], dict):
            aid = str(aff_attrs[0].get("id", ""))
            attr_name = (attrs.get(aid) or {}).get("name", "")
            raw_desc = attr_descs.get(attr_name, "")
            if raw_desc:
                param = aff_attrs[0].get("param")
                if "{value1}" in raw_desc and isinstance(param, int):
                    if param in skill_id_to_name:
                        raw_desc = raw_desc.replace("{value1}", skill_id_to_name[param])
                    elif param in _RESOURCE_PARAM_NAMES:
                        raw_desc = raw_desc.replace("{value1}", _RESOURCE_PARAM_NAMES[param])
                label = _strip_d4_markup(raw_desc)
            elif attr_name:
                label = attr_name.replace("_", " ").strip()

        if not label or label.lower() in ("to", "ranks to"):
            cleaned_key = re.sub(r"^(?:S\d+_|X\d+_|Tempered_|Generic_|CoreStat_|SkillRankBonus_|Barb_|Sorc_|Druid_|Rogue_|Necro_|Spiritborn_)+", "", aff_key)
            cleaned_key = re.sub(r"_Tier\d+$", "", cleaned_key)
            label = f"to {cleaned_key.replace('_', ' ').strip()}" if label.lower() == "to" else cleaned_key.replace("_", " ").strip()

        nids[nid] = {
            "kind": "temper" if is_temper else "affix",
            "label": label,
        }

    items_lookup: dict[str, dict[str, Any]] = {}
    for item_key, item_obj in (data_min.get("items") or {}).items():
        if not isinstance(item_obj, dict):
            continue
        en_it = en_items.get(item_key) or {}
        name = str(en_it.get("name") or "").strip()
        mtype = item_obj.get("magicType", 0)
        is_unique = mtype in (2, 3) or "unique" in item_key.lower() or "mythic" in item_key.lower()
        is_socket = item_key.startswith(("Gem_", "Rune_"))
        if is_unique or is_socket:
            items_lookup[item_key] = {
                "name": name or item_key,
                "is_unique": is_unique,
                "is_socket": is_socket,
                "type": str(item_obj.get("type") or ""),
                "families": list(item_obj.get("families") or []),
            }

    distilled = {
        "version": 2,
        "classes": classes,
        "nids": nids,
        "items": items_lookup,
    }
    try:
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(distilled, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return distilled


def is_maxroll_url(url: str) -> bool:
    low = url.lower()
    return "maxroll.gg/d4/" in low or "planners.maxroll.gg/profiles/d4/" in low


def _extract_planner_profile_from_url(url: str, timeout_s: float = 15.0) -> tuple[dict[str, Any] | None, str | None]:
    # Direct planner link: https://maxroll.gg/d4/planner/<id>#...
    m_plan = re.search(r"(?:maxroll\.gg/d4/planner|planners\.maxroll\.gg/profiles/d4)/([A-Za-z0-9_-]+)", url, re.I)
    if m_plan:
        pid = m_plan.group(1)
        api_url = _PLANNER_API_URL.format(profile_id=pid)
        req = urllib.request.Request(api_url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            obj = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(obj.get("data"), str):
            obj["data"] = json.loads(obj["data"])
        return obj, None

    # Build guide page: https://maxroll.gg/d4/build-guides/...
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        html_body = resp.read().decode("utf-8", errors="replace")

    m_ctx = re.search(r"window\.__remixContext\s*=\s*(\{.*?\});\s*</script>", html_body, re.S)
    if not m_ctx:
        return None, "Maxroll page did not contain embedded Remix planner data."
    ctx = json.loads(m_ctx.group(1))

    # Walk loaderData to find any dict containing 'plannerProfile' with 'data.profiles'
    def _find_pp(obj: Any) -> dict[str, Any] | None:
        if isinstance(obj, dict):
            pp = obj.get("plannerProfile")
            if isinstance(pp, dict) and isinstance(pp.get("data"), (dict, str)):
                if isinstance(pp["data"], str):
                    pp["data"] = json.loads(pp["data"])
                if isinstance(pp["data"], dict) and pp["data"].get("profiles"):
                    return pp
            for v in obj.values():
                hit = _find_pp(v)
                if hit is not None:
                    return hit
        elif isinstance(obj, list):
            for el in obj:
                hit = _find_pp(el)
                if hit is not None:
                    return hit
        return None

    pp = _find_pp(ctx)
    if pp is None:
        return None, "Could not locate embedded D4Planner profile inside Maxroll build guide."
    return pp, None


def _pick_best_profile(profiles: list[dict[str, Any]], active_idx: Any = None) -> dict[str, Any]:
    non_empty = [p for p in profiles if isinstance(p, dict) and p.get("items")]
    if not non_empty:
        return profiles[0]
    # Prefer a profile named 'Endgame' / 'Ancestral' / 'Midgame' over 'Starter' for the base slots
    for pref in ("endgame", "ancestral", "midgame", "mythic", "push"):
        for p in non_empty:
            if pref in str(p.get("name", "")).lower():
                return p
    if isinstance(active_idx, int) and 0 <= active_idx < len(profiles) and profiles[active_idx].get("items"):
        return profiles[active_idx]
    return non_empty[0]


def _resolve_slot_key(slot_id: str, item_type: str) -> str | None:
    if slot_id not in _MAXROLL_SLOT_MAP:
        return None
    base = _MAXROLL_SLOT_MAP[slot_id]
    tl = item_type.lower()
    if tl in _OFFHAND_TYPES:
        return "offhand"
    if tl in _TWO_HAND_TYPES:
        return "two_handed_weapon"
    return base


def _boss_hint_from_families(families: list[str]) -> str | None:
    fam_map = {
        "DurielUniques": "Echo of Duriel / Echo of Andariel (Lair Boss)",
        "AndarielUniques": "Echo of Duriel / Echo of Andariel (Lair Boss)",
        "VarshanUniques": "Echo of Varshan (Malignant Hearts — Tree of Whispers)",
        "GrigoireUniques": "Grigoire (Living Steel — Helltide)",
        "LordZirUniques": "Lord Zir (Exquisite Blood — Blood Maiden / World Bosses)",
        "BeastInTheIceUniques": "The Beast in the Ice (Distilled Fear — Nightmare Dungeons)",
        "UberUniques": "Mythic Unique — Duriel, Andariel, or Tormented Lair Bosses (or Craft: 2 Sparks + Runes)",
    }
    for f in families:
        if f in fam_map:
            return fam_map[f]
    return None


def import_maxroll_url(
    url: str,
    timeout_s: float = 15.0,
    lookup: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Fetch & convert a Maxroll D4 build guide or planner URL into our YAML build dict."""
    warnings: list[str] = []
    try:
        pp, err = _extract_planner_profile_from_url(url, timeout_s=timeout_s)
    except Exception as exc:
        return None, warnings, f"Failed fetching Maxroll URL: {exc}"
    if err or pp is None:
        return None, warnings, err or "Failed to extract Maxroll planner profile."

    try:
        lu = lookup if lookup is not None else load_maxroll_lookup(timeout_s=max(timeout_s, 20.0))
    except Exception as exc:
        return None, warnings, f"Failed downloading Maxroll D4 game-data table: {exc}"

    data = pp["data"]
    profiles = data.get("profiles") or []
    all_items = data.get("items") or {}
    if not profiles:
        return None, warnings, "Maxroll planner profile contains no gear variants."

    chosen = _pick_best_profile(profiles, active_idx=data.get("activeProfile"))
    build_name = str(pp.get("name") or chosen.get("name") or "Maxroll Imported Build").strip()
    raw_cls = pp.get("class")
    if isinstance(raw_cls, str) and raw_cls.strip():
        class_name = raw_cls.strip()
    else:
        class_name = lu["classes"].get(str(chosen.get("class", "")), "Barbarian")

    nids = lu["nids"]
    items_lu = lu["items"]

    slots_acc: dict[str, dict[str, Any]] = {}
    for slot_id, item_ref in (chosen.get("items") or {}).items():
        it = all_items.get(str(item_ref))
        if not isinstance(it, dict):
            continue
        item_key = str(it.get("id") or "")
        item_meta = items_lu.get(item_key) or {}
        slot = _resolve_slot_key(str(slot_id), item_meta.get("type", ""))
        if not slot:
            continue

        bucket = slots_acc.setdefault(
            slot,
            {"affixes": [], "uniques": [], "aspects": [], "tempers": [], "gems": [], "notes": ""},
        )

        # Unique / Mythic item check
        if item_meta.get("is_unique"):
            uname = item_meta["name"]
            boss_src = _boss_hint_from_families(item_meta.get("families", [])) or lookup_unique_source(uname)
            bucket["uniques"].append({"name": uname, "source": boss_src})

        # Explicit affixes
        for exp in it.get("explicits") or []:
            nid = str(exp.get("nid", ""))
            info = nids.get(nid)
            if not info or info.get("kind") == "aspect":
                continue
            label = info.get("label", "")
            key, disp, score = match_affix_label(label, score_cutoff=78.0)
            if key and key != "unknown_affix":
                bucket["affixes"].append((key, disp or label))
                if score < 78.0:
                    warnings.append(f"[{slot}] Maxroll affix '{label}' kept as '{key}'.")

        # Tempered affixes
        for tmp in it.get("tempered") or []:
            nid = str(tmp.get("nid", ""))
            info = nids.get(nid)
            if info and info.get("label"):
                bucket["tempers"].append(info["label"])

        # Legendary Aspects
        for asp in it.get("aspects") or []:
            nid = str(asp.get("nid", ""))
            info = nids.get(nid)
            if info and info.get("name"):
                aname = info["name"]
                bucket["aspects"].append(
                    {
                        "name": aname,
                        "match_phrases": info.get("phrases") or [aname],
                        "source": lookup_aspect_source(aname),
                    }
                )

        # Sockets (Gems & Runes)
        for sock_key in it.get("sockets") or []:
            smeta = items_lu.get(str(sock_key))
            sname = smeta["name"] if smeta else str(sock_key).replace("_", " ")
            bucket["gems"].append(sname)

    if not slots_acc:
        return None, warnings, "Maxroll planner variant had no recognized gear slots."

    out_slots: dict[str, Any] = {}
    for slot, cfg in slots_acc.items():
        seen_k: set[str] = set()
        affixes_list: list[dict[str, Any]] = []
        for idx, (k, d) in enumerate(cfg["affixes"]):
            if k in seen_k:
                continue
            seen_k.add(k)
            prio = "core" if idx < 2 else ("high" if idx < 4 else "useful")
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

    variant_name = chosen.get("name", "Endgame")
    build_id = slugify_affix(f"{class_name}_{build_name}")[:48]
    result_dict = {
        "schema_version": "1.1",
        "id": build_id,
        "name": build_name,
        "class": class_name,
        "description": f"Imported from Maxroll ({variant_name} variant): {url}",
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
    return result_dict, warnings, None
