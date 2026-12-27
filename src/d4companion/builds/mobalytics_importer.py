from __future__ import annotations

import html as html_lib
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

from d4companion.data import lookup_aspect_source, lookup_unique_source
from d4companion.parsing.affix_catalog import match_affix_label, slugify_affix
from d4companion.paths import _default_persistent_user_dir, get_runtime_root

_GRID_SIZE = 21

_D4_CLASSES: tuple[str, ...] = (
    "Barbarian",
    "Druid",
    "Necromancer",
    "Paladin",
    "Rogue",
    "Sorcerer",
    "Spiritborn",
    "Warlock",
)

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

_CLASS_SPEC_SYSTEM_NAME: dict[str, str] = {
    "druid": "Druid Spirit Boons",
    "barbarian": "Barbarian Arsenal & Technique",
    "paladin": "Paladin Oath",
    "rogue": "Rogue Specialization",
    "sorcerer": "Sorcerer Enchantments",
    "necromancer": "Necromancer Book of the Dead",
    "spiritborn": "Spiritborn Spirit Hall",
    "warlock": "Warlock Soul Shards",
}

_WARLOCK_SHARD_SUMMONS: dict[str, str] = {
    "summon abodian": "Vanguard Shard (Summon Abodian — Demonform)",
    "command abodian": "Vanguard Shard (Summon Abodian — Demonform)",
    "vanguard shard": "Vanguard Shard (Summon Abodian — Demonform)",
    "summon ae grom": "Legion Shard (Summon Ae'grom)",
    "command ae grom": "Legion Shard (Summon Ae'grom)",
    "legion shard": "Legion Shard (Summon Ae'grom)",
    "summon laalish": "Mastermind Shard (Summon Laalish)",
    "command laalish": "Mastermind Shard (Summon Laalish)",
    "mastermind shard": "Mastermind Shard (Summon Laalish)",
    "summon valloch": "Ritualist Shard (Summon Valloch)",
    "command valloch": "Ritualist Shard (Summon Valloch)",
    "ritualist shard": "Ritualist Shard (Summon Valloch)",
}

# Generic Skill Tree 2.0 minor stat mod names that also appear in gear tables / prose and must NOT
# match standalone without an explicit parent skill prefix.
_AMBIGUOUS_GENERIC_SKILL_MODS: frozenset[str] = frozenset(
    {
        "damage",
        "ranged damage",
        "damage bonus",
        "area bonus",
        "movement speed",
        "cast speed",
        "attack speed",
        "cooldown",
        "cooldown reduction",
        "cost reduction",
        "maximum life",
        "armor bonus",
        "healing",
        "duration",
        "increased duration",
        "barrier",
        "fortify",
        "vulnerable",
        "unstoppable",
        "slow",
        "stun",
        "pull",
        "knock down",
        "wrath",
        "spirit",
        "ferocity",
        "resolve",
        "dominance",
        "blood ritual",
        "cast range",
        "human",
        "werewolf",
        "werebear",
        "versatile",
        "immunity",
    }
)

_FALLBACK_SKILL_CATEGORIES_BY_CLASS: dict[str, list[str]] = {
    "sorcerer": ["Minor Destruction", "Major Destruction", "Defensive", "Conjuration", "Mastery", "Ultimate"],
    "druid": ["Basic", "Spirit", "Defensive", "Wrath", "Companion", "Ultimate"],
    "barbarian": ["Basic", "Fury", "Defensive", "Brawling", "Weapon Mastery", "Ultimate"],
    "rogue": ["Basic", "Combat", "Subterfuge", "Imbuement", "Agility", "Ultimate"],
    "necromancer": ["Basic", "Essence", "Summoning", "Macabre", "Corruption", "Ultimate"],
    "spiritborn": ["Basic", "Core", "Focus", "Defensive", "Potency", "Ultimate"],
    "paladin": ["Basic", "Core", "Aura", "Valor", "Justice", "Ultimate"],
    "warlock": ["Basic", "Core", "Defensive", "Archfiend", "Sigil", "Ultimate"],
}

_MOBALYTICS_SLOT_MAP: dict[str, str] = {
    "helm": "helm",
    "helmet": "helm",
    "chest": "chest",
    "chest-armor": "chest",
    "chestarmor": "chest",
    "gloves": "gloves",
    "pants": "pants",
    "boots": "boots",
    "amulet": "amulet",
    "ring": "ring",
    "ring-1": "ring",
    "ring-2": "ring",
    "ring1": "ring",
    "ring2": "ring",
    "left-ring": "ring",
    "right-ring": "ring",
    "weapon": "one_handed_weapon",
    "main-hand": "one_handed_weapon",
    "mainhand": "one_handed_weapon",
    "dual-wield-weapon-1": "one_handed_weapon",
    "dual-wield-weapon-2": "one_handed_weapon",
    "one-handed-weapon": "one_handed_weapon",
    "bludgeoning-weapon": "two_handed_weapon",
    "slashing-weapon": "two_handed_weapon",
    "two-handed-weapon": "two_handed_weapon",
    "ranged-weapon": "two_handed_weapon",
    "ranged": "two_handed_weapon",
    "offhand": "offhand",
    "off-hand": "offhand",
    "offhand-weapon": "offhand",
    "focus": "offhand",
    "totem": "offhand",
    "shield": "offhand",
}

_TWO_HAND_TOKENS = (
    "two-handed",
    "two handed",
    "2h",
    "staff",
    "bow",
    "crossbow",
    "polearm",
    "glaive",
    "quarterstaff",
    "scythe-2h",
    "two-hand",
)

_OFFHAND_TOKENS = (
    "offhand",
    "off-hand",
    "focus",
    "totem",
    "shield",
    "censer",
    "phylactery",
)

_ONE_HAND_TOKENS = (
    "one-handed",
    "one handed",
    "1h",
    "wand",
    "dagger",
    "1h-sword",
    "1h-axe",
    "1h-mace",
    "1h-scythe",
)

_STAT_CORRECTIONS: dict[str, str] = {
    "max life": "Maximum Life",
    "maximum life": "Maximum Life",
    "crit strike chance": "Critical Strike Chance",
    "critical chance": "Critical Strike Chance",
    "crit strike damage": "Critical Strike Damage",
    "critical damage": "Critical Strike Damage",
    "vuln damage": "Vulnerable Damage",
    "cdr": "Cooldown Reduction",
    "move speed": "Movement Speed",
    "max resource": "Maximum Resource",
    "max spirit": "Maximum Spirit",
    "max mana": "Maximum Mana",
    "max fury": "Maximum Fury",
    "max energy": "Maximum Energy",
    "max essence": "Maximum Essence",
    "max vigor": "Maximum Vigor",
    "all res": "Resistance to All Elements",
    "all stats": "All Stats",
    "resource cost reduction": "Resource Cost Reduction",
    "lucky hit chance": "Lucky Hit Chance",
}

_UPGRADE_PREFIXES: tuple[str, ...] = (
    "enhanced",
    "primal",
    "raging",
    "fierce",
    "wild",
    "supreme",
    "prime",
    "preserving",
    "innate",
    "brutal",
    "natural",
    "fundamental",
    "methodical",
    "disciplined",
    "subverting",
    "countering",
    "strategic",
    "tactical",
    "mighty",
    "power",
    "furious",
    "violent",
    "wizard's",
    "wizards",
    "greater",
    "mystical",
    "destructive",
    "shimmering",
    "glinting",
    "flickering",
    "abhorrent",
    "acolyte's",
    "acolytes",
    "initiate's",
    "initiates",
    "ghastly",
    "plagued",
    "paranormal",
    "supernatural",
    "blighted",
    "dreadful",
    "horrid",
    "harmonious",
    "invigorating",
    "adaptable",
    "reinforced",
    "accelerated",
    "measured",
    "replenishing",
    "reckless",
    "advantageous",
    "exalted",
)

_DRUID_SPIRIT_BOONS: dict[str, str] = {
    "prickleskin": "Deer",
    "gift of the stag": "Deer",
    "wariness": "Deer",
    "advantageous beast": "Deer",
    "scythe talons": "Eagle",
    "iron feather": "Eagle",
    "swooping attacks": "Eagle",
    "avian wrath": "Eagle",
    "pack leader": "Wolf",
    "energize": "Wolf",
    "bolster": "Wolf",
    "calamity": "Wolf",
    "obsidian slam": "Snake",
    "overload": "Snake",
    "masochistic": "Snake",
    "calm before the storm": "Snake",
}

_KNOWN_MERCENARIES: dict[str, str] = {
    "raheir": "Raheir",
    "varyana": "Varyana",
    "aldkin": "Aldkin",
    "subo": "Subo",
}

_ROMAN_OR_SHORT_WORDS = {"of", "the", "and", "to", "in", "for", "with", "on", "a", "an"}


def is_mobalytics_url(url: str) -> bool:
    low = (url or "").lower()
    return "mobalytics.gg/" in low and ("/diablo-4/" in low or "/d4/" in low)


def _norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _slug_to_title(slug: str, strip_class: str = "") -> str:
    s = (slug or "").strip()
    if not s:
        return ""
    # Strip trailing x/y node coords if passed accidentally
    s = re.sub(r"-x\d+-y\d+$", "", s, flags=re.I)
    if strip_class:
        cls_slug = strip_class.lower().replace(" ", "-")
        if s.lower().startswith(f"{cls_slug}-"):
            s = s[len(cls_slug) + 1 :]
    else:
        for cls in _D4_CLASSES:
            cl = cls.lower()
            if s.lower().startswith(f"{cl}-"):
                s = s[len(cl) + 1 :]
                break
    s = re.sub(r"[_-]+", " ", s).strip()
    words = s.split()
    out: list[str] = []
    for idx, w in enumerate(words):
        lw = w.lower()
        if idx > 0 and lw in _ROMAN_OR_SHORT_WORDS:
            out.append(lw)
        else:
            out.append(w.capitalize())
    return " ".join(out)


def _default_phrases(aspect_name: str) -> list[str]:
    stripped = re.sub(r"\b(?:aspect|of|the)\b", "", aspect_name, flags=re.I)
    words = [w.strip("'s") for w in re.findall(r"[A-Za-z]{4,}", stripped)]
    return words[:3] or [aspect_name]


def _as_dict(val: Any) -> dict[str, Any]:
    return val if isinstance(val, dict) else {}


def _as_dict_list(val: Any) -> list[dict[str, Any]]:
    if not isinstance(val, list):
        return []
    return [x for x in val if isinstance(x, dict)]


def _as_text(val: Any) -> str:
    if isinstance(val, str):
        return val.strip()
    return ""


def _iter_dicts(value: Any, _depth: int = 0) -> Iterator[dict[str, Any]]:
    if _depth > 28:
        return
    if isinstance(value, dict):
        yield value
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from _iter_dicts(child, _depth + 1)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                yield from _iter_dicts(child, _depth + 1)


@dataclass
class _D4Catalog:
    """Offline-safe canonical Diablo IV skill/upgrade/paragon/glyph catalog (enriched from local cache if present)."""

    active_by_norm: dict[str, dict[str, Any]] = field(default_factory=dict)
    passive_by_norm: dict[str, dict[str, Any]] = field(default_factory=dict)
    mod_to_parent: dict[str, tuple[str, str]] = field(default_factory=dict)  # norm(mod) -> (parent_skill, mod_name)
    spec_by_norm: dict[str, tuple[str, str]] = field(default_factory=dict)  # norm(choice) -> (slot_label, display_name)
    tree_nodes: dict[str, dict[str, Any]] = field(default_factory=dict)  # node_id_str -> tree node dict
    power_to_name: dict[str, str] = field(default_factory=dict)
    boards_by_norm: dict[str, dict[str, Any]] = field(default_factory=dict)
    glyphs_by_norm: dict[str, str] = field(default_factory=dict)
    mercenaries_by_norm: dict[str, str] = field(default_factory=dict)
    loaded_from_cache: bool = False


_CATALOG_CACHE: dict[str, _D4Catalog] = {}


