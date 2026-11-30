from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz, process

_DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "drop_sources.yaml"


@lru_cache(maxsize=1)
def _load_catalog() -> dict[str, Any]:
    if not _DEFAULT_DATA_PATH.exists():
        return {"uniques": {}, "aspects": {}, "slot_obol_tips": {}}
    data = yaml.safe_load(_DEFAULT_DATA_PATH.read_text(encoding="utf-8")) or {}
    return {
        "uniques": data.get("uniques", {}) or {},
        "aspects": data.get("aspects", {}) or {},
        "slot_obol_tips": data.get("slot_obol_tips", {}) or {},
    }


def lookup_unique_source(name: str, explicit_source: str | None = None) -> str:
    """Return where to farm a Unique/Mythic item (uses build override first, then catalog)."""
    if explicit_source:
        return explicit_source
    uniques: dict[str, dict[str, str]] = _load_catalog()["uniques"]
    if not name or not uniques:
        return "Lair Bosses / World Drops / Purveyor of Curiosities (Obols)"

    # Exact case-insensitive match first
    low_map = {k.lower(): k for k in uniques}
    if name.lower().strip() in low_map:
        return uniques[low_map[name.lower().strip()]]["source"]

    hit = process.extractOne(name.lower().strip(), list(low_map.keys()), scorer=fuzz.WRatio)
    if hit is not None and hit[1] >= 84.0:
        return uniques[low_map[hit[0]]]["source"]

    return "Lair Bosses / World Drops / Purveyor of Curiosities (Obols)"


def lookup_aspect_source(name: str, explicit_source: str | None = None) -> str:
    """Return Dungeon / Obols / World Drop source for a Legendary Aspect."""
    if explicit_source:
        return explicit_source
    aspects: dict[str, dict[str, str]] = _load_catalog()["aspects"]
    if not name or not aspects:
        return "World Drops / Purveyor of Curiosities (Obols)"

    low_map = {k.lower(): k for k in aspects}
    if name.lower().strip() in low_map:
        return aspects[low_map[name.lower().strip()]]["source"]

    hit = process.extractOne(name.lower().strip(), list(low_map.keys()), scorer=fuzz.WRatio)
    if hit is not None and hit[1] >= 82.0:
        return aspects[low_map[hit[0]]]["source"]

    return "World Drops / Purveyor of Curiosities (Obols)"


def lookup_slot_farm_tip(slot: str) -> str:
    tips: dict[str, str] = _load_catalog()["slot_obol_tips"]
    return tips.get(slot.lower(), "Helltide Chests / Purveyor of Curiosities (Obols)")
