from __future__ import annotations

import html as _html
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
_DATA_PTR_URL = "https://assets-ng.maxroll.gg/d4-tools/game/data.ptr.json"
_PLANNER_API_URL = "https://planners.maxroll.gg/profiles/d4/{profile_id}"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json,text/html,*/*",
}

# Maxroll D4Planner bodySlot IDs -> canonical d4companion slots (covers ALL 8 classes!)
_MAXROLL_SLOT_MAP: dict[str, str] = {
    "4": "helm",
    "5": "chest",
    "6": "offhand",             # Offhand / Focus / Totem / Shield (or dual-wield/2H resolved by item type)
    "7": "one_handed_weapon",   # Mainhand (1H or 2H Staff/Scythe/Glaive/Quarterstaff resolved by item type)
    "8": "two_handed_weapon",   # Barbarian 2H Bludgeoning
    "9": "two_handed_weapon",   # Barbarian 2H Slashing
    "10": "two_handed_weapon",  # Rogue 2H Ranged (Bow / Crossbow)
    "11": "one_handed_weapon",  # Dual-Wield Mainhand (Barbarian / Rogue / etc.)
    "12": "one_handed_weapon",  # Dual-Wield Offhand (or Shield resolved by item type)
    "13": "gloves",
    "14": "pants",
    "15": "boots",
    "16": "ring",
    "17": "ring",
    "18": "amulet",
}

_OFFHAND_TYPES = {
    "shield",
    "focus",
    "totem",
    "offhand",
    "offhandtotem",
    "focusbookoffhand",
    "amazon_shield",
    "shieldhth",
}
_TWO_HAND_TYPES = {
    "mace2h",
    "mace2hdruid",
    "sword2h",
    "axe2h",
    "scythe2h",
    "crossbow2h",
    "polearm",
    "staff",
    "staffdruid",
    "staffsorcerer",
    "bow",
    "crossbow",
    "glaive",
    "quarterstaff",
}
_ONE_HAND_KEY_TOKENS = ("1h", "dagger", "wand", "flail", "sword", "axe", "mace", "scythe", "spear")
_TWO_HAND_KEY_TOKENS = (
    "2h",
    "bow",
    "crossbow",
    "staff",
    "polearm",
    "glaive",
    "quarterstaff",
    "mace2h",
    "sword2h",
    "axe2h",
    "scythe2h",
)
_OFFHAND_KEY_TOKENS = ("shield", "focus", "totem", "offhand", "book")

_RESOURCE_PARAM_NAMES = {
    0: "Mana",
    1: "Fury",
    2: "Energy",
    3: "Essence",
    4: "Spirit",
    5: "Spirit",
    6: "Vigor",
}

# Fallback skill category names per class ID when data.enus.json omits expansion classes (5=Spiritborn, 6=Paladin, 7=Warlock)
_FALLBACK_SKILL_CATEGORIES: dict[str, list[str]] = {
    "0": ["Minor Destruction", "Major Destruction", "Defensive", "Conjuration", "Mastery", "Ultimate"],
    "1": ["Basic", "Spirit", "Defensive", "Wrath", "Companion", "Ultimate"],
    "2": ["Basic", "Fury", "Defensive", "Brawling", "Weapon Mastery", "Ultimate"],
    "3": ["Basic", "Combat", "Subterfuge", "Imbuement", "Agility", "Ultimate"],
    "4": ["Basic", "Essence", "Summoning", "Macabre", "Corruption", "Ultimate"],
    "5": ["Basic", "Core", "Focus", "Defensive", "Potency", "Ultimate"],
    "6": ["Basic", "Core", "Aura", "Valor", "Justice", "Ultimate"],
    "7": ["Basic", "Core", "Defensive", "Archfiend", "Sigil", "Ultimate"],
}


def _cache_path() -> Path:
    return get_runtime_root() / ".cache" / "maxroll_d4_lookup.json"


def _strip_d4_markup(text: str) -> str:
    """Clean Maxroll/Diablo template tokens like '{c_important}Basic{/c}', '{u}Vulnerable{/u}', '[{value}|%|]'."""
    s = re.sub(r"\{/?(?:c(?:_[^}]*)?|u|if:[^}]*|icon:[^}]*)\}", "", text)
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


def _clean_d4_desc(text: str, max_len: int = 165) -> str:
    """Strip Diablo IV color tags, conditional rank blocks, and raw math formulas from descriptions."""
    if not text:
        return ""
    s = re.sub(
        r"(?:\{if:[^}]*\}.*?\{/if\}\s*)+",
        lambda m: (re.findall(r"\{if:[^}]*\}(.*?)\{/if\}", m.group(0), flags=re.S)[-1].strip() + " "),
        text,
        flags=re.S,
    )
    s = re.sub(r"\{/?(?:c(?:_[^}]*)?|u|if:[^}]*|icon:[^}]*)\}", "", s)
    s = s.replace(r"\[+\]", "+").replace(r"\[x\]", "x")
    # Clean raw formula tokens like [25*(1+Sorc_Enchantment_Potency)|%|] -> X%
    s = re.sub(r"\[[^\]]*\|%x?\d*\|\]", "%", s)
    s = re.sub(r"\[[^\]]*\]", "", s)
    s = re.sub(r"\{value\d*\}", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        s = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return s


def load_maxroll_lookup(timeout_s: float = 20.0, force_refresh: bool = False) -> dict[str, Any]:
    """Download & distill Maxroll's public data.min.json + data.enus.json (+ data.ptr.json seasonal trees) (v5)."""
    cp = _cache_path()
    if not force_refresh and cp.exists():
        try:
            cached = json.loads(cp.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("version") == 7 and cached.get("nids"):
                return cached
        except Exception:
            pass

    req_min = urllib.request.Request(_DATA_MIN_URL, headers=_HEADERS)
    req_en = urllib.request.Request(_DATA_EN_URL, headers=_HEADERS)
    with urllib.request.urlopen(req_min, timeout=timeout_s) as r1:
        data_min = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req_en, timeout=timeout_s) as r2:
        data_en = json.loads(r2.read().decode("utf-8", errors="replace"))

    # Optional Season/PTR data supplement (adds Season 16 War Plan Tactics + Tyrael's Boons trees)
    data_ptr: dict[str, Any] = {}
    try:
        req_ptr = urllib.request.Request(_DATA_PTR_URL, headers=_HEADERS)
        with urllib.request.urlopen(req_ptr, timeout=min(timeout_s, 15.0)) as r3:
            raw_ptr = json.loads(r3.read().decode("utf-8", errors="replace"))
            if isinstance(raw_ptr, dict):
                data_ptr = raw_ptr
    except Exception:
        data_ptr = {}

    classes = {
        str(cid): str(cinfo.get("name", "")).strip()
        for cid, cinfo in (data_min.get("classes") or {}).items()
        if isinstance(cinfo, dict)
    }

    attrs = data_min.get("attributes") or {}
    attr_descs = data_en.get("attributeDescriptions") or {}
    en_affixes = data_en.get("affixes") or {}
    en_items = data_en.get("items") or {}
    en_skills = dict(data_en.get("skills") or {})
    ptr_skills = data_ptr.get("skills") or {}
    # Overlay any seasonal/new skills from data.ptr.json (already carries inline name + desc)
    for pk, pv in ptr_skills.items():
        if isinstance(pv, dict) and (pk not in en_skills or not (en_skills[pk] or {}).get("name")):
            en_skills[pk] = pv
    skill_cats_en = data_en.get("skillCategories") or {}

    # Map numeric skill ID -> English skill name AND skill_key -> compact metadata
    skill_id_to_name: dict[int, str] = {}
    skills_lookup: dict[str, dict[str, Any]] = {}
    all_min_skills = dict(data_min.get("skills") or {})
    for pk, pv in ptr_skills.items():
        if pk not in all_min_skills and isinstance(pv, dict):
            all_min_skills[pk] = pv

    for sk_key, sk_obj in all_min_skills.items():
        if not isinstance(sk_obj, dict):
            continue
        en_sk = en_skills.get(sk_key) or {}
        sname = str(en_sk.get("name") or "").strip()
        sdesc = _clean_d4_desc(str(en_sk.get("desc") or ""))
        if "id" in sk_obj and sname:
            skill_id_to_name[int(sk_obj["id"])] = sname
        # Map mod IDs -> English mod names (for Enhanced/Furious/Violent skill upgrades)
        mod_map: dict[str, str] = {}
        min_mods = sk_obj.get("mods") or []
        en_mods = en_sk.get("mods") or {}
        for idx, mobj in enumerate(min_mods):
            if not isinstance(mobj, dict) or "id" not in mobj:
                continue
            mid = str(mobj["id"])
            mname = ""
            if isinstance(en_mods, dict):
                em = en_mods.get(mid) or en_mods.get(str(idx)) or {}
                if isinstance(em, dict):
                    mname = str(em.get("name") or "").strip()
            elif isinstance(en_mods, list) and idx < len(en_mods) and isinstance(en_mods[idx], dict):
                mname = str(en_mods[idx].get("name") or "").strip()
            if mname:
                mod_map[mid] = mname

        cls_id = str(sk_obj.get("class", ""))
        cat_idx = sk_obj.get("category")
        cat_list = skill_cats_en.get(cls_id) or _FALLBACK_SKILL_CATEGORIES.get(cls_id) or []
        cluster_name = (
            str(cat_list[cat_idx])
            if isinstance(cat_idx, int) and 0 <= cat_idx < len(cat_list)
            else ("Key Passive" if sk_obj.get("type") == 2 else "Passive")
        )
        is_class_mech = any(
            tok in sk_key.lower()
            for tok in (
                "talent_mechanic",
                "enchantment",
                "spiritborn_jaguar_",
                "spiritborn_eagle_",
                "spiritborn_gorilla_",
                "spiritborn_centipede_",
                "paladin_oath",
                "warlock_classmechanic",
                "warlock_summon_legion_demon",
                "warlock_summon_vanguard_demon",
                "warlock_summon_mastermind_demon",
                "warlock_summon_ritualist_demon",
                "warlock_command_legion_demon",
                "warlock_command_vanguard_demon",
                "warlock_command_mastermind_demon",
                "warlock_command_ritualist_demon",
                "warlock_demonform",
                "_override",
                "weaponexpertise",
                "druid_passive_",
                "necromancer_skeleton",
                "necromancer_golem",
            )
        )
        is_spec_or_wp = is_class_mech or ("warplans_" in sk_key.lower())
        if sname or (is_spec_or_wp and sdesc):
            entry_sk: dict[str, Any] = {
                "name": sname,
                "cluster": "Specialization" if is_class_mech else cluster_name,
                "type": sk_obj.get("type", 0),
                "mods": mod_map,
            }
            if is_spec_or_wp and sdesc:
                entry_sk["desc"] = sdesc
            skills_lookup[sk_key] = entry_sk

    # Distill skill tree node_id -> reward info per tree (class trees + mercenary trees + War Plans trees)
    raw_rewards = dict(data_min.get("skillTreeRewards") or {})
    for rk, rv in (data_ptr.get("skillTreeRewards") or {}).items():
        if isinstance(rv, dict) and rk not in raw_rewards:
            raw_rewards[rk] = rv
    raw_trees = dict(data_min.get("skillTrees") or {})
    for tk, tv in (data_ptr.get("skillTrees") or {}).items():
        if isinstance(tv, dict) and (tk not in raw_trees or tk.startswith("Warplans_")):
            raw_trees[tk] = tv

    skill_trees_lookup: dict[str, dict[str, dict[str, Any]]] = {}
    for tree_name, tree_obj in raw_trees.items():
        if not isinstance(tree_obj, dict):
            continue
        node_map: dict[str, dict[str, Any]] = {}
        for node in tree_obj.get("nodes") or []:
            if not isinstance(node, dict) or "id" not in node or not node.get("rewardId"):
                continue
            rid = str(node["rewardId"])
            rew = raw_rewards.get(rid)
            if not isinstance(rew, dict):
                continue
            power = str(rew.get("power") or "")
            entry: dict[str, Any] = {
                "reward": rid,
                "type": rew.get("type", 0),
                "power": power,
                "max_ranks": rew.get("ranks", 1),
            }
            if rew.get("mod") is not None:
                entry["mod"] = str(rew["mod"])
            node_map[str(node["id"])] = entry
        if node_map:
            skill_trees_lookup[str(tree_name)] = node_map

    # Distill Paragon Boards (name + special indices: socket, legendary, rares, gates) & Glyphs
    en_pboards = data_en.get("paragonBoards") or {}
    en_pnodes = data_en.get("paragonNodes") or {}
    min_pnodes = data_min.get("paragonNodes") or {}
    paragon_boards_lookup: dict[str, dict[str, Any]] = {}
    for bid, bobj in (data_min.get("paragonBoards") or {}).items():
        if not isinstance(bobj, dict):
            continue
        bname = str((en_pboards.get(bid) or {}).get("name") or bid).strip()
        socket_idx: int | None = None
        leg_idx: int | None = None
        leg_name: str | None = None
        rares: dict[str, str] = {}
        gates: list[int] = []
        for idx, nkey in enumerate(bobj.get("nodes") or []):
            if not nkey:
                continue
            if "Socket" in nkey:
                socket_idx = idx
            elif "Gate" in nkey:
                gates.append(idx)
            else:
                nmeta = min_pnodes.get(nkey) or {}
                rarity = nmeta.get("rarity", 0)
                nname = str((en_pnodes.get(nkey) or {}).get("name") or "").strip()
                if rarity == 4 or "Legendary" in nkey:
                    leg_idx = idx
                    leg_name = nname or nkey
                elif rarity == 3 or "Rare" in nkey:
                    rares[str(idx)] = nname or nkey
        paragon_boards_lookup[bid] = {
            "name": bname,
            "socket": socket_idx,
            "legendary_idx": leg_idx,
            "legendary_name": leg_name,
            "rares": rares,
            "gates": gates,
        }

    paragon_glyphs_lookup: dict[str, str] = {}
    for gid, gobj in (data_en.get("paragonGlyphs") or {}).items():
        if isinstance(gobj, dict) and gobj.get("name"):
            paragon_glyphs_lookup[str(gid)] = str(gobj["name"]).strip()

    # Distill Mercenaries (class key -> {name, tree})
    en_mercs = data_en.get("mercenaries") or {}
    mercenaries_lookup: dict[str, dict[str, str]] = {}
    for mkey, mobj in (data_min.get("mercenaries") or {}).items():
        if not isinstance(mobj, dict):
            continue
        mname = str((en_mercs.get(mkey) or {}).get("name") or mkey).strip()
        mercenaries_lookup[str(mkey)] = {
            "name": mname,
            "tree": str(mobj.get("tree") or ""),
        }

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
        is_talisman = "talisman" in item_key.lower() or "charm" in item_key.lower() or "seal" in item_key.lower()
        if is_unique or is_socket or is_talisman:
            items_lookup[item_key] = {
                "name": name or item_key,
                "is_unique": is_unique,
                "is_socket": is_socket,
                "is_talisman": is_talisman,
                "type": str(item_obj.get("type") or ""),
                "families": list(item_obj.get("families") or []),
                "set": str(item_obj.get("set") or ""),
            }

    item_sets_en = {
        str(k): str(v.get("name") or k).strip()
        for k, v in (data_en.get("itemSets") or {}).items()
        if isinstance(v, dict)
    }

    war_plans_base: list[dict[str, str]] = []
    for wm, we in zip(data_min.get("warPlans") or [], data_en.get("warPlans") or []):
        if isinstance(wm, dict) and wm.get("tree"):
            wname = str((we or {}).get("name") or wm["tree"]).strip()
            war_plans_base.append({"tree": str(wm["tree"]), "name": wname})

    war_plans_seasonal: list[dict[str, str]] = []
    for wp in data_ptr.get("warPlans") or []:
        if isinstance(wp, dict) and wp.get("tree"):
            war_plans_seasonal.append(
                {"tree": str(wp["tree"]), "name": str(wp.get("name") or wp["tree"]).strip()}
            )
    if not war_plans_seasonal:
        war_plans_seasonal = list(war_plans_base)

    distilled = {
        "version": 7,
        "classes": classes,
        "nids": nids,
        "items": items_lookup,
        "item_sets": item_sets_en,
        "skills": skills_lookup,
        "skill_trees": skill_trees_lookup,
        "paragon_boards": paragon_boards_lookup,
        "paragon_glyphs": paragon_glyphs_lookup,
        "mercenaries": mercenaries_lookup,
        "war_plans_base": war_plans_base,
        "war_plans_seasonal": war_plans_seasonal,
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


def _fetch_planner_and_html(
    url: str,
    timeout_s: float = 15.0,
) -> tuple[dict[str, Any] | None, str | None, str | None]:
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
        return obj, None, None

    # Build guide page: https://maxroll.gg/d4/build-guides/...
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        html_body = resp.read().decode("utf-8", errors="replace")

    m_ctx = re.search(r"window\.__remixContext\s*=\s*(\{.*?\});\s*</script>", html_body, re.S)
    if not m_ctx:
        return None, html_body, "Maxroll page did not contain embedded Remix planner data."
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
        return None, html_body, "Could not locate embedded D4Planner profile inside Maxroll build guide."
    return pp, html_body, None


def _extract_planner_profile_from_url(url: str, timeout_s: float = 15.0) -> tuple[dict[str, Any] | None, str | None]:
    pp, _html_body, err = _fetch_planner_and_html(url, timeout_s=timeout_s)
    return pp, err


def _clean_html_sentence(raw: str, max_len: int = 210) -> str:
    txt = _html.unescape(re.sub(r"<[^>]+>", " ", raw))
    txt = re.sub(r"\s+", " ", txt).strip()
    txt = re.sub(r"\s+([.,;:!?])", r"\1", txt)
    txt = re.sub(r"\(\s+", "(", txt)
    txt = re.sub(r"\s+\)", ")", txt)
    txt = txt.replace("\ufffd", "")
    if len(txt) > max_len:
        # Prefer cutting on sentence boundary if one exists past half max_len
        dot = txt.find(". ", max_len // 2, max_len)
        if dot > 0:
            txt = txt[: dot + 1]
        else:
            txt = txt[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return txt


def _extract_maxroll_rotation(
    html_body: str | None,
    skill_bar: list[str],
    all_skill_names: set[str],
) -> list[str]:
    """Extract clean Gameplay Rotation / Skill Progression combo tips from a Maxroll build guide HTML."""
    if not html_body:
        return []
    clean_html = re.sub(r"<script[^>]*>.*?</script>", "", html_body, flags=re.S | re.I)
    m_start = re.search(r'<h2[^>]*id="(?:skills|skill-tree-progression)[^"]*"[^>]*>', clean_html, re.I)
    if not m_start:
        return []
    tail = clean_html[m_start.start() :]
    m_end = re.search(
        r'<h2[^>]*id="(?:paragon|mercenar|how-to-level|war-plans|loot-filter|faq|summary)[^"]*"[^>]*>',
        tail[12:],
        re.I,
    )
    sec = tail[: (m_end.start() + 12) if m_end else 22000]

    bar_low = [s.lower() for s in skill_bar if len(s) >= 3]
    all_low = [s.lower() for s in all_skill_names if len(s) >= 4]

    # 1. Prefer explicit <ul>/<ol> gameplay rotation lists matching the chosen variant's skill bar
    best_list: list[str] = []
    best_score = -1
    for m_lst in re.finditer(r"<(?:ul|ol)[^>]*>(.*?)</(?:ul|ol)>", sec, re.S | re.I):
        items = [
            _clean_html_sentence(li)
            for li in re.findall(r"<li[^>]*>(.*?)</li>", m_lst.group(1), re.S | re.I)
        ]
        items = [x for x in items if len(x) >= 18]
        if not items:
            continue
        joined = " ".join(items).lower()
        bar_hits = sum(1 for sk in bar_low if sk in joined)
        any_hits = sum(1 for sk in all_low if sk in joined)
        if bar_hits == 0 and any_hits == 0:
            continue
        score = bar_hits * 10 + any_hits * 2 + min(len(items), 6)
        if score > best_score:
            best_score = score
            best_list = items[:5]
    if best_list:
        return list(dict.fromkeys(best_list))

    # 2. Fallback for leveling guides: milestone subsections (Getting Started, Mobility, Imbuement, Ultimate, Specialization)
    skip_titles = {"skill tree progression", "skills", "final journey to level 70", "summary"}
    tips: list[str] = []
    for m_sub in re.finditer(
        r"<h[23][^>]*>(.*?)</h[23]>\s*(?:<div[^>]*>\s*)*<p[^>]*>(.*?)</p>",
        sec,
        re.S | re.I,
    ):
        ht = _clean_html_sentence(m_sub.group(1), max_len=60)
        if not ht or ht.lower() in skip_titles:
            continue
        pt = _clean_html_sentence(m_sub.group(2), max_len=210)
        if len(pt) < 25:
            continue
        pt_low = pt.lower()
        if any(sk in pt_low for sk in bar_low) or any(sk in pt_low for sk in all_low):
            tips.append(pt)
        if len(tips) >= 4:
            break
    return list(dict.fromkeys(tips))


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


def _resolve_slot_key(slot_id: str, item_type: str, item_key: str = "") -> str | None:
    if slot_id not in _MAXROLL_SLOT_MAP:
        return None
    base = _MAXROLL_SLOT_MAP[slot_id]
    # Fixed non-weapon armor / jewelry slots never need item_type overrides
    if base not in ("one_handed_weapon", "two_handed_weapon", "offhand"):
        return base

    tl = (item_type or "").lower().strip()
    kl = (item_key or "").lower().strip()

    if tl in _OFFHAND_TYPES or any(tok in kl for tok in _OFFHAND_KEY_TOKENS):
        # Distinguish "1HDaggerOffHand" vs true Offhand Focus/Totem/Shield
        if "dagger" not in kl:
            return "offhand"
    if tl in _TWO_HAND_TYPES or any(tok in kl for tok in _TWO_HAND_KEY_TOKENS):
        return "two_handed_weapon"
    if slot_id == "6" and any(tok in kl for tok in _ONE_HAND_KEY_TOKENS):
        return "one_handed_weapon"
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


def _clean_technique_label(raw: str) -> str:
    s = re.sub(r"^[A-Za-z]+_WeaponExpertise_", "", raw)
    s = re.sub(r"2H", "Two-Handed ", s)
    s = re.sub(r"1H", "One-Handed ", s)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return s.replace("_", " ").strip() + " Expertise" if "expertise" not in s.lower() else s.replace("_", " ").strip()


def _decode_maxroll_step_sequence(
    node_ids: list[Any],
    tree_map: dict[str, dict[str, Any]],
    skills_lu: dict[str, dict[str, Any]],
    phase_name: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], set[str]]:
    """Decode one Maxroll skillTree step into (1-by-1 steps, summary allocations, skill_names_set)."""
    alloc_order: list[str] = []
    alloc_by_power: dict[str, dict[str, Any]] = {}
    steps_out: list[dict[str, Any]] = []
    rank_counts: dict[str, int] = {}
    skill_names_seen: set[str] = set()

    for raw_nid in node_ids:
        ninfo = tree_map.get(str(raw_nid))
        if not ninfo:
            continue
        power = str(ninfo.get("power") or "")
        if not power:
            continue
        sk_meta = skills_lu.get(power) or {}
        sname = sk_meta.get("name") or re.sub(r"^[A-Za-z]+_", "", power)
        cluster = sk_meta.get("cluster") or "Core"
        ntype = ninfo.get("type", 0)
        max_ranks = int(ninfo.get("max_ranks") or 5)
        skill_names_seen.add(sname)

        if ntype == 1:
            mod_id = str(ninfo.get("mod") or "")
            mname = (sk_meta.get("mods") or {}).get(mod_id)
            if not mname:
                rid = str(ninfo.get("reward") or "")
                mname = rid.split("_")[-1] if "_" in rid else "Upgrade"
            parent = alloc_by_power.get(power)
            if parent is None:
                parent = {
                    "name": sname,
                    "cluster": cluster,
                    "points": 1,
                    "max_points": max_ranks,
                    "kind": "active",
                    "upgrades": [],
                }
                alloc_by_power[power] = parent
                alloc_order.append(power)
            if mname and mname not in parent["upgrades"]:
                parent["upgrades"].append(mname)
            steps_out.append(
                {
                    "step": len(steps_out) + 1,
                    "skill": sname,
                    "cluster": cluster,
                    "action": "upgrade",
                    "upgrade_name": mname,
                    "phase": phase_name,
                }
            )
        else:
            kind = "active" if ntype == 0 else ("key_passive" if sk_meta.get("type") == 2 else "passive")
            eff_cluster = "Key Passive" if kind == "key_passive" else cluster
            rank_counts[power] = rank_counts.get(power, 0) + 1
            if power not in alloc_by_power:
                alloc_by_power[power] = {
                    "name": sname,
                    "cluster": eff_cluster,
                    "points": 1,
                    "max_points": max_ranks,
                    "kind": kind,
                    "upgrades": [],
                }
                alloc_order.append(power)
            else:
                alloc_by_power[power]["points"] += 1
            step_entry: dict[str, Any] = {
                "step": len(steps_out) + 1,
                "skill": sname,
                "cluster": eff_cluster,
                "action": kind,
                "rank": rank_counts[power],
                "max_rank": max_ranks,
                "phase": phase_name,
                "_power": power,
            }
            steps_out.append(step_entry)

    # Set each step's max_rank to the target rank count within this phase (e.g. 1/5 instead of Maxroll's 1/15 gear cap)
    for st in steps_out:
        pwr = st.pop("_power", None)
        if pwr and pwr in rank_counts:
            st["max_rank"] = rank_counts[pwr]

    allocations: list[dict[str, Any]] = []
    for p in alloc_order:
        al = alloc_by_power[p]
        if al.get("kind") == "active" and int(al.get("max_points") or 5) > 5:
            al["max_points"] = max(int(al["points"]), 5)
        allocations.append(al)
    return steps_out, allocations, skill_names_seen


def _extract_maxroll_skills(
    chosen: dict[str, Any],
    class_name: str,
    lu: dict[str, Any],
) -> dict[str, Any] | None:
    skills_lu = lu.get("skills") or {}
    trees_lu = lu.get("skill_trees") or {}

    skill_bar: list[str] = []
    for sk_key in chosen.get("skillBar") or []:
        if not sk_key:
            continue
        meta = skills_lu.get(str(sk_key)) or {}
        sname = meta.get("name") or re.sub(r"^[A-Za-z]+_", "", str(sk_key))
        if sname and sname not in skill_bar:
            skill_bar.append(sname)

    # Decode EVERY Maxroll skillTree phase in exact chronological 1-by-1 click order!
    tree_map = trees_lu.get(class_name) or trees_lu.get(class_name.title()) or {}
    st_steps = ((chosen.get("skillTree") or {}).get("steps") or [])

    phases_out: list[dict[str, Any]] = []
    final_allocations: list[dict[str, Any]] = []
    final_steps: list[dict[str, Any]] = []
    prev_skills: set[str] = set()

    for idx, step_obj in enumerate(st_steps):
        if not isinstance(step_obj, dict):
            continue
        raw_nids = step_obj.get("data") or []
        if not raw_nids:
            continue
        pname = str(step_obj.get("name") or f"Step {idx + 1}").strip()
        seq, allocs, sk_names = _decode_maxroll_step_sequence(raw_nids, tree_map, skills_lu, pname)
        if not seq:
            continue
        removed = sorted(prev_skills - sk_names) if prev_skills else []
        ph_entry: dict[str, Any] = {"name": pname, "steps": seq}
        if removed:
            ph_entry["respec_removed"] = removed
        phases_out.append(ph_entry)
        prev_skills = sk_names
        final_allocations = allocs
        final_steps = seq

    allocations = final_allocations

    class_mech: dict[str, Any] = {}
    if chosen.get("technique"):
        class_mech["technique"] = _clean_technique_label(str(chosen["technique"]))
    if isinstance(chosen.get("arsenal"), dict) and chosen["arsenal"]:
        arsenal_clean: dict[str, str] = {}
        for sk_k, wep in chosen["arsenal"].items():
            sname = (skills_lu.get(str(sk_k)) or {}).get("name") or re.sub(r"^[A-Za-z]+_", "", str(sk_k))
            arsenal_clean[sname] = str(wep).title()
        class_mech["weapon_assignments"] = arsenal_clean

    if not skill_bar and not allocations and not class_mech and not phases_out:
        return None
    out: dict[str, Any] = {}
    if skill_bar:
        out["skill_bar"] = skill_bar
    if allocations:
        out["allocations"] = allocations
    if final_steps:
        out["leveling_order"] = final_steps
    if phases_out:
        out["phases"] = phases_out
    if class_mech:
        out["class_mechanic"] = class_mech
    return out


def _extract_maxroll_paragon(chosen: dict[str, Any], lu: dict[str, Any]) -> dict[str, Any] | None:
    psteps = ((chosen.get("paragon") or {}).get("steps") or [])
    if not psteps or not isinstance(psteps[-1], dict):
        return None
    raw_boards = ((psteps[-1].get("data") or {}).get("boards") or [])
    if not raw_boards:
        return None

    boards_lu = lu.get("paragon_boards") or {}
    glyphs_lu = lu.get("paragon_glyphs") or {}

    boards_out: list[dict[str, Any]] = []
    glyph_prio: list[str] = []

    for idx, b in enumerate(raw_boards):
        if not isinstance(b, dict):
            continue
        bid = str(b.get("id") or f"board_{idx + 1}")
        bmeta = boards_lu.get(bid) or {}
        bname = bmeta.get("name") or bid
        rot_steps = int(b.get("rotation") or 0) % 4
        rot_deg = rot_steps * 90

        raw_glyph = str(b.get("glyph") or "")
        glyph_name = glyphs_lu.get(raw_glyph) or (raw_glyph if raw_glyph else None)
        if glyph_name and glyph_name not in glyph_prio:
            glyph_prio.append(glyph_name)

        raw_nodes = b.get("nodes") or {}
        alloc_indices = sorted(int(k) for k, v in raw_nodes.items() if v)
        alloc_set = set(alloc_indices)

        rares_map: dict[str, str] = bmeta.get("rares") or {}
        taken_rares = [
            rname for ridx_str, rname in rares_map.items() if int(ridx_str) in alloc_set
        ]
        rare_indices = sorted(int(ridx_str) for ridx_str in rares_map)

        leg_idx = bmeta.get("legendary_idx")
        leg_name = bmeta.get("legendary_name") if (leg_idx is not None and leg_idx in alloc_set) else None

        raw_glv = int(b.get("glyphLevel") or 46)
        target_lv = 46 if raw_glv >= 46 else max(15, raw_glv)

        board_dict: dict[str, Any] = {
            "index": idx + 1,
            "board_id": bid,
            "name": bname,
            "rotation": rot_deg,
            "glyph_target_level": target_lv,
            "allocated_indices": alloc_indices,
        }
        if glyph_name:
            board_dict["glyph"] = glyph_name
        if leg_name:
            board_dict["legendary_node"] = leg_name
        if taken_rares:
            board_dict["rare_nodes"] = list(dict.fromkeys(taken_rares))
        if bmeta.get("socket") is not None:
            board_dict["socket_index"] = int(bmeta["socket"])
        if leg_idx is not None:
            board_dict["legendary_index"] = int(leg_idx)
        if rare_indices:
            board_dict["rare_indices"] = rare_indices
        if bmeta.get("gates"):
            board_dict["gate_indices"] = [int(g) for g in bmeta["gates"]]
        boards_out.append(board_dict)

    if not boards_out:
        return None
    return {
        "boards": boards_out,
        "glyph_priority": glyph_prio,
        "notes": "Tip: Hold Ctrl + Left Click in Diablo IV Paragon screen to auto-path directly to any node.",
    }


def _extract_maxroll_mercenary(chosen: dict[str, Any], lu: dict[str, Any]) -> dict[str, Any] | None:
    merc = chosen.get("mercenary")
    if not isinstance(merc, dict) or not merc.get("id"):
        return None
    mercs_lu = lu.get("mercenaries") or {}
    trees_lu = lu.get("skill_trees") or {}
    skills_lu = lu.get("skills") or {}

    mid = str(merc["id"])
    mmeta = mercs_lu.get(mid) or {}
    primary_name = mmeta.get("name") or mid.replace("MercenaryClass_", "")
    tree_name = mmeta.get("tree") or ""
    tree_nodes = trees_lu.get(tree_name) or {}

    primary_skills: list[str] = []
    for raw_nid in merc.get("tree") or []:
        ninfo = tree_nodes.get(str(raw_nid))
        if not ninfo:
            continue
        power = str(ninfo.get("power") or "")
        sname = (skills_lu.get(power) or {}).get("name") or str(ninfo.get("reward") or power).split("_")[-1]
        if sname and sname not in primary_skills:
            primary_skills.append(sname)

    reinf_id = str(merc.get("support") or "")
    reinf_name = (mercs_lu.get(reinf_id) or {}).get("name") or (
        reinf_id.replace("MercenaryClass_", "") if reinf_id else None
    )
    supp_skills = merc.get("supportSkills") or []
    reinf_skill: str | None = None
    if supp_skills:
        sk0 = str(supp_skills[0])
        reinf_skill = (skills_lu.get(sk0) or {}).get("name") or sk0.split("_")[-1]

    out: dict[str, Any] = {"primary": primary_name}
    if primary_skills:
        out["primary_skills"] = primary_skills
    if reinf_name:
        out["reinforcement"] = reinf_name
    if reinf_skill:
        out["reinforcement_skill"] = reinf_skill
    return out


def _extract_maxroll_talisman(
    chosen: dict[str, Any],
    all_items: dict[str, Any],
    lu: dict[str, Any],
) -> dict[str, Any] | None:
    items_lu = lu.get("items") or {}
    sets_lu = lu.get("item_sets") or {}
    seal: str | None = None
    charms: list[str] = []
    charm_sets: list[str] = []

    for sid in ("20", "21", "22", "23", "24", "25", "26"):
        ref = (chosen.get("items") or {}).get(sid)
        if ref is None:
            continue
        it = all_items.get(str(ref))
        if not isinstance(it, dict):
            continue
        ikey = str(it.get("id") or "")
        meta = items_lu.get(ikey) or {}
        name = str(it.get("name") or meta.get("name") or ikey).strip()
        if sid == "20" or "seal" in ikey.lower():
            seal = name
        else:
            if name and name not in charms:
                charms.append(name)
            set_id = meta.get("set") or ""
            if set_id:
                set_name = sets_lu.get(set_id) or set_id
                if set_name not in charm_sets:
                    charm_sets.append(set_name)

    if not seal and not charms and not charm_sets:
        return None
    out: dict[str, Any] = {}
    if seal:
        out["seal"] = seal
    if charms:
        out["charms"] = charms
    if charm_sets:
        out["charm_sets"] = charm_sets
    return out


def _split_camel(token: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", token.replace("_", " ")).strip()


_PALADIN_OATH_NAMES = {
    "paladin_oath_angel": "Disciple",
    "paladin_oath_zealot": "Zealot",
    "paladin_oath_juggernaut": "Juggernaut",
    "paladin_oath_judgement": "Judicator",
}

_ROGUE_SPEC_NAMES = {
    "rogue_talent_mechanic_t1_n1": "Inner Sight",
    "rogue_talent_mechanic_t1_n2": "Preparation",
    "rogue_talent_mechanic_t1_n3": "Combo Points",
}


def _extract_maxroll_specialization(
    chosen: dict[str, Any],
    class_name: str,
    lu: dict[str, Any],
) -> dict[str, Any] | None:
    """Extract Character Specialization / Class Mechanic for ALL 8 Diablo IV classes."""
    skills_lu = lu.get("skills") or {}
    cls_low = class_name.strip().lower()
    choices: list[dict[str, Any]] = []
    weapon_assignments: dict[str, str] = {}
    system_name = f"{class_name} Specialization"

    def _meta(key: str) -> tuple[str, str]:
        m = skills_lu.get(str(key)) or {}
        return str(m.get("name") or "").strip(), str(m.get("desc") or "").strip()

    # 1. Rogue: Specialization (Combo Points / Inner Sight / Preparation)
    if chosen.get("specialization"):
        system_name = "Rogue Specialization"
        skey = str(chosen["specialization"])
        nm, desc = _meta(skey)
        nm = nm or _ROGUE_SPEC_NAMES.get(skey.lower(), _split_camel(skey))
        choices.append({"slot": "Specialization", "name": nm, "detail": desc})

    # 2. Sorcerer: Enchantments (2 slots)
    if isinstance(chosen.get("enchants"), list) and any(chosen["enchants"]):
        system_name = "Sorcerer Enchantments"
        for idx, ekey in enumerate(chosen["enchants"], start=1):
            if not ekey:
                continue
            ek = str(ekey)
            nm, desc = _meta(ek)
            if not nm:
                cleaned = re.sub(r"^(?:X\d+_)?Sorcerer_(?:Enchantment_)?", "", ek, flags=re.I)
                cleaned = re.sub(r"_Enchantment$", "", cleaned, flags=re.I)
                nm = _split_camel(cleaned)
            else:
                nm = re.sub(r"\s+Enchantment$", "", nm, flags=re.I).strip() or nm
            choices.append({"slot": f"Enchantment {idx}", "name": nm, "detail": desc})

    # 3. Druid: Spirit Boons (4 animals + 1 Spirit Bond animal with 2 boons)
    if isinstance(chosen.get("spiritBoons"), list) and any(chosen["spiritBoons"]):
        system_name = "Druid Spirit Boons"
        animal_counts: dict[str, int] = {}
        parsed_boons: list[tuple[str, str, str]] = []
        for bkey in chosen["spiritBoons"]:
            if not bkey:
                continue
            bk = str(bkey)
            m_an = re.search(r"Druid_Passive_(Deer|Eagle|Wolf|Snake)_", bk, re.I)
            animal = m_an.group(1).title() if m_an else "Spirit"
            animal_counts[animal] = animal_counts.get(animal, 0) + 1
            nm, desc = _meta(bk)
            nm = nm or _split_camel(re.sub(r"^Druid_Passive_", "", bk))
            parsed_boons.append((animal, nm, desc))
        for animal, nm, desc in parsed_boons:
            choices.append(
                {
                    "slot": animal,
                    "name": nm,
                    "detail": desc,
                    "is_bonded": animal_counts.get(animal, 0) >= 2,
                }
            )

    # 4. Necromancer: Book of the Dead (Skeletal Warriors, Skeletal Mages, Golem)
    if isinstance(chosen.get("minionUpgrades"), list) and any(chosen["minionUpgrades"]):
        system_name = "Book of the Dead"
        slot_labels = {
            "skeletonwarrior": "Skeletal Warriors",
            "skeletonmage": "Skeletal Mages",
            "golem": "Golem",
        }
        for ukey in chosen["minionUpgrades"]:
            if not ukey:
                continue
            uk = str(ukey)
            _nm, desc = _meta(uk)
            m_u = re.match(
                r"Necromancer_(SkeletonWarrior|SkeletonMage|Golem)_([A-Za-z]+)_(?:Passive_)?(UpgradeA|UpgradeB|Sacrifice)",
                uk,
                re.I,
            )
            if m_u:
                grp_lbl = slot_labels.get(m_u.group(1).lower(), _split_camel(m_u.group(1)))
                sub_type = _split_camel(m_u.group(2))
                up_raw = m_u.group(3)
                up_lbl = (
                    "Sacrifice"
                    if up_raw.lower() == "sacrifice"
                    else f"Upgrade {up_raw[-1].upper()}"
                )
                name_str = f"{sub_type} ({up_lbl})"
            else:
                grp_lbl = "Minion"
                name_str = _split_camel(re.sub(r"^Necromancer_", "", uk))
            choices.append({"slot": grp_lbl, "name": name_str, "detail": desc})

    # 5. Spiritborn: Spirit Hall (Primary + Secondary Spirit)
    if isinstance(chosen.get("animalSpirits"), list) and any(chosen["animalSpirits"]):
        system_name = "Spirit Hall"
        for idx, sp_key in enumerate(chosen["animalSpirits"]):
            if not sp_key:
                continue
            sk = str(sp_key)
            nm, desc = _meta(sk)
            m_sp = re.search(r"spiritborn_(jaguar|eagle|gorilla|centipede)_", sk, re.I)
            animal = m_sp.group(1).title() if m_sp else _split_camel(sk)
            slot_lbl = "Primary Spirit" if idx == 0 else "Secondary Spirit"
            choices.append({"slot": slot_lbl, "name": nm or animal, "detail": desc})

    # 6. Paladin: Oath
    if chosen.get("oath"):
        system_name = "Paladin Oath"
        okey = str(chosen["oath"])
        nm, desc = _meta(okey)
        nm = nm or _PALADIN_OATH_NAMES.get(okey.lower(), _split_camel(re.sub(r"^Paladin_Oath_", "", okey)))
        choices.append({"slot": "Oath", "name": nm, "detail": desc})

    # 7. Warlock: Soul Shard + Fragment
    if chosen.get("warlockShard") or chosen.get("warlockFragment"):
        system_name = "Warlock Soul Shard"
        if chosen.get("warlockShard"):
            wkey = str(chosen["warlockShard"])
            nm, desc = _meta(wkey)
            nm = nm or _split_camel(re.sub(r"^Warlock_ClassMechanic_", "", wkey))
            choices.append({"slot": "Soul Shard", "name": nm, "detail": desc})
        if chosen.get("warlockFragment"):
            fkey = str(chosen["warlockFragment"])
            nm, desc = _meta(fkey)
            nm = nm or _split_camel(re.sub(r"^Warlock_ClassMechanic_", "", fkey))
            choices.append({"slot": "Fragment", "name": nm, "detail": desc})

    # 8. Barbarian: Weapon Technique + Arsenal Assignments
    if chosen.get("technique") or (isinstance(chosen.get("arsenal"), dict) and chosen["arsenal"]):
        if cls_low == "barbarian" or not choices:
            system_name = "Barbarian Arsenal & Technique"
        if chosen.get("technique"):
            tkey = str(chosen["technique"])
            nm, desc = _meta(tkey)
            nm = nm or _clean_technique_label(tkey)
            choices.append({"slot": "Technique Slot", "name": nm, "detail": desc})
        if isinstance(chosen.get("arsenal"), dict):
            for sk_k, wep in chosen["arsenal"].items():
                sname = (skills_lu.get(str(sk_k)) or {}).get("name") or re.sub(r"^[A-Za-z]+_", "", str(sk_k))
                weapon_assignments[sname] = str(wep).title()

    if not choices and not weapon_assignments:
        return None
    out: dict[str, Any] = {"system_name": system_name, "choices": choices}
    if weapon_assignments:
        out["weapon_assignments"] = weapon_assignments
    return out


def _extract_maxroll_activity_trees(
    chosen: dict[str, Any],
    lu: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract War Plans & Seasonal Activity Tree progression (e.g. Tyrael's Boons, War Plan Tactics, Helltide, Pit)."""
    raw_wps = chosen.get("warPlans")
    if not isinstance(raw_wps, list) or not raw_wps:
        return []

    wp_seasonal = lu.get("war_plans_seasonal") or []
    wp_base = lu.get("war_plans_base") or []
    if len(raw_wps) == len(wp_seasonal) and wp_seasonal:
        wp_defs = wp_seasonal
    elif len(raw_wps) == len(wp_base) and wp_base:
        wp_defs = wp_base
    elif len(raw_wps) > len(wp_base) and wp_seasonal:
        wp_defs = wp_seasonal
    else:
        wp_defs = wp_base or wp_seasonal

    trees_lu = lu.get("skill_trees") or {}
    skills_lu = lu.get("skills") or {}
    out: list[dict[str, Any]] = []

    for wp_def, raw_nids in zip(wp_defs, raw_wps):
        if not isinstance(raw_nids, list) or not raw_nids:
            continue
        tname = str(wp_def.get("tree") or "")
        label = str(wp_def.get("name") or tname).strip()
        nmap = trees_lu.get(tname) or {}
        if not nmap:
            continue

        node_order: list[str] = []
        node_info: dict[str, dict[str, Any]] = {}
        steps_seq: list[dict[str, Any]] = []

        for raw_nid in raw_nids:
            ninfo = nmap.get(str(raw_nid))
            if not ninfo:
                continue
            power = str(ninfo.get("power") or "")
            rid = str(ninfo.get("reward") or "")
            sk = skills_lu.get(power) or {}
            nm = str(sk.get("name") or "").strip() or _split_camel(rid.replace("Warplans_", ""))
            desc = str(sk.get("desc") or "").strip()
            max_r = max(1, int(ninfo.get("max_ranks") or 1))
            key = power or rid or nm

            if key not in node_info:
                node_order.append(key)
                node_info[key] = {
                    "order": len(node_order),
                    "name": nm,
                    "points": 1,
                    "max_points": max_r,
                    "description": desc,
                }
            else:
                node_info[key]["points"] += 1
                if node_info[key]["points"] > node_info[key]["max_points"]:
                    node_info[key]["max_points"] = node_info[key]["points"]

            steps_seq.append(
                {
                    "step": len(steps_seq) + 1,
                    "name": nm,
                    "rank": node_info[key]["points"],
                    "max_rank": node_info[key]["max_points"],
                }
            )

        if not node_order:
            continue

        tlow = tname.lower()
        if "seasonal" in tlow:
            cat = "seasonal"
        elif tname == "Warplans_General":
            cat = "tactics"
        else:
            cat = "activity"

        out.append(
            {
                "id": tname,
                "name": label,
                "category": cat,
                "total_points": len(steps_seq),
                "nodes": [node_info[k] for k in node_order],
                "steps": steps_seq,
            }
        )

    cat_prio = {"seasonal": 0, "tactics": 1, "activity": 2}
    out.sort(key=lambda item: cat_prio.get(item["category"], 9))
    return out


def import_maxroll_url(
    url: str,
    timeout_s: float = 15.0,
    lookup: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Fetch & convert a Maxroll D4 build guide or planner URL into our YAML build dict."""
    warnings: list[str] = []
    try:
        pp, html_body, err = _fetch_planner_and_html(url, timeout_s=timeout_s)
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
        slot = _resolve_slot_key(str(slot_id), item_meta.get("type", ""), item_key=item_key)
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

        # Legendary Aspects (plus optional Season 16 Horadric bonus aspect in notes if present)
        for asp in it.get("aspects") or []:
            nid = str(asp.get("nid", ""))
            info = nids.get(nid)
            if info and info.get("name"):
                aname = info["name"]
                clean_phrases = [
                    p for p in (_strip_d4_markup(str(x)) for x in (info.get("phrases") or [aname])) if p
                ] or [aname]
                bucket["aspects"].append(
                    {
                        "name": aname,
                        "match_phrases": clean_phrases,
                        "source": lookup_aspect_source(aname),
                    }
                )
        hor = it.get("horadric")
        if isinstance(hor, dict) and hor.get("nid") is not None:
            hinfo = nids.get(str(hor["nid"]))
            if hinfo and hinfo.get("name"):
                hnote = f"Horadric Bonus: {hinfo['name']}"
                bucket["notes"] = f"{bucket['notes']} | {hnote}".strip(" |") if bucket["notes"] else hnote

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
        if cfg["notes"]:
            slot_obj["notes"] = cfg["notes"]
        out_slots[slot] = slot_obj

    skills_dict = _extract_maxroll_skills(chosen, class_name, lu)
    if skills_dict and html_body:
        all_sk_names = set(skills_dict.get("skill_bar") or []) | {
            str(a.get("name") or "") for a in (skills_dict.get("allocations") or []) if a.get("name")
        }
        rot = _extract_maxroll_rotation(html_body, list(skills_dict.get("skill_bar") or []), all_sk_names)
        if rot:
            skills_dict["rotation"] = rot
    paragon_dict = _extract_maxroll_paragon(chosen, lu)
    mercenary_dict = _extract_maxroll_mercenary(chosen, lu)
    talisman_dict = _extract_maxroll_talisman(chosen, all_items, lu)
    specialization_dict = _extract_maxroll_specialization(chosen, class_name, lu)
    activity_trees_list = _extract_maxroll_activity_trees(chosen, lu)

    variant_name = chosen.get("name", "Endgame")
    is_lvl_guide = any(
        tok in f"{build_name} {variant_name} {url}".lower()
        for tok in ("leveling", "1 - 60", "1 - 70", "1-60", "1-70")
    )
    build_id = slugify_affix(f"{class_name}_{build_name}")[:48]
    result_dict: dict[str, Any] = {
        "schema_version": "1.2",
        "id": build_id,
        "name": build_name,
        "class": class_name,
        "description": f"Imported from Maxroll ({variant_name} variant): {url}",
        "min_item_power": 0 if is_lvl_guide else 750,
        "stages": {
            "leveling": {
                "label": "Leveling (Lv 1-60)",
                "min_item_power": 0,
                "min_rarity": "rare",
                "min_matches_keep": 2,
                "min_ga": 0,
                "ignore_uniques": True,
            },
            "starter": {
                "label": "Starter (Early T1)",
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
    if skills_dict:
        result_dict["skills"] = skills_dict
    if paragon_dict:
        result_dict["paragon"] = paragon_dict
    if mercenary_dict:
        result_dict["mercenary"] = mercenary_dict
    if talisman_dict:
        result_dict["talisman"] = talisman_dict
    if specialization_dict:
        result_dict["specialization"] = specialization_dict
    if activity_trees_list:
        result_dict["activity_trees"] = activity_trees_list
    return result_dict, warnings, None