def _infer_warlock_or_expansion_cluster(pwr_key: str, tree_map: dict[str, Any], cls_key: str) -> str:
    cats = _FALLBACK_SKILL_CATEGORIES_BY_CLASS.get(cls_key) or []
    # Check rewardId name in tree_map (e.g. "Warlock_Core_HellfireDemon" -> "Core", "Paladin_Unlock_Defiance_Aura" -> "Aura")
    for ninfo in tree_map.values():
        if isinstance(ninfo, dict) and ninfo.get("type") == 0 and str(ninfo.get("power")) == pwr_key:
            rid_low = str(ninfo.get("reward") or "").lower()
            for cname in cats:
                if f"_{cname.lower()}_" in rid_low or rid_low.endswith(f"_{cname.lower()}"):
                    return cname
            if cls_key == "paladin":
                if any(t in rid_low for t in ("fallingstar", "shieldcharge", "rally", "aegis")):
                    return "Valor"
                if any(t in rid_low for t in ("consecration", "condemn", "spearoftheheavens", "purify")):
                    return "Justice"
                if any(t in rid_low for t in ("heavensfury", "zenith", "fortress", "arbiter")):
                    return "Ultimate"
                if any(t in rid_low for t in ("blessed", "zeal", "shieldbash", "divinelance")):
                    return "Core"
                return "Basic"
    return "Core"


def _load_d4_catalog(class_name: str) -> _D4Catalog:
    cls_key = (class_name or "").strip().lower()
    if cls_key in _CATALOG_CACHE:
        return _CATALOG_CACHE[cls_key]

    cat = _D4Catalog()
    cat.mercenaries_by_norm.update(_KNOWN_MERCENARIES)
    if cls_key == "warlock":
        for wk, wdisp in _WARLOCK_SHARD_SUMMONS.items():
            cat.spec_by_norm[wk] = ("Soul Shard", wdisp)

    cache_candidates = [
        get_runtime_root() / ".cache" / "maxroll_d4_lookup.json",
        _default_persistent_user_dir() / ".cache" / "maxroll_d4_lookup.json",
    ]
    raw: dict[str, Any] = {}
    for cache_path in cache_candidates:
        if cache_path.exists():
            try:
                loaded = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
                    cat.loaded_from_cache = True
                    break
            except Exception:
                raw = {}

    if raw:
        skills_lu = raw.get("skills") or {}
        trees_lu = raw.get("skill_trees") or {}
        cls_title = cls_key.title()
        tree_map = trees_lu.get(cls_title) or (trees_lu.get("Paladin_NEW") if cls_key == "paladin" else {}) or {}
        cat.tree_nodes = {str(k): v for k, v in tree_map.items() if isinstance(v, dict)}

        # Determine active skill powers + max ranks from the class skill tree (ntype == 0)
        active_powers: set[str] = set()
        tree_powers: set[str] = set()
        power_max_ranks: dict[str, int] = {}
        for ninfo in tree_map.values():
            if isinstance(ninfo, dict) and ninfo.get("power"):
                p_str = str(ninfo["power"])
                tree_powers.add(p_str)
                if ninfo.get("type") == 0:
                    active_powers.add(p_str)
                    mr = int(ninfo.get("max_ranks") or 5)
                    power_max_ranks[p_str] = max(power_max_ranks.get(p_str, 5), mr)

        cls_prefix = f"{cls_key}_" if cls_key else ""
        # Pre-count mod occurrences across active skills in this class so shared generic mods never hijack text scans
        mod_parent_counts: dict[str, int] = {}
        for pwr, meta in skills_lu.items():
            if not isinstance(meta, dict):
                continue
            if cls_prefix and not str(pwr).lower().startswith(cls_prefix):
                continue
            if str(pwr) in active_powers:
                seen_for_skill: set[str] = set()
                for mname in (meta.get("mods") or {}).values():
                    mn_k = _norm_key(_as_text(mname))
                    if mn_k and mn_k not in seen_for_skill:
                        seen_for_skill.add(mn_k)
                        mod_parent_counts[mn_k] = mod_parent_counts.get(mn_k, 0) + 1

        for pwr, meta in skills_lu.items():
            if not isinstance(meta, dict):
                continue
            pwr_str = str(pwr)
            pwr_low = pwr_str.lower()
            name = _as_text(meta.get("name"))
            if not name or name.startswith("(PH)") or "[WIP]" in name:
                continue
            if cls_prefix and not pwr_low.startswith(cls_prefix):
                continue
            cat.power_to_name[pwr_str] = name
            nk = _norm_key(name)
            raw_cluster = _as_text(meta.get("cluster")) or "Core"
            stype = meta.get("type", 0)

            # Index Class Specialization mechanics separately so they never pollute Skill Tree allocations
            if (
                raw_cluster == "Specialization"
                or "classmechanic" in pwr_low
                or "paladin_oath" in pwr_low
                or pwr_low.endswith("_demon")
                or pwr_low == "warlock_demonform"
            ):
                if cls_key == "warlock":
                    if nk in _WARLOCK_SHARD_SUMMONS:
                        cat.spec_by_norm[nk] = ("Soul Shard", _WARLOCK_SHARD_SUMMONS[nk])
                    elif "fragment" in nk:
                        cat.spec_by_norm[nk] = ("Shard Fragment", name)
                elif cls_key == "paladin" and "oath" in pwr_low:
                    cat.spec_by_norm[nk] = ("Oath", name)
                continue

            if pwr_low.endswith("_override"):
                continue

            is_active = (pwr_str in active_powers) or (
                not tree_map
                and raw_cluster not in ("Passive", "Key Passive", "Specialization")
                and "passive" not in pwr_low
            )
            if is_active:
                cluster = raw_cluster
                if cluster in ("Passive", "Specialization", "") and pwr_str in active_powers:
                    cluster = _infer_warlock_or_expansion_cluster(pwr_str, tree_map, cls_key)
                # Prefer real tree power over non-tree duplicate name
                if nk in cat.active_by_norm and pwr_str not in active_powers:
                    continue
                cat.active_by_norm[nk] = {
                    "name": name,
                    "power": pwr_str,
                    "cluster": cluster,
                    "kind": "active",
                    "max_points": power_max_ranks.get(pwr_str, 5),
                    "mods": dict(meta.get("mods") or {}),
                }
                for mname in (meta.get("mods") or {}).values():
                    mn = _as_text(mname)
                    if mn:
                        mn_k = _norm_key(mn)
                        if (
                            mn_k
                            and mn_k not in cat.active_by_norm
                            and mn_k not in _AMBIGUOUS_GENERIC_SKILL_MODS
                            and mod_parent_counts.get(mn_k, 0) == 1
                        ):
                            cat.mod_to_parent.setdefault(mn_k, (name, mn))
                        cat.mod_to_parent[_norm_key(f"{name} {mn}")] = (name, mn)
            else:
                # Only register true Skill Tree passives (present in tree_map, `_talent_` nodes, or Key Passives)
                is_real_passive = (
                    (pwr_str in tree_powers)
                    or ("_talent_" in pwr_low)
                    or (stype == 2)
                    or (raw_cluster.lower() == "key passive")
                )
                if not is_real_passive:
                    continue
                kind = "key_passive" if (stype == 2 or raw_cluster.lower() == "key passive") else "passive"
                cat.passive_by_norm[nk] = {
                    "name": name,
                    "cluster": "Key Passive" if kind == "key_passive" else (raw_cluster or "Passive"),
                    "kind": kind,
                    "max_points": 1 if kind == "key_passive" else 3,
                }

        # Paragon boards for this class
        for bid, bmeta in (raw.get("paragon_boards") or {}).items():
            if not isinstance(bmeta, dict):
                continue
            bid_low = str(bid).lower()
            if cls_key and cls_key not in bid_low:
                continue
            bname = _as_text(bmeta.get("name")) or str(bid)
            entry = dict(bmeta)
            entry["board_id"] = str(bid)
            entry["name"] = "Starting Board" if bname.lower() == "start" else bname
            cat.boards_by_norm[_norm_key(entry["name"])] = entry
            cat.boards_by_norm[_norm_key(bname)] = entry
            if bname.lower() == "start":
                cat.boards_by_norm["starter board"] = entry
                cat.boards_by_norm["starting board"] = entry
                cat.boards_by_norm["start"] = entry
                if cls_key:
                    cat.boards_by_norm[f"{cls_key} starter board"] = entry
                    cat.boards_by_norm[f"{cls_key} starting board"] = entry
            elif cls_key:
                cat.boards_by_norm[_norm_key(f"{cls_key} {bname}")] = entry

        # Paragon glyphs (global across all classes)
        for gid, gname in (raw.get("paragon_glyphs") or {}).items():
            gn = _as_text(gname)
            if gn:
                cat.glyphs_by_norm[_norm_key(gn)] = gn
                cat.glyphs_by_norm[_norm_key(str(gid))] = gn

        # Mercenaries
        for mid, mmeta in (raw.get("mercenaries") or {}).items():
            if isinstance(mmeta, dict) and mmeta.get("name"):
                mn = _as_text(mmeta["name"])
                cat.mercenaries_by_norm[_norm_key(mn)] = mn
                cat.mercenaries_by_norm[_norm_key(str(mid))] = mn

    _CATALOG_CACHE[cls_key] = cat
    return cat


def _extract_state_from_next_f_chunks(chunks: Sequence[str]) -> dict[str, Any] | None:
    """Reassemble Next.js App Router RSC flight chunks (`self.__next_f.push([1, "..."])`) into a state dict."""
    if not chunks:
        return None
    joined = "".join(chunks)
    if not any(
        marker in joined
        for marker in ("buildVariants", "userGeneratedDocumentBy", "genericBuilder", "skillTree")
    ):
        return None

    decoder = json.JSONDecoder()
    collected: list[dict[str, Any]] = []
    for needle in (
        '"userGeneratedDocumentBySlug"',
        '"userGeneratedDocumentBySlugifiedName"',
        '"userGeneratedDocumentById"',
        '"buildVariants"',
    ):
        pos = 0
        while True:
            hit = joined.find(needle, pos)
            if hit < 0:
                break
            pos = hit + len(needle)
            # Walk left up to 256 chars to find the enclosing '{' of this JSON object
            brace = joined.rfind("{", max(0, hit - 256), hit)
            while brace >= 0:
                try:
                    obj, _end = decoder.raw_decode(joined, brace)
                    if isinstance(obj, dict):
                        collected.append(obj)
                        break
                except Exception:
                    brace = joined.rfind("{", max(0, hit - 1024), brace)
                    if brace < 0:
                        break
    if not collected:
        return None
    return {"__rsc_extracted__": collected}


def extract_mobalytics_preloaded_state(html_text: str) -> dict[str, Any] | None:
    """Extract Mobalytics's embedded state (`__PRELOADED_STATE__`, `__NEXT_DATA__`, `__APOLLO_STATE__`, or Next.js RSC `__next_f`)."""
    if not html_text:
        return None
    decoder = json.JSONDecoder()

    for pattern in (
        r"window\.__PRELOADED_STATE__\s*=\s*",
        r"window\.__APOLLO_STATE__\s*=\s*",
        r"<script[^>]+id=[\"']__NEXT_DATA__[\"'][^>]*>\s*",
    ):
        m = re.search(pattern, html_text, re.I)
        if not m:
            continue
        start = m.end()
        while start < len(html_text) and html_text[start] in " \t\r\n":
            start += 1
        if start >= len(html_text) or html_text[start] != "{":
            continue
        try:
            obj, _end = decoder.raw_decode(html_text, start)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            end_script = html_text.find("</script>", start)
            snippet = html_text[start : end_script if end_script > start else start + 4_000_000].strip()
            snippet = snippet.rstrip(";").strip()
            snippet = re.sub(r":\s*undefined\b", ": null", snippet)
            try:
                obj = json.loads(snippet)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                continue

    # Next.js 14/15 App Router RSC payload: self.__next_f.push([1, "..."])
    if "__next_f" in html_text:
        rsc_chunks: list[str] = []
        for m_rsc in re.finditer(r'__next_f\.push\(\s*\[\s*\d+\s*,\s*("(?:[^"\\]|\\.)*")\s*\]\s*\)', html_text, re.S):
            try:
                unescaped = json.loads(m_rsc.group(1))
                if isinstance(unescaped, str):
                    rsc_chunks.append(unescaped)
            except Exception:
                continue
        extracted = _extract_state_from_next_f_chunks(rsc_chunks)
        if extracted is not None:
            return extracted
    return None


@dataclass
class _MobaBuildState:
    build_data: dict[str, Any]
    tags: list[dict[str, Any]]
    content: list[dict[str, Any]]
    variants: dict[str, dict[str, Any]]
    variant_titles: dict[str, str]
    first_child_id: str
    slug_meta: dict[str, dict[str, Any]]


def _read_mobalytics_state(state: dict[str, Any]) -> _MobaBuildState:
    build_data: dict[str, Any] = {}
    tags: list[dict[str, Any]] = []
    content: list[dict[str, Any]] = []
    variant_titles: dict[str, str] = {}
    first_child_id = ""
    slug_meta: dict[str, dict[str, Any]] = {}

    for node in _iter_dicts(state):
        # 1. Locate build document (supports standard guide, profile guide, and byId)
        for doc_key in (
            "userGeneratedDocumentBySlug",
            "userGeneratedDocumentBySlugifiedName",
            "userGeneratedDocumentById",
        ):
            if doc_key in node:
                doc = _as_dict(node[doc_key])
                outer = _as_dict(doc.get("data"))
                inner = _as_dict(outer.get("data"))
                if inner and (not build_data or "buildVariants" in inner):
                    build_data = inner
                if outer.get("tags"):
                    tags.extend(_as_dict_list(_as_dict(outer.get("tags")).get("data")))
                if outer.get("content"):
                    content.extend(_as_dict_list(outer.get("content")))

        # Direct build doc passed without Apollo wrapper (e.g., JSON fixture)
        if not build_data and "buildVariants" in node and isinstance(node.get("buildVariants"), dict):
            build_data = node

        # 2. Variant titles from childrenVariants widget
        if "childrenVariants" in node:
            children = _as_dict_list(node["childrenVariants"])
            if children and not first_child_id:
                first_child_id = _as_text(children[0].get("id"))
            for child in children:
                cid = _as_text(child.get("id"))
                ctitle = _as_text(child.get("title")) or _as_text(child.get("name"))
                if cid and ctitle:
                    variant_titles.setdefault(cid, ctitle)

        # 3. Index any entity dict carrying a slug + readable name/title (skills, glyphs, boards, aspects, boons)
        slug = _as_text(node.get("slug"))
        if slug and len(slug) <= 120:
            title = _as_text(node.get("title")) or _as_text(node.get("name"))
            if title and slug not in slug_meta:
                slug_meta[slug] = {
                    "name": title,
                    "type": _as_text(node.get("type")) or _as_text(node.get("__typename")),
                    "cluster": _as_text(node.get("category")) or _as_text(node.get("cluster")),
                    "max_points": node.get("maxRank") or node.get("maxPoints") or node.get("maxRanks"),
                }

    raw_variants = _as_dict_list(_as_dict(build_data.get("buildVariants")).get("values"))
    variants: dict[str, dict[str, Any]] = {}
    for idx, v in enumerate(raw_variants):
        vid = _as_text(v.get("id")) or f"variant-{idx + 1}"
        variants[vid] = v
        if _as_text(v.get("name")) and vid not in variant_titles:
            variant_titles[vid] = _as_text(v.get("name"))

    return _MobaBuildState(
        build_data=build_data,
        tags=tags,
        content=content,
        variants=variants,
        variant_titles=variant_titles,
        first_child_id=first_child_id,
        slug_meta=slug_meta,
    )


def _extract_variant_id_from_url(url: str) -> str:
    if not url:
        return ""
    decoded = unquote(url)
    m = re.search(r"[?&]variant=([^&#]+)", decoded, re.I)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"activeVariantId,([^&#]+)", decoded, re.I)
    if m2:
        return m2.group(1).strip()
    return ""


def _extract_dom_variant_label(html_text: str, variant_id: str) -> str:
    if not html_text or not variant_id:
        return ""
    m = re.search(rf'data-key=["\']{re.escape(variant_id)}["\'][^>]*>(.*?)</(?:button|div|a)>', html_text, re.S | re.I)
    if not m:
        return ""
    cleaned = html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:60]


def _detect_class_name(mstate: _MobaBuildState, url: str, fallback_text: str) -> str:
    # 1. Explicit class tag in Mobalytics tags
    for tag in mstate.tags:
        if _as_text(tag.get("groupSlug")).lower() == "class":
            name = _as_text(tag.get("name"))
            for cls in _D4_CLASSES:
                if cls.lower() == name.lower():
                    return cls
            if name:
                return name.title()

    # 2. Check URL slug, build name, paragon board slugs, fallback text
    probe = " ".join(
        [
            url,
            _as_text(mstate.build_data.get("name")),
            " ".join(mstate.slug_meta.keys())[:2000],
            fallback_text[:2000],
        ]
    )
    for cls in _D4_CLASSES:
        if re.search(rf"(?:^|[^a-z]){cls}(?:[^a-z]|$)", probe, re.I):
            return cls
    return "Barbarian"


def _select_active_variant(
    mstate: _MobaBuildState,
    url: str,
    active_variant_id: str = "",
) -> tuple[str, dict[str, Any] | None]:
    if not mstate.variants:
        return "", None

    url_vid = _extract_variant_id_from_url(url)
    for cand in (active_variant_id.strip(), url_vid, mstate.first_child_id):
        if cand and cand in mstate.variants:
            return cand, mstate.variants[cand]

    # Pick the richest variant (prefer one with gear + skills + paragon)
    def _variant_richness(v: dict[str, Any]) -> int:
        score = 0
        gb = _as_dict(v.get("genericBuilder"))
        score += len(_as_dict_list(gb.get("slots"))) * 2
        if v.get("paragon"):
            par = _as_dict(v.get("paragon"))
            score += len(_as_dict_list(par.get("boards"))) * 5 + min(30, len(par.get("nodes") or []))
        for k in ("skillTree", "skills", "skillOrder", "skillsOrder", "activeSkills", "skillBar"):
            if v.get(k):
                score += 15
        return score

    best_vid = max(mstate.variants.keys(), key=lambda vid: _variant_richness(mstate.variants[vid]))
    return best_vid, mstate.variants[best_vid]


def _resolve_moba_weapon_slot(
    slot_slug: str,
    title_hint: str,
    implicit_stats: list[dict[str, Any]],
    class_name: str,
) -> str | None:
    sl = slot_slug.lower().strip()
    base = _MOBALYTICS_SLOT_MAP.get(sl)
    if base is None:
        # Strip numeric suffix like "ring-1" -> "ring"
        base = _MOBALYTICS_SLOT_MAP.get(re.sub(r"-?\d+$", "", sl))
    if base is None:
        return None
    if base not in ("one_handed_weapon", "two_handed_weapon", "offhand"):
        return base

    hints = [title_hint.lower()] + [_as_text(imp.get("id")).lower() for imp in implicit_stats]
    joined = " ".join(h for h in hints if h)

    if any(tok in joined for tok in _OFFHAND_TOKENS):
        return "offhand"
    if any(tok in joined for tok in _TWO_HAND_TOKENS):
        return "two_handed_weapon"
    if any(tok in joined for tok in _ONE_HAND_TOKENS):
        return "one_handed_weapon"

    # Class default for ambiguous "weapon" slot (e.g. Spiritborn uses 2H glaive/quarterstaff)
    if sl in ("weapon", "main-hand", "mainhand") and class_name.lower() == "spiritborn":
        return "two_handed_weapon"
    return base


def _clean_moba_stat_label(stat_id: str, primary_stat: str) -> str:
    raw = re.sub(r"[_-]+", " ", (stat_id or "").strip()).strip()
    low = raw.lower()
    if low in ("primary stat", "primary core stat", "main stat", "core stat"):
        return primary_stat
    if low in _STAT_CORRECTIONS:
        return _STAT_CORRECTIONS[low]
    # Strip trailing class/type noise if present
    return raw


def _parse_gear_and_generic_slots(
    variant: dict[str, Any],
    class_name: str,
    catalog: _D4Catalog,
    slug_meta: dict[str, dict[str, Any]],
    warnings: list[str],
) -> tuple[
    dict[str, Any],
    dict[str, Any] | None,
    list[str],
    list[dict[str, Any]],
    dict[str, Any] | None,
]:
    """Extract gear slots, optional talisman, plus any skill-bar / specialization / mercenary slots inside genericBuilder."""
    primary_stat = _CLASS_PRIMARY_STAT.get(class_name.lower(), "Strength")
    raw_slots = _as_dict_list(_as_dict(variant.get("genericBuilder")).get("slots"))

    slots_acc: dict[str, dict[str, Any]] = {}
    talisman_seal: str | None = None
    talisman_charms: list[str] = []
    talisman_sets: list[str] = []
    generic_skill_bar: list[str] = []
    generic_spec_choices: list[dict[str, Any]] = []
    merc_primary: str | None = None
    merc_primary_skills: list[str] = []
    merc_reinf: str | None = None
    merc_reinf_skill: str | None = None
    merc_trigger: str | None = None

    def _bucket(slot: str) -> dict[str, Any]:
        return slots_acc.setdefault(
            slot,
            {"affixes": [], "uniques": [], "aspects": [], "tempers": [], "gems": []},
        )

    for entry in raw_slots:
        slot_slug = _as_text(entry.get("gameSlotSlug")) or _as_text(entry.get("slotSlug"))
        entity = _as_dict(entry.get("gameEntity"))
        entity_type = _as_text(entity.get("type")).lower()
        entity_slug = _as_text(entity.get("slug"))
        nested_ent = _as_dict(entity.get("entity"))
        raw_title = (
            _as_text(nested_ent.get("title"))
            or _as_text(nested_ent.get("name"))
            or _as_text(entity.get("title"))
            or _as_text(entity.get("name"))
            or (slug_meta.get(entity_slug, {}).get("name") if entity_slug else "")
            or (_slug_to_title(entity_slug, strip_class=class_name) if entity_slug else "")
        ).strip()

        sl_low = slot_slug.lower()

        # 1. Active Skills stored inside genericBuilder.slots
        if (
            "skill" in entity_type
            and "merc" not in entity_type
            and "merc" not in sl_low
        ) or re.match(r"^(?:active[-_]?skill|skill[-_]?bar|action[-_]?bar|skill)[-_]?\d+$", sl_low):
            if raw_title:
                resolved = _resolve_skill_name(raw_title, entity_slug, class_name, catalog, slug_meta)
                if resolved and resolved not in generic_skill_bar:
                    generic_skill_bar.append(resolved)
            continue

        # 2. Class Mechanics / Spirit Boons / Enchantments / Arsenal / Book of the Dead / Spirit Hall
        if any(
            tok in entity_type or tok in sl_low
            for tok in (
                "boon",
                "spirit-hall",
                "spirithall",
                "enchantment",
                "specialization",
                "book-of-the-dead",
                "arsenal",
                "technique",
                "expertise",
                "spirit-animal",
            )
        ):
            if raw_title:
                slot_label = _humanize_spec_slot(slot_slug, raw_title, class_name)
                is_bonded = bool(entry.get("isBonded") or entity.get("isBonded") or "bond" in sl_low)
                generic_spec_choices.append({"slot": slot_label, "name": raw_title, "is_bonded": is_bonded})
            continue

        # 3. Mercenaries stored inside genericBuilder.slots
        if "merc" in entity_type or "merc" in sl_low or "reinforcement" in sl_low:
            if raw_title:
                nk = _norm_key(raw_title)
                if "reinforcement" in sl_low:
                    if nk in catalog.mercenaries_by_norm:
                        merc_reinf = catalog.mercenaries_by_norm[nk]
                    elif "trigger" in sl_low:
                        merc_trigger = raw_title
                    else:
                        merc_reinf_skill = raw_title
                else:
                    if nk in catalog.mercenaries_by_norm:
                        merc_primary = catalog.mercenaries_by_norm[nk]
                    elif raw_title not in merc_primary_skills:
                        merc_primary_skills.append(raw_title)
            continue

        # 4. Horadric Seal & Charms (Season 12 / Talisman)
        if entity_type == "seals" or "seal" in sl_low:
            if raw_title:
                talisman_seal = raw_title
            continue
        if entity_type == "charms" or "charm" in sl_low:
            if raw_title and raw_title not in talisman_charms:
                talisman_charms.append(raw_title)
            icon_url = _as_text(entity.get("iconUrl"))
            m_set = re.search(r"/charms/([^/?#.]+)", icon_url)
            if m_set:
                sname = _slug_to_title(m_set.group(1))
                if sname and sname not in talisman_sets:
                    talisman_sets.append(sname)
            continue

        # 5. Standard Equipment Slots (aspects, uniqueItems, items)
        if entity_type and entity_type not in ("aspects", "uniqueitems", "items", "mythicitems", "legendaryitems", "gear"):
            continue

        modifiers = _as_dict(entity.get("modifiers"))
        implicit_stats = _as_dict_list(modifiers.get("implicitStats"))

        # Handle Unique weapon parenthetical suffix like "Grief (1h Sword)"
        item_name = raw_title
        title_weapon_hint = ""
        m_wep = re.fullmatch(r"(.+?)\s+\(([^()]*)\)", item_name)
        if m_wep and entity_type in ("uniqueitems", "mythicitems"):
            title_weapon_hint = m_wep.group(2).strip()
            item_name = m_wep.group(1).strip()

        slot_key = _resolve_moba_weapon_slot(slot_slug, title_weapon_hint, implicit_stats, class_name)
        if not slot_key:
            continue

        b = _bucket(slot_key)

        if item_name:
            is_unique = entity_type in ("uniqueitems", "mythicitems")
            is_aspect = (entity_type == "aspects") or ("aspect" in item_name.lower() and not is_unique)
            if is_unique:
                b["uniques"].append({"name": item_name, "source": lookup_unique_source(item_name)})
            elif is_aspect:
                b["aspects"].append(
                    {
                        "name": item_name,
                        "match_phrases": _default_phrases(item_name),
                        "source": lookup_aspect_source(item_name),
                    }
                )

        # Gear affixes (gearStats)
        for st in _as_dict_list(modifiers.get("gearStats")):
            raw_id = _as_text(st.get("id")) or _as_text(st.get("slug")) or _as_text(st.get("name"))
            if not raw_id:
                continue
            label = _clean_moba_stat_label(raw_id, primary_stat)
            is_ga = bool(st.get("isGreater"))
            key, disp, score = match_affix_label(label, score_cutoff=76.0)
            if key and key != "unknown_affix":
                b["affixes"].append((key, disp or label, is_ga))
                if score < 76.0:
                    warnings.append(f"[{slot_key}] Mobalytics affix '{label}' kept as '{key}'.")

        # Tempering stats
        for tp in _as_dict_list(modifiers.get("temperingStats")):
            tid = _as_text(tp.get("id")) or _as_text(tp.get("slug")) or _as_text(tp.get("name"))
            if tid:
                tlabel = _slug_to_title(tid)
                if tlabel and tlabel not in b["tempers"]:
                    b["tempers"].append(tlabel)

        # Gems / Runes (socketStats)
        for sock in _as_dict_list(modifiers.get("socketStats")):
            sslug = _as_text(sock.get("slug")) or _as_text(sock.get("id")) or _as_text(sock.get("name"))
            if sslug:
                glabel = _slug_to_title(sslug)
                if glabel and glabel not in b["gems"]:
                    b["gems"].append(glabel)

    # Finalize slot dicts
    out_slots: dict[str, Any] = {}
    for slot, cfg in slots_acc.items():
        if not (cfg["affixes"] or cfg["uniques"] or cfg["aspects"] or cfg["tempers"] or cfg["gems"]):
            continue
        seen_k: set[str] = set()
        affixes_list: list[dict[str, Any]] = []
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

    talisman: dict[str, Any] | None = None
    if talisman_seal or talisman_charms or talisman_sets:
        talisman = {}
        if talisman_seal:
            talisman["seal"] = talisman_seal
        if talisman_charms:
            talisman["charms"] = talisman_charms
        if talisman_sets:
            talisman["charm_sets"] = talisman_sets

    merc_dict: dict[str, Any] | None = None
    if merc_primary or merc_reinf:
        merc_dict = {}
        if merc_primary:
            merc_dict["primary"] = merc_primary
        if merc_primary_skills:
            merc_dict["primary_skills"] = merc_primary_skills
        if merc_reinf:
            merc_dict["reinforcement"] = merc_reinf
        if merc_reinf_skill:
            merc_dict["reinforcement_skill"] = merc_reinf_skill
        if merc_trigger:
            merc_dict["trigger"] = merc_trigger

    return out_slots, talisman, generic_skill_bar, generic_spec_choices, merc_dict


def _humanize_spec_slot(slot_slug: str, choice_name: str, class_name: str) -> str:
    low_choice = choice_name.lower().strip()
    if class_name.lower() == "druid" and low_choice in _DRUID_SPIRIT_BOONS:
        return _DRUID_SPIRIT_BOONS[low_choice]
    sl = (slot_slug or "").lower()
    for animal in ("Deer", "Eagle", "Wolf", "Snake"):
        if animal.lower() in sl:
            return animal
    if "enchant" in sl:
        m = re.search(r"(\d+)", sl)
        return f"Enchantment {m.group(1)}" if m else "Enchantment"
    if "technique" in sl or "expertise" in sl:
        return "Technique Slot"
    if "primary" in sl and "spirit" in sl:
        return "Primary Spirit"
    if "secondary" in sl and "spirit" in sl:
        return "Secondary Spirit"
    if sl:
        return _slug_to_title(sl)
    return "Specialization"


def _resolve_skill_name(
    raw_name: str,
    raw_slug: str,
    class_name: str,
    catalog: _D4Catalog,
    slug_meta: dict[str, dict[str, Any]],
) -> str:
    if raw_slug and raw_slug in slug_meta:
        cand = slug_meta[raw_slug].get("name", "")
        if cand:
            raw_name = cand
    if not raw_name and raw_slug:
        raw_name = _slug_to_title(raw_slug, strip_class=class_name)
    nk = _norm_key(raw_name)
    if nk in catalog.active_by_norm:
        return str(catalog.active_by_norm[nk]["name"])
    if nk in catalog.passive_by_norm:
        return str(catalog.passive_by_norm[nk]["name"])
    return raw_name.strip()


def _classify_skill_node(
    raw_name: str,
    raw_slug: str,
    class_name: str,
    catalog: _D4Catalog,
    slug_meta: dict[str, dict[str, Any]],
    explicit_kind: str = "",
    explicit_cluster: str = "",
    explicit_parent: str = "",
) -> dict[str, Any]:
    """Classify a Mobalytics skill node as active, upgrade (linked to parent skill), passive, or key_passive."""
    meta_hit = slug_meta.get(raw_slug, {}) if raw_slug else {}
    label = (raw_name or meta_hit.get("name") or _slug_to_title(raw_slug, strip_class=class_name)).strip()

    # Handle "Skill: Upgrade" syntax (Season 12 Mobalytics format, e.g. "Lightning Storm: Hero of the Storm")
    if ":" in label:
        left, right = [p.strip() for p in label.split(":", 1)]
        if left and right:
            parent_info = _classify_skill_node(left, "", class_name, catalog, slug_meta)
            return {
                "is_upgrade": True,
                "parent_skill": parent_info["name"],
                "upgrade_name": right,
                "cluster": parent_info["cluster"],
                "kind": "upgrade",
                "name": right,
                "max_points": 1,
            }

    nk = _norm_key(label)

    # 1. Explicit parent skill supplied
    if explicit_parent:
        pinfo = _classify_skill_node(explicit_parent, "", class_name, catalog, slug_meta)
        return {
            "is_upgrade": True,
            "parent_skill": pinfo["name"],
            "upgrade_name": label,
            "cluster": pinfo["cluster"],
            "kind": "upgrade",
            "name": label,
            "max_points": 1,
        }

    # 2. Exact Active Skill match in D4 catalog
    if nk in catalog.active_by_norm:
        info = catalog.active_by_norm[nk]
        return {
            "is_upgrade": False,
            "name": info["name"],
            "cluster": explicit_cluster or info["cluster"],
            "kind": "active",
            "max_points": info.get("max_points", 5),
        }

    # 3. Exact Mod/Augment match in D4 catalog (e.g. "Hero of the Storm" -> Lightning Storm)
    if nk in catalog.mod_to_parent:
        parent_name, mod_name = catalog.mod_to_parent[nk]
        parent_cluster = catalog.active_by_norm.get(_norm_key(parent_name), {}).get("cluster", "Core")
        return {
            "is_upgrade": True,
            "parent_skill": parent_name,
            "upgrade_name": mod_name,
            "cluster": parent_cluster,
            "kind": "upgrade",
            "name": mod_name,
            "max_points": 1,
        }

    # 4. Classic Diablo IV upgrade prefix ("Enhanced Lightning Storm", "Primal Lightning Storm", "Supreme Cataclysm")
    words = label.split()
    if len(words) >= 2 and words[0].lower() in _UPGRADE_PREFIXES:
        rem = " ".join(words[1:])
        rem_k = _norm_key(rem)
        if rem_k in catalog.active_by_norm:
            info = catalog.active_by_norm[rem_k]
            return {
                "is_upgrade": True,
                "parent_skill": info["name"],
                "upgrade_name": label,
                "cluster": info["cluster"],
                "kind": "upgrade",
                "name": label,
                "max_points": 1,
            }
        # Even offline without cache, "Enhanced / Primal / Raging / Supreme <Skill>" is clearly an upgrade!
        if words[0].lower() in ("enhanced", "primal", "raging", "fierce", "wild", "supreme", "prime", "preserving"):
            return {
                "is_upgrade": True,
                "parent_skill": rem,
                "upgrade_name": label,
                "cluster": explicit_cluster or "Core",
                "kind": "upgrade",
                "name": label,
                "max_points": 1,
            }

    # 5. Exact Passive / Key Passive match in D4 catalog
    if nk in catalog.passive_by_norm:
        info = catalog.passive_by_norm[nk]
        return {
            "is_upgrade": False,
            "name": info["name"],
            "cluster": explicit_cluster or info["cluster"],
            "kind": info["kind"],
            "max_points": info.get("max_points", 3),
        }

    # 6. Fallback using explicit metadata hints or slug cues
    ek = (explicit_kind or meta_hit.get("type") or "").lower()
    ec = explicit_cluster or meta_hit.get("cluster") or ""
    if "key" in ek and "passive" in ek or ec.lower() == "key passive":
        kind = "key_passive"
        cluster = "Key Passive"
        max_pts = 1
    elif "upgrade" in ek or "modifier" in ek or "augment" in ek or "node_upgrade" in ek:
        kind = "upgrade"
        cluster = ec or "Core"
        max_pts = 1
    elif "passive" in ek or "passive" in raw_slug.lower() or ec.lower() == "passive":
        kind = "passive"
        cluster = ec or "Passive"
        max_pts = 3
    else:
        kind = "active"
        cluster = ec or "Core"
        max_pts = 5

    raw_max = meta_hit.get("max_points")
    if isinstance(raw_max, int) and 1 <= raw_max <= 15:
        max_pts = raw_max

    return {
        "is_upgrade": False,
        "name": label,
        "cluster": cluster,
        "kind": kind,
        "max_points": max_pts,
    }


def _extract_skill_entries_from_obj(
    obj: Any,
    class_name: str,
    catalog: _D4Catalog,
    slug_meta: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    """Normalize any Mobalytics skill container (list of slugs/dicts or slug->rank dict) into raw entries.

    Returns ``(entries, is_explicit_order)`` where ``is_explicit_order`` is True if the input represents
    a chronological 1-by-1 leveling order rather than summary point totals.
    """
    entries: list[dict[str, Any]] = []
    if not obj:
        return entries, False

    # Unwrap common wrapper keys
    if isinstance(obj, dict):
        for list_key in (
            "steps",
            "order",
            "skillOrder",
            "skillsOrder",
            "levelingOrder",
            "progression",
            "selectedNodes",
            "skillNodes",
            "nodes",
            "allocations",
            "skills",
            "points",
            "values",
            "items",
            "entries",
        ):
            sub = obj.get(list_key)
            if isinstance(sub, list) and sub:
                sub_entries, sub_ordered = _extract_skill_entries_from_obj(sub, class_name, catalog, slug_meta)
                if sub_entries:
                    is_ord = sub_ordered or list_key in ("steps", "order", "skillOrder", "skillsOrder", "levelingOrder", "progression")
                    return sub_entries, is_ord
            elif isinstance(sub, dict) and sub:
                sub_entries, sub_ordered = _extract_skill_entries_from_obj(sub, class_name, catalog, slug_meta)
                if sub_entries:
                    return sub_entries, sub_ordered

        # Direct mapping: {"druid-lightning-storm": 5, "druid-storm-strike": 1} or {"druid-x": {"points": 3}}
        mapped: list[dict[str, Any]] = []
        for k, v in obj.items():
            if k.startswith("__") or k in ("id", "name", "title", "type", "skillBar", "activeSkills", "equippedSkills"):
                continue
            if isinstance(v, (int, float)) and int(v) > 0:
                mapped.append({"slug": str(k), "points": int(v)})
            elif isinstance(v, dict):
                pts = v.get("points") or v.get("rank") or v.get("ranks") or v.get("value") or v.get("level")
                if isinstance(pts, (int, float)) and int(pts) > 0:
                    mapped.append(
                        {
                            "slug": _as_text(v.get("slug")) or str(k),
                            "name": _as_text(v.get("name")) or _as_text(v.get("title")),
                            "points": int(pts),
                            "kind": _as_text(v.get("kind")) or _as_text(v.get("type")),
                            "cluster": _as_text(v.get("cluster")) or _as_text(v.get("category")),
                            "parent": _as_text(v.get("parent")) or _as_text(v.get("parentSkill")),
                            "upgrades": v.get("upgrades") if isinstance(v.get("upgrades"), list) else [],
                        }
                    )
        return mapped, False

    if isinstance(obj, list):
        has_step_field = False
        seen_slugs: set[str] = set()
        repeated_slug = False

        for el in obj:
            if isinstance(el, str) and el.strip():
                sl = el.strip()
                if sl in seen_slugs:
                    repeated_slug = True
                seen_slugs.add(sl)
                entries.append({"slug": sl, "points": 1})
            elif isinstance(el, dict):
                # Nested entity containers: {"skill": {...}}, {"node": {...}}, {"gameEntity": {...}}
                inner = (
                    _as_dict(el.get("gameEntity"))
                    or _as_dict(el.get("skill"))
                    or _as_dict(el.get("node"))
                    or _as_dict(el.get("entity"))
                )
                slug = _as_text(el.get("slug")) or _as_text(inner.get("slug")) or _as_text(el.get("skillSlug"))
                name = (
                    _as_text(el.get("name"))
                    or _as_text(el.get("title"))
                    or _as_text(inner.get("title"))
                    or _as_text(inner.get("name"))
                )
                if not slug and not name:
                    # Might be a grouped cluster bucket like {"name": "Core", "skills": [...]}
                    nested_list = el.get("skills") or el.get("nodes") or el.get("items") or el.get("data")
                    if isinstance(nested_list, list):
                        sub_e, _ = _extract_skill_entries_from_obj(nested_list, class_name, catalog, slug_meta)
                        entries.extend(sub_e)
                    continue

                if el.get("step") is not None or el.get("order") is not None or (
                    el.get("level") is not None and el.get("points") is None and el.get("ranks") is None
                ):
                    has_step_field = True

                raw_pts = el.get("points")
                if raw_pts is None:
                    raw_pts = el.get("ranks")
                if raw_pts is None:
                    raw_pts = el.get("rank")
                if raw_pts is None:
                    raw_pts = el.get("value")
                if raw_pts is None:
                    raw_pts = el.get("count")

                pts = int(raw_pts) if isinstance(raw_pts, (int, float)) and int(raw_pts) > 0 else 1
                key_id = slug or name
                if key_id in seen_slugs:
                    repeated_slug = True
                seen_slugs.add(key_id)

                raw_ups = (
                    el.get("upgrades")
                    or el.get("modifiers")
                    or el.get("selectedUpgrades")
                    or el.get("selectedModifiers")
                    or el.get("children")
                )
                entries.append(
                    {
                        "slug": slug,
                        "name": name,
                        "points": pts,
                        "step": el.get("step") or el.get("order") or el.get("level"),
                        "kind": _as_text(el.get("kind")) or _as_text(el.get("type")) or _as_text(inner.get("type")),
                        "cluster": _as_text(el.get("cluster")) or _as_text(el.get("category")) or _as_text(inner.get("category")),
                        "parent": _as_text(el.get("parent")) or _as_text(el.get("parentSkill")) or _as_text(inner.get("parent")),
                        "upgrades": raw_ups if isinstance(raw_ups, list) else [],
                    }
                )

        # Repeated slugs (e.g. "druid-lightning-storm" listed 5 separate times) or explicit step numbers = 1-by-1 order!
        is_order = repeated_slug or has_step_field
        return entries, is_order

    return [], False


def _extract_skill_bar_from_obj(
    obj: Any,
    class_name: str,
    catalog: _D4Catalog,
    slug_meta: dict[str, dict[str, Any]],
) -> list[str]:
    bar: list[str] = []
    if not obj:
        return bar
    items = obj
    if isinstance(obj, dict):
        items = obj.get("slots") or obj.get("skills") or obj.get("values") or obj.get("items") or list(obj.values())
    if not isinstance(items, list):
        return bar
    for el in items:
        slug = ""
        name = ""
        if isinstance(el, str):
            slug = el.strip()
        elif isinstance(el, dict):
            inner = _as_dict(el.get("gameEntity")) or _as_dict(el.get("skill")) or _as_dict(el.get("entity"))
            slug = _as_text(el.get("slug")) or _as_text(inner.get("slug"))
            name = (
                _as_text(el.get("name"))
                or _as_text(el.get("title"))
                or _as_text(inner.get("title"))
                or _as_text(inner.get("name"))
            )
        if not slug and not name:
            continue
        resolved = _resolve_skill_name(name, slug, class_name, catalog, slug_meta)
        if resolved and resolved not in bar:
            bar.append(resolved)
    return bar[:6]


def _extract_mobalytics_skills(
    variant: dict[str, Any],
    mstate: _MobaBuildState,
    chosen_vid: str,
    class_name: str,
    catalog: _D4Catalog,
    generic_skill_bar: list[str],
    html_text: str = "",
    fallback_text: str = "",
) -> dict[str, Any] | None:
    skill_bar: list[str] = list(generic_skill_bar)

    # 1. Extract Active Skill Bar from structured variant fields
    for bar_key in ("skillBar", "activeSkills", "skillsBar", "equippedSkills", "actionBar"):
        for sk in _extract_skill_bar_from_obj(variant.get(bar_key), class_name, catalog, mstate.slug_meta):
            if sk not in skill_bar:
                skill_bar.append(sk)

    for container_key in ("skillTree", "skills", "skillsTree", "skillBuilder"):
        cont = _as_dict(variant.get(container_key))
        for bar_key in ("skillBar", "activeSkills", "equippedSkills", "actionBar"):
            for sk in _extract_skill_bar_from_obj(cont.get(bar_key), class_name, catalog, mstate.slug_meta):
                if sk not in skill_bar:
                    skill_bar.append(sk)

    # 2. Extract Skill Tree allocations / Leveling Order from structured variant fields
    raw_entries: list[dict[str, Any]] = []
    is_ordered = False

    # Prefer explicit leveling order first if present
    for order_key in ("skillOrder", "skillsOrder", "levelingOrder", "skillProgression"):
        if variant.get(order_key):
            e, ord_flag = _extract_skill_entries_from_obj(variant[order_key], class_name, catalog, mstate.slug_meta)
            if e:
                raw_entries = e
                is_ordered = True
                break

    if not raw_entries:
        for tree_key in ("skillTree", "skills", "skillsTree", "skillBuilder", "passiveTree", "talents"):
            if variant.get(tree_key):
                e, ord_flag = _extract_skill_entries_from_obj(variant[tree_key], class_name, catalog, mstate.slug_meta)
                if e:
                    raw_entries = e
                    is_ordered = ord_flag
                    break

    # Also inspect NGF content widgets (e.g., Skill Progression / Skill Tree widgets bound to this variant)
    if not raw_entries and mstate.content:
        for widget in mstate.content:
            wtype = _as_text(widget.get("__typename")).lower()
            wdata = _as_dict(widget.get("data"))
            wtitle = _as_text(wdata.get("title")).lower()
            if "skill" not in wtype and "skill" not in wtitle:
                continue
            # If widget specifies variantId, prefer matching chosen_vid
            wvid = _as_text(wdata.get("variantId"))
            if wvid and chosen_vid and wvid != chosen_vid:
                continue
            for cand_key in ("skillOrder", "skillsOrder", "skillTree", "skills", "nodes", "steps", "values"):
                if wdata.get(cand_key):
                    e, ord_flag = _extract_skill_entries_from_obj(wdata[cand_key], class_name, catalog, mstate.slug_meta)
                    if e:
                        raw_entries = e
                        is_ordered = ord_flag or ("order" in cand_key.lower() or "step" in cand_key.lower())
                        break
            if raw_entries:
                break

    # 3. Compile allocations + optional exact 1-by-1 leveling_order
    alloc_order: list[str] = []
    alloc_map: dict[str, dict[str, Any]] = {}
    steps_out: list[dict[str, Any]] = []
    rank_tracker: dict[str, int] = {}

    # Sort by explicit step number if present and all entries have numeric step
    if is_ordered and raw_entries and all(isinstance(x.get("step"), (int, float)) for x in raw_entries):
        raw_entries = sorted(raw_entries, key=lambda x: float(x["step"]))

    for item in raw_entries:
        info = _classify_skill_node(
            raw_name=str(item.get("name") or ""),
            raw_slug=str(item.get("slug") or ""),
            class_name=class_name,
            catalog=catalog,
            slug_meta=mstate.slug_meta,
            explicit_kind=str(item.get("kind") or ""),
            explicit_cluster=str(item.get("cluster") or ""),
            explicit_parent=str(item.get("parent") or ""),
        )
        pts = max(1, int(item.get("points") or 1))

        if info.get("is_upgrade"):
            parent_name = str(info["parent_skill"])
            up_name = str(info["upgrade_name"])
            pk = parent_name.lower()
            if pk not in alloc_map:
                alloc_map[pk] = {
                    "name": parent_name,
                    "cluster": info["cluster"],
                    "points": 1,
                    "max_points": 5,
                    "kind": "active",
                    "upgrades": [],
                }
                alloc_order.append(pk)
            if up_name and up_name not in alloc_map[pk]["upgrades"]:
                alloc_map[pk]["upgrades"].append(up_name)
            if is_ordered:
                steps_out.append(
                    {
                        "step": len(steps_out) + 1,
                        "skill": parent_name,
                        "cluster": info["cluster"],
                        "action": "upgrade",
                        "upgrade_name": up_name,
                    }
                )
            continue

        sname = str(info["name"])
        if not sname:
            continue
        sk = sname.lower()
        if sk not in alloc_map:
            alloc_map[sk] = {
                "name": sname,
                "cluster": info["cluster"],
                "points": 0,
                "max_points": int(info.get("max_points") or (1 if info["kind"] == "key_passive" else 5)),
                "kind": info["kind"],
                "upgrades": [],
            }
            alloc_order.append(sk)

        al = alloc_map[sk]
        if is_ordered:
            # Repeated click increments by 1 (or pts if step explicitly states rank jump)
            inc = 1 if pts == 1 or rank_tracker.get(sk, 0) > 0 else pts
            for _ in range(inc):
                rank_tracker[sk] = rank_tracker.get(sk, 0) + 1
                al["points"] = max(al["points"], rank_tracker[sk])
                steps_out.append(
                    {
                        "step": len(steps_out) + 1,
                        "skill": sname,
                        "cluster": al["cluster"],
                        "action": al["kind"],
                        "rank": rank_tracker[sk],
                        "max_rank": al["max_points"],
                        "_sk": sk,
                    }
                )
        else:
            al["points"] = max(al["points"], pts)
            al["max_points"] = max(int(al["max_points"]), al["points"])

        # Attach inline upgrades if provided on the allocation dict (supports Skill Tree 2.0 ranked modifiers too!)
        for raw_up in item.get("upgrades") or []:
            if isinstance(raw_up, str):
                up_str = _as_text(raw_up)
            else:
                ud = _as_dict(raw_up)
                u_inner = _as_dict(ud.get("gameEntity")) or _as_dict(ud.get("modifier")) or _as_dict(ud.get("entity"))
                up_str = (
                    _as_text(ud.get("name"))
                    or _as_text(ud.get("title"))
                    or _as_text(u_inner.get("title"))
                    or _as_text(u_inner.get("name"))
                    or _slug_to_title(_as_text(ud.get("slug") or u_inner.get("slug")), strip_class=class_name)
                )
                u_pts = ud.get("points") or ud.get("rank") or ud.get("ranks") or ud.get("value")
                u_max = ud.get("maxPoints") or ud.get("maxRank") or ud.get("maxRanks")
                if up_str and isinstance(u_pts, (int, float)) and int(u_pts) > 1:
                    up_str = f"{up_str} ({int(u_pts)}/{int(u_max)})" if isinstance(u_max, (int, float)) and int(u_max) >= int(u_pts) else f"{up_str} ({int(u_pts)})"
            if up_str and up_str not in al["upgrades"]:
                al["upgrades"].append(up_str)

    # Fix step max_rank to match final allocated points per skill
    for st in steps_out:
        sk_id = st.pop("_sk", None)
        if sk_id and sk_id in alloc_map:
            st["max_rank"] = alloc_map[sk_id]["points"]

    allocations = [alloc_map[k] for k in alloc_order if alloc_map[k]["points"] > 0]

    # 4. DOM / Plain-text fallback if structured state had missing skills or skill_bar
    if (not allocations or not skill_bar) and (html_text or fallback_text):
        fb_skills = extract_skills_from_text_or_html(
            text=fallback_text,
            html_text=html_text,
            class_name=class_name,
        )
        if fb_skills:
            if not skill_bar and fb_skills.get("skill_bar"):
                skill_bar = fb_skills["skill_bar"]
            if not allocations and fb_skills.get("allocations"):
                allocations = fb_skills["allocations"]

    # Backfill skill_bar from top active allocations if Mobalytics didn't emit a separate bar array
    if not skill_bar and allocations:
        skill_bar = [a["name"] for a in allocations if a.get("kind") == "active"][:6]

    if not skill_bar and not allocations and not steps_out:
        return None

    out: dict[str, Any] = {}
    if skill_bar:
        out["skill_bar"] = skill_bar[:6]
    if allocations:
        out["allocations"] = allocations
    if steps_out:
        out["leveling_order"] = steps_out
    return out


def _fix_starting_board_slug(slug: str) -> str:
    low = slug.lower()
    for cls in _D4_CLASSES:
        cl = cls.lower()
        if low.startswith(f"{cl}-starter-board"):
            return f"{cl}-starting-board" + slug[len(f"{cl}-starter-board") :]
    return slug


def _extract_mobalytics_paragon(
    variant: dict[str, Any],
    mstate: _MobaBuildState,
    chosen_vid: str,
    class_name: str,
    catalog: _D4Catalog,
    html_text: str = "",
    fallback_text: str = "",
) -> dict[str, Any] | None:
    paragon_data = _as_dict(variant.get("paragon"))

    # Check alternative keys / NGF content widgets if variant.paragon is empty
    if not paragon_data.get("boards"):
        for alt_k in ("paragonBoard", "paragonBoards", "paragonSteps"):
            alt = variant.get(alt_k)
            if isinstance(alt, dict) and alt.get("boards"):
                paragon_data = alt
                break
            if isinstance(alt, list) and alt:
                last = alt[-1]
                if isinstance(last, dict) and last.get("boards"):
                    paragon_data = last
                    break

    if not paragon_data.get("boards") and mstate.content:
        for widget in mstate.content:
            wtype = _as_text(widget.get("__typename")).lower()
            wdata = _as_dict(widget.get("data"))
            if "paragon" not in wtype and "paragon" not in _as_text(wdata.get("title")).lower():
                continue
            wvid = _as_text(wdata.get("variantId"))
            if wvid and chosen_vid and wvid != chosen_vid:
                continue
            if isinstance(wdata.get("paragon"), dict) and wdata["paragon"].get("boards"):
                paragon_data = wdata["paragon"]
                break
            if wdata.get("boards"):
                paragon_data = wdata
                break

    raw_boards = _as_dict_list(paragon_data.get("boards"))
    raw_nodes_list = paragon_data.get("nodes") or []
    node_slugs: list[str] = []
    for nd in raw_nodes_list:
        if isinstance(nd, str) and nd.strip():
            node_slugs.append(nd.strip())
        elif isinstance(nd, dict):
            sl = _as_text(nd.get("slug")) or _as_text(nd.get("id"))
            if sl:
                node_slugs.append(sl)

    boards_out: list[dict[str, Any]] = []
    glyph_prio: list[str] = []

    for idx, b in enumerate(raw_boards):
        board_obj = _as_dict(b.get("board"))
        raw_slug = _as_text(board_obj.get("slug")) or _as_text(b.get("slug")) or _as_text(b.get("boardSlug"))
        if not raw_slug:
            continue
        alt_slug = _fix_starting_board_slug(raw_slug)
        # Also allow reverse starter/starting match
        rev_slug = alt_slug.replace("-starting-board", "-starter-board")

        # Rotation: Mobalytics stores degrees (0, 90, 180, 270); also handle quarter-turns (1, 2, 3) safely
        raw_rot = int(b.get("rotation") or 0)
        if raw_rot in (1, 2, 3):
            rot_deg = raw_rot * 90
        else:
            rot_deg = raw_rot % 360

        # Collect (x, y) coordinates belonging to this board
        slug_alts = list(dict.fromkeys(s for s in (raw_slug, alt_slug, rev_slug) if s))
        node_pat = re.compile(
            r"^(?:" + "|".join(re.escape(s) for s in slug_alts) + r")-x(\d+)-y(\d+)$",
            re.I,
        )
        coords: list[tuple[int, int]] = []
        for nslug in node_slugs:
            m = node_pat.fullmatch(nslug)
            if m:
                coords.append((int(m.group(1)), int(m.group(2))))

        # Also support per-board inline nodes if present
        inline_nodes = b.get("nodes")
        if not coords and isinstance(inline_nodes, list):
            for nd in inline_nodes:
                if isinstance(nd, dict) and nd.get("x") is not None and nd.get("y") is not None:
                    coords.append((int(nd["x"]), int(nd["y"])))
                elif isinstance(nd, str):
                    m = re.search(r"x(\d+)-y(\d+)$", nd, re.I)
                    if m:
                        coords.append((int(m.group(1)), int(m.group(2))))

        # Mobalytics coordinates are 1-based (1..21); auto-detect 0-based if min coord == 0
        is_zero_based = bool(coords) and any(x == 0 or y == 0 for x, y in coords)
        alloc_indices: list[int] = []
        for x, y in coords:
            cx = x if is_zero_based else (x - 1)
            cy = y if is_zero_based else (y - 1)
            if 0 <= cx < _GRID_SIZE and 0 <= cy < _GRID_SIZE:
                alloc_indices.append(cy * _GRID_SIZE + cx)
        alloc_indices = sorted(set(alloc_indices))
        alloc_set = set(alloc_indices)

        # Resolve human board name & enrich 21x21 board metadata from D4 catalog
        human_name = (
            _as_text(board_obj.get("title"))
            or _as_text(board_obj.get("name"))
            or (mstate.slug_meta.get(raw_slug, {}).get("name") or "")
            or _slug_to_title(alt_slug, strip_class=class_name)
        )
        if human_name.lower() in ("starter board", "start", "starting board"):
            human_name = "Starting Board"

        bmeta = (
            catalog.boards_by_norm.get(_norm_key(human_name))
            or catalog.boards_by_norm.get(_norm_key(alt_slug))
            or catalog.boards_by_norm.get(_norm_key(raw_slug))
            or {}
        )
        if bmeta.get("name"):
            human_name = str(bmeta["name"])

        # Resolve glyph name & target level
        glyph_obj = _as_dict(b.get("glyph"))
        glyph_slug = _as_text(glyph_obj.get("slug")) or (_as_text(b.get("glyph")) if isinstance(b.get("glyph"), str) else "")
        glyph_name = (
            _as_text(glyph_obj.get("title"))
            or _as_text(glyph_obj.get("name"))
            or (mstate.slug_meta.get(glyph_slug, {}).get("name") if glyph_slug else "")
            or (_slug_to_title(glyph_slug, strip_class=class_name) if glyph_slug else "")
        )
        if glyph_name:
            gn_hit = catalog.glyphs_by_norm.get(_norm_key(glyph_name))
            if gn_hit:
                glyph_name = gn_hit
            if glyph_name not in glyph_prio:
                glyph_prio.append(glyph_name)

        raw_glv = int(b.get("glyphLevel") or 0)
        target_lv = 46 if raw_glv <= 0 or raw_glv >= 46 else max(15, raw_glv)

        board_dict: dict[str, Any] = {
            "index": idx + 1,
            "board_id": str(bmeta.get("board_id") or alt_slug),
            "name": human_name,
            "rotation": rot_deg,
            "glyph_target_level": target_lv,
            "allocated_indices": alloc_indices,
        }
        if glyph_name:
            board_dict["glyph"] = glyph_name

        # Enrich socket, legendary, rare, and gate coordinates from D4 catalog
        if bmeta:
            rares_map = bmeta.get("rares") or {}
            rare_indices = sorted(int(k) for k in rares_map)
            taken_rares = [rname for k, rname in rares_map.items() if int(k) in alloc_set]
            leg_idx = bmeta.get("legendary_idx")
            leg_name = bmeta.get("legendary_name") if (leg_idx is not None and (not alloc_set or int(leg_idx) in alloc_set)) else None
            if leg_name:
                board_dict["legendary_node"] = str(leg_name)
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

    # Fallback to text/HTML Paragon extraction if structured state had zero boards
    if not boards_out and (html_text or fallback_text):
        fb_paragon = extract_paragon_from_text_or_html(
            text=fallback_text,
            html_text=html_text,
            class_name=class_name,
        )
        if fb_paragon:
            return fb_paragon

    if not boards_out:
        return None
    return {
        "boards": boards_out,
        "glyph_priority": glyph_prio,
        "notes": "Tip: Hold Ctrl + Left Click in Diablo IV Paragon screen to auto-path directly to any node.",
    }


def _extract_mobalytics_specialization(
    variant: dict[str, Any],
    mstate: _MobaBuildState,
    class_name: str,
    generic_choices: list[dict[str, Any]],
    fallback_text: str = "",
) -> dict[str, Any] | None:
    choices: list[dict[str, Any]] = list(generic_choices)
    seen: set[tuple[str, str]] = {(c["slot"].lower(), c["name"].lower()) for c in choices}

    def _add_choice(slot_lbl: str, name: str, bonded: bool = False) -> None:
        n = name.strip()
        if not n:
            return
        key = (slot_lbl.lower(), n.lower())
        if key not in seen:
            seen.add(key)
            choices.append({"slot": slot_lbl, "name": n, "is_bonded": bonded})

    for spec_key in (
        "classSpecialization",
        "specialization",
        "classMechanic",
        "spiritBoons",
        "boons",
        "enchantments",
        "bookOfTheDead",
        "arsenal",
        "technique",
        "spiritHall",
    ):
        raw = variant.get(spec_key)
        if not raw:
            continue
        if isinstance(raw, str):
            nm = mstate.slug_meta.get(raw, {}).get("name") or _slug_to_title(raw, strip_class=class_name)
            _add_choice(_humanize_spec_slot(spec_key, nm, class_name), nm)
        elif isinstance(raw, list):
            for el in raw:
                if isinstance(el, str):
                    nm = mstate.slug_meta.get(el, {}).get("name") or _slug_to_title(el, strip_class=class_name)
                    _add_choice(_humanize_spec_slot(spec_key, nm, class_name), nm)
                elif isinstance(el, dict):
                    inner = _as_dict(el.get("gameEntity")) or _as_dict(el.get("boon")) or _as_dict(el.get("entity"))
                    sl = _as_text(el.get("slug")) or _as_text(inner.get("slug"))
                    nm = (
                        _as_text(el.get("name"))
                        or _as_text(el.get("title"))
                        or _as_text(inner.get("title"))
                        or _as_text(inner.get("name"))
                        or (mstate.slug_meta.get(sl, {}).get("name") if sl else "")
                        or (_slug_to_title(sl, strip_class=class_name) if sl else "")
                    )
                    slot_lbl = _as_text(el.get("slot")) or _as_text(el.get("spirit")) or _as_text(el.get("animal"))
                    slot_lbl = _humanize_spec_slot(slot_lbl or spec_key, nm, class_name)
                    _add_choice(slot_lbl, nm, bonded=bool(el.get("isBonded") or el.get("bonded")))
        elif isinstance(raw, dict):
            # e.g. {"deer": "prickleskin", "eagle": ["scythe-talons", "iron-feather"], "bonded": "eagle"}
            bonded_group = _as_text(raw.get("bonded") or raw.get("bondedSpirit") or raw.get("spiritBond")).lower()
            for k, v in raw.items():
                if k in ("id", "bonded", "bondedSpirit", "spiritBond", "__typename"):
                    continue
                is_b = bool(bonded_group and k.lower() == bonded_group)
                vals = v if isinstance(v, list) else [v]
                for item in vals:
                    if isinstance(item, str) and item.strip():
                        nm = mstate.slug_meta.get(item, {}).get("name") or _slug_to_title(item, strip_class=class_name)
                        _add_choice(_humanize_spec_slot(k, nm, class_name), nm, bonded=is_b)
                    elif isinstance(item, dict):
                        sl = _as_text(item.get("slug"))
                        nm = _as_text(item.get("name")) or _as_text(item.get("title")) or (mstate.slug_meta.get(sl, {}).get("name") if sl else "") or (_slug_to_title(sl, strip_class=class_name) if sl else "")
                        _add_choice(_humanize_spec_slot(k, nm, class_name), nm, bonded=is_b or bool(item.get("isBonded")))

    # Text fallback for Druid Spirit Boons & Warlock Soul Shards / Paladin Oaths
    if not choices and fallback_text:
        clean_fb = _truncate_before_comments_or_faq(fallback_text)
        low_txt = clean_fb.lower()
        if class_name.lower() == "druid":
            for boon_low, animal in _DRUID_SPIRIT_BOONS.items():
                if re.search(rf"\b{re.escape(boon_low)}\b", low_txt):
                    _add_choice(animal, _slug_to_title(boon_low))
        else:
            cat = _load_d4_catalog(class_name)
            for spec_nk, (slot_lbl, disp_name) in cat.spec_by_norm.items():
                if re.search(rf"\b{re.escape(spec_nk)}\b", _norm_key(clean_fb)):
                    _add_choice(slot_lbl, disp_name)

    if not choices:
        return None
    return {
        "system_name": _CLASS_SPEC_SYSTEM_NAME.get(class_name.lower(), f"{class_name} Specialization"),
        "choices": choices,
    }


def _extract_mobalytics_mercenary(
    variant: dict[str, Any],
    mstate: _MobaBuildState,
    catalog: _D4Catalog,
    generic_merc: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if generic_merc:
        return generic_merc
    raw = _as_dict(variant.get("mercenary")) or _as_dict(variant.get("mercenaries"))
    if not raw:
        return None

    def _name_of(val: Any) -> str:
        if isinstance(val, str):
            nm = mstate.slug_meta.get(val, {}).get("name") or _slug_to_title(val)
            return catalog.mercenaries_by_norm.get(_norm_key(nm), nm)
        if isinstance(val, dict):
            sl = _as_text(val.get("slug"))
            nm = _as_text(val.get("name")) or _as_text(val.get("title")) or (mstate.slug_meta.get(sl, {}).get("name") if sl else "") or (_slug_to_title(sl) if sl else "")
            return catalog.mercenaries_by_norm.get(_norm_key(nm), nm)
        return ""

    primary = _name_of(raw.get("primary") or raw.get("hired") or raw.get("main"))
    reinf = _name_of(raw.get("reinforcement") or raw.get("secondary"))
    primary_skills: list[str] = []
    for sk in raw.get("primarySkills") or raw.get("skills") or []:
        sn = _name_of(sk)
        if sn and sn not in primary_skills:
            primary_skills.append(sn)
    reinf_skill = _name_of(raw.get("reinforcementSkill") or raw.get("opportunitySkill"))
    trigger = _name_of(raw.get("trigger") or raw.get("opportunity"))

    if not primary and not reinf:
        return None
    out: dict[str, Any] = {}
    if primary:
        out["primary"] = primary
    if primary_skills:
        out["primary_skills"] = primary_skills
    if reinf:
        out["reinforcement"] = reinf
    if reinf_skill:
        out["reinforcement_skill"] = reinf_skill
    if trigger:
        out["trigger"] = trigger
    return out


# ---------------------------------------------------------------------------
# Text & Rendered-HTML Fallback Extractors (also used for text-only imports!)
# ---------------------------------------------------------------------------


def _truncate_before_comments_or_faq(raw: str) -> str:
    """Cut guide prose before bottom FAQ / User Comments / Similar Builds so user questions never pollute Gear or Skills."""
    if not raw:
        return ""
    for m in re.finditer(
        r"\n\s*(?:frequently\s+asked\s+questions|f\.?a\.?q\.?|comments?\s*(?:\(\d+\))?|leave\s+a\s+comment|similar\s+builds|more\s+builds\s+like\s+this)\s*\n",
        raw,
        re.I,
    ):
        # Skip top-of-page navbar links; only cut once past header chrome
        if m.start() >= min(800, max(120, len(raw) // 5)):
            return raw[: m.start()]
    return raw


def extract_skills_from_text_or_html(
    text: str = "",
    html_text: str = "",
    class_name: str = "",
) -> dict[str, Any] | None:
    """Best-effort extraction of Skills (Action Bar, Ranks, Upgrades, Passives) from visible text or rendered HTML.

    Strictly validates candidate names against the canonical Diablo IV class catalog so UI chrome never leaks in.
    """
    catalog = _load_d4_catalog(class_name)
    clean_text = _truncate_before_comments_or_faq(text)
    combined_lines: list[str] = []
    if clean_text:
        combined_lines.extend(ln.strip() for ln in clean_text.splitlines() if ln.strip())
    if html_text:
        for m_alt in re.finditer(r'(?:alt|title)=["\']([^"\']{3,60})["\']', html_text, re.I):
            val = html_lib.unescape(m_alt.group(1)).strip()
            if val:
                combined_lines.append(val)
        stripped = re.sub(r"<(script|style|svg)[^>]*>.*?</\1>", "\n", html_text, flags=re.I | re.S)
        stripped = html_lib.unescape(re.sub(r"<[^>]+>", "\n", stripped))
        stripped = _truncate_before_comments_or_faq(stripped)
        combined_lines.extend(ln.strip() for ln in stripped.splitlines() if ln.strip())

    if not combined_lines:
        return None

    skill_bar: list[str] = []
    alloc_order: list[str] = []
    alloc_map: dict[str, dict[str, Any]] = {}
    last_upserted_skill: str | None = None

    def _upsert(name: str, cluster: str, kind: str, pts: int, max_pts: int, upgrade: str | None = None) -> None:
        nonlocal last_upserted_skill
        k = name.lower()
        last_upserted_skill = k
        if k not in alloc_map:
            alloc_map[k] = {
                "name": name,
                "cluster": cluster,
                "points": pts,
                "max_points": max(max_pts, pts),
                "kind": kind,
                "upgrades": [],
            }
            alloc_order.append(k)
        else:
            alloc_map[k]["points"] = max(alloc_map[k]["points"], pts)
            alloc_map[k]["max_points"] = max(alloc_map[k]["max_points"], alloc_map[k]["points"])
        if upgrade and upgrade not in alloc_map[k]["upgrades"]:
            alloc_map[k]["upgrades"].append(upgrade)

    for line in combined_lines:
        if len(line) > 90:
            last_upserted_skill = None
            continue

        # Multi-line rank badge immediately following a skill card line (e.g. "5/5", "12 / 15", "Rank 5")
        if last_upserted_skill and last_upserted_skill in alloc_map:
            m_standalone_rank = re.match(r"^(?:\(?(\d{1,2})\s*/\s*(\d{1,2})\)?|(?:rank|ranks|pts|points)\s*[:\-]?\s*(\d{1,2}))$", line, re.I)
            if m_standalone_rank:
                if m_standalone_rank.group(1) and m_standalone_rank.group(2):
                    pts_b = int(m_standalone_rank.group(1))
                    max_b = int(m_standalone_rank.group(2))
                else:
                    pts_b = int(m_standalone_rank.group(3))
                    max_b = alloc_map[last_upserted_skill]["max_points"]
                if 1 <= pts_b <= 15 and 1 <= max_b <= 15 and pts_b <= max_b:
                    alloc_map[last_upserted_skill]["points"] = max(alloc_map[last_upserted_skill]["points"], pts_b)
                    alloc_map[last_upserted_skill]["max_points"] = max(alloc_map[last_upserted_skill]["max_points"], max_b)
                last_upserted_skill = None
                continue

        # Pattern 1: "Skill Name (3/5)" or "Skill Name 12/15"
        m_rank = re.match(r"^(?:\d+[\.\)]\s*)?([A-Za-z][A-Za-z' \-]{2,45}?)\s*\(?(\d+)\s*/\s*(\d+)\)?$", line)
        if m_rank:
            cand = m_rank.group(1).strip()
            pts = int(m_rank.group(2))
            mpts = int(m_rank.group(3))
            if 1 <= pts <= 15 and 1 <= mpts <= 15:
                nk = _norm_key(cand)
                if nk in catalog.spec_by_norm:
                    last_upserted_skill = None
                    continue
                if nk in catalog.active_by_norm:
                    info = catalog.active_by_norm[nk]
                    _upsert(info["name"], info["cluster"], "active", pts, max(mpts, pts))
                    if info["name"] not in skill_bar and len(skill_bar) < 6:
                        skill_bar.append(info["name"])
                    continue
                if nk in catalog.passive_by_norm:
                    info = catalog.passive_by_norm[nk]
                    _upsert(info["name"], info["cluster"], info["kind"], pts, mpts)
                    continue
                if nk in catalog.mod_to_parent:
                    p_name, mod_name = catalog.mod_to_parent[nk]
                    p_info = catalog.active_by_norm.get(_norm_key(p_name), {})
                    p_cluster = p_info.get("cluster", "Core")
                    up_lbl = f"{mod_name} ({pts}/{mpts})" if pts > 1 else mod_name
                    _upsert(p_name, p_cluster, "active", 1, p_info.get("max_points", 5), upgrade=up_lbl)
                    continue

        # Pattern 2: Season 12 / LoH Mobalytics format "Blazing Scream: Orbital Scream"
        m_colon = re.match(r"^([A-Za-z][A-Za-z' \-]{2,35})\s*:\s*([A-Za-z][A-Za-z' \-]{2,40})$", line)
        if m_colon:
            left = m_colon.group(1).strip()
            right = m_colon.group(2).strip()
            lk = _norm_key(left)
            if lk in catalog.active_by_norm:
                info = catalog.active_by_norm[lk]
                _upsert(info["name"], info["cluster"], "active", 1, info.get("max_points", 5), upgrade=right)
                if info["name"] not in skill_bar and len(skill_bar) < 6:
                    skill_bar.append(info["name"])
                continue

        # Pattern 3: Exact bare skill name matching canonical catalog
        nk = _norm_key(line)
        if nk in catalog.spec_by_norm:
            last_upserted_skill = None
            continue
        if nk in catalog.active_by_norm:
            info = catalog.active_by_norm[nk]
            _upsert(info["name"], info["cluster"], "active", 1, info.get("max_points", 5))
            if info["name"] not in skill_bar and len(skill_bar) < 6:
                skill_bar.append(info["name"])
        elif nk in catalog.passive_by_norm and line.lower() not in _DRUID_SPIRIT_BOONS:
            info = catalog.passive_by_norm[nk]
            _upsert(info["name"], info["cluster"], info["kind"], 1, info.get("max_points", 3))
        elif nk in catalog.mod_to_parent:
            p_name, mod_name = catalog.mod_to_parent[nk]
            p_info = catalog.active_by_norm.get(_norm_key(p_name), {})
            p_cluster = p_info.get("cluster", "Core")
            _upsert(p_name, p_cluster, "active", 1, p_info.get("max_points", 5), upgrade=mod_name)
        else:
            last_upserted_skill = None

    # Prune accidental 0-upgrade non-skillbar active skills mentioned only once in prose when we already have a full 6-skill bar
    if len(skill_bar) >= 6:
        bar_low = {s.lower() for s in skill_bar[:6]}
        alloc_order = [
            k
            for k in alloc_order
            if (
                alloc_map[k]["kind"] != "active"
                or k in bar_low
                or alloc_map[k]["points"] > 1
                or bool(alloc_map[k]["upgrades"])
            )
        ]

    allocations = [alloc_map[k] for k in alloc_order]
    if not skill_bar and not allocations:
        return None
    out: dict[str, Any] = {}
    if skill_bar:
        out["skill_bar"] = skill_bar[:6]
    if allocations:
        out["allocations"] = allocations
    return out


def extract_paragon_from_text_or_html(
    text: str = "",
    html_text: str = "",
    class_name: str = "",
) -> dict[str, Any] | None:
    """Best-effort Paragon Board + Glyph extractor from visible text or rendered HTML using the D4 catalog."""
    catalog = _load_d4_catalog(class_name)
    if not catalog.boards_by_norm:
        return None

    # Focus on the Paragon section of text if a Paragon header exists
    src = text or ""
    if not src and html_text:
        cleaned = re.sub(r"<(script|style|svg)[^>]*>.*?</\1>", "\n", html_text, flags=re.I | re.S)
        src = html_lib.unescape(re.sub(r"<[^>]+>", "\n", cleaned))
    if not src:
        return None

    m_par = re.search(r"\bparagon(?:\s+boards?)?\b", src, re.I)
    if not m_par:
        return None
    section = src[m_par.start() : m_par.start() + 14000]
    lines = [ln.strip() for ln in section.splitlines() if ln.strip()]

    boards_out: list[dict[str, Any]] = []
    seen_boards: set[str] = set()
    glyph_prio: list[str] = []

    # Build unique board display names to scan for
    unique_boards: dict[str, dict[str, Any]] = {}
    for bmeta in catalog.boards_by_norm.values():
        bn = str(bmeta.get("name") or "")
        if bn and bn.lower() not in unique_boards:
            unique_boards[bn.lower()] = bmeta

    current_board: dict[str, Any] | None = None
    for line in lines:
        if len(line) > 85:
            continue
        nk = _norm_key(line)
        # Check exact or "Board 1: Thunderstruck" match
        clean_line = re.sub(r"^(?:board\s*\d+\s*[:\-–]\s*|\d+[\.\)]\s*)", "", line, flags=re.I).strip()
        cnk = _norm_key(clean_line)

        bmeta = catalog.boards_by_norm.get(cnk) or catalog.boards_by_norm.get(nk)
        if bmeta:
            bname = str(bmeta.get("name") or clean_line)
            if bname.lower() not in seen_boards:
                seen_boards.add(bname.lower())
                bdict: dict[str, Any] = {
                    "index": len(boards_out) + 1,
                    "board_id": str(bmeta.get("board_id") or slugify_affix(bname)),
                    "name": bname,
                    "rotation": 0,
                    "glyph_target_level": 46,
                    "allocated_indices": [],
                }
                if bmeta.get("legendary_name"):
                    bdict["legendary_node"] = str(bmeta["legendary_name"])
                if bmeta.get("socket") is not None:
                    bdict["socket_index"] = int(bmeta["socket"])
                if bmeta.get("legendary_idx") is not None:
                    bdict["legendary_index"] = int(bmeta["legendary_idx"])
                if bmeta.get("rares"):
                    bdict["rare_indices"] = sorted(int(k) for k in bmeta["rares"])
                if bmeta.get("gates"):
                    bdict["gate_indices"] = [int(g) for g in bmeta["gates"]]
                boards_out.append(bdict)
                current_board = bdict
            continue

        # Check Glyph line right after a board ("Glyph: Spirit" or bare "Fulminate")
        glyph_cand = re.sub(r"^(?:glyph\s*[:\-–]\s*)", "", line, flags=re.I).strip()
        gnk = _norm_key(glyph_cand)
        if gnk in catalog.glyphs_by_norm:
            gname = catalog.glyphs_by_norm[gnk]
            if gname not in glyph_prio:
                glyph_prio.append(gname)
            if current_board is not None and not current_board.get("glyph"):
                current_board["glyph"] = gname

    if not boards_out:
        return None
    return {
        "boards": boards_out,
        "glyph_priority": glyph_prio,
        "notes": "Tip: Update and use the 1-Click Bookmarklet on Mobalytics to also capture exact 21x21 Paragon node coordinates.",
    }


def parse_mobalytics_state(
    state: dict[str, Any],
    url: str = "",
    override_name: str | None = None,
    active_variant_id: str = "",
    html_text: str = "",
    fallback_text: str = "",
) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Parse a Mobalytics Diablo IV `window.__PRELOADED_STATE__` dict into our BuildProfile YAML dict."""
    warnings: list[str] = []
    if not isinstance(state, dict) or not state:
        return None, warnings, "Empty Mobalytics state payload."

    mstate = _read_mobalytics_state(state)
    if not mstate.build_data or not mstate.variants:
        return None, warnings, "Could not locate Mobalytics buildVariants inside preloaded state."

    class_name = _detect_class_name(mstate, url, fallback_text)
    catalog = _load_d4_catalog(class_name)

    chosen_vid, variant = _select_active_variant(mstate, url, active_variant_id=active_variant_id)
    if variant is None:
        return None, warnings, "No active build variant found in Mobalytics build."

    base_name = _as_text(mstate.build_data.get("name")) or override_name or "Mobalytics Imported Build"
    variant_label = (
        mstate.variant_titles.get(chosen_vid)
        or _as_text(variant.get("name"))
        or _extract_dom_variant_label(html_text, chosen_vid)
    )
    if override_name and override_name.strip():
        build_name = override_name.strip()
    elif variant_label and variant_label.lower() not in base_name.lower():
        build_name = f"{base_name} ({variant_label})"
    else:
        build_name = base_name

    out_slots, talisman, generic_skill_bar, generic_spec_choices, generic_merc = _parse_gear_and_generic_slots(
        variant=variant,
        class_name=class_name,
        catalog=catalog,
        slug_meta=mstate.slug_meta,
        warnings=warnings,
    )

    skills_dict = _extract_mobalytics_skills(
        variant=variant,
        mstate=mstate,
        chosen_vid=chosen_vid,
        class_name=class_name,
        catalog=catalog,
        generic_skill_bar=generic_skill_bar,
        html_text=html_text,
        fallback_text=fallback_text,
    )

    paragon_dict = _extract_mobalytics_paragon(
        variant=variant,
        mstate=mstate,
        chosen_vid=chosen_vid,
        class_name=class_name,
        catalog=catalog,
        html_text=html_text,
        fallback_text=fallback_text,
    )

    spec_dict = _extract_mobalytics_specialization(
        variant=variant,
        mstate=mstate,
        class_name=class_name,
        generic_choices=generic_spec_choices,
        fallback_text=fallback_text,
    )

    merc_dict = _extract_mobalytics_mercenary(
        variant=variant,
        mstate=mstate,
        catalog=catalog,
        generic_merc=generic_merc,
    )

    if not out_slots and not skills_dict and not paragon_dict:
        return None, warnings, "Mobalytics build variant contained no gear, skills, or paragon data."

    is_leveling = bool(re.search(r"\b(?:leveling|1\s*-\s*60|1\s*-\s*70|starter)\b", f"{url} {build_name}", re.I))
    build_id = slugify_affix(f"{class_name}_{build_name}")[:48] or "mobalytics_build"

    result: dict[str, Any] = {
        "schema_version": "1.2",
        "id": build_id,
        "name": build_name,
        "class": class_name,
        "description": f"Imported from Mobalytics: {url}" if url else "Imported from Mobalytics.",
        "min_item_power": 0 if is_leveling else 750,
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
                "label": "Starter (Early Torment 1)",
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
        result["skills"] = skills_dict
    if paragon_dict:
        result["paragon"] = paragon_dict
    if spec_dict:
        result["specialization"] = spec_dict
    if merc_dict:
        result["mercenary"] = merc_dict
    if talisman:
        result["talisman"] = talisman

    return result, warnings, None


def state_matches_url_slug(state: dict[str, Any], url: str) -> bool:
    """Guard against stale `window.__PRELOADED_STATE__` left over after client-side SPA navigation on Mobalytics."""
    if not isinstance(state, dict) or not url:
        return True
    m = re.search(r"/builds/([^/?#]+)", url, re.I)
    if not m:
        return True
    url_slug = m.group(1).strip().lower()
    if not url_slug:
        return True

    found_slugs: set[str] = set()
    for node in _iter_dicts(state):
        for doc_key in ("userGeneratedDocumentBySlug", "userGeneratedDocumentBySlugifiedName"):
            if doc_key in node:
                outer = _as_dict(_as_dict(node[doc_key]).get("data"))
                for sk in ("slug", "slugifiedName"):
                    sv = _as_text(outer.get(sk)).lower()
                    if sv:
                        found_slugs.add(sv)
    if not found_slugs:
        return True
    return any(url_slug == s or url_slug in s or s in url_slug for s in found_slugs)


def enrich_build_dict_from_mobalytics_dom_or_text(
    data: dict[str, Any],
    text: str = "",
    html_text: str = "",
) -> dict[str, Any]:
    """Backfill missing skills, paragon boards, and class specialization on a text-parsed Mobalytics build."""
    class_name = str(data.get("class") or "Barbarian")
    if not data.get("skills"):
        sk = extract_skills_from_text_or_html(text=text, html_text=html_text, class_name=class_name)
        if sk:
            data["skills"] = sk
    if not data.get("paragon"):
        par = extract_paragon_from_text_or_html(text=text, html_text=html_text, class_name=class_name)
        if par:
            data["paragon"] = par
    if not data.get("specialization") and text:
        clean_fb = _truncate_before_comments_or_faq(text)
        if class_name.lower() == "druid":
            low_txt = clean_fb.lower()
            choices: list[dict[str, Any]] = []
            for boon_low, animal in _DRUID_SPIRIT_BOONS.items():
                if re.search(rf"\b{re.escape(boon_low)}\b", low_txt):
                    choices.append({"slot": animal, "name": _slug_to_title(boon_low), "is_bonded": False})
            if choices:
                data["specialization"] = {
                    "system_name": _CLASS_SPEC_SYSTEM_NAME["druid"],
                    "choices": choices,
                }
        else:
            cat = _load_d4_catalog(class_name)
            norm_fb = _norm_key(clean_fb)
            seen_sp: set[str] = set()
            sp_choices: list[dict[str, Any]] = []
            for spec_nk, (slot_lbl, disp_name) in cat.spec_by_norm.items():
                if disp_name.lower() not in seen_sp and re.search(rf"\b{re.escape(spec_nk)}\b", norm_fb):
                    seen_sp.add(disp_name.lower())
                    sp_choices.append({"slot": slot_lbl, "name": disp_name, "is_bonded": False})
            if sp_choices:
                data["specialization"] = {
                    "system_name": _CLASS_SPEC_SYSTEM_NAME.get(class_name.lower(), f"{class_name} Specialization"),
                    "choices": sp_choices,
                }
    return data


def parse_mobalytics_html(
    html_text: str,
    url: str = "",
    override_name: str | None = None,
    active_variant_id: str = "",
    fallback_text: str = "",
) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """Parse a Mobalytics Diablo IV HTML page (saved Ctrl+S or browser bookmarklet DOM) into our BuildProfile dict."""
    state = extract_mobalytics_preloaded_state(html_text)
    if state is None:
        return None, [], "No Mobalytics __PRELOADED_STATE__ found in HTML."
    return parse_mobalytics_state(
        state=state,
        url=url,
        override_name=override_name,
        active_variant_id=active_variant_id,
        html_text=html_text,
        fallback_text=fallback_text,
    )
