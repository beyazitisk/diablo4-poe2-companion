from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from d4companion.models import (
    SCHEMA_VERSION,
    Affix,
    Aspect,
    Item,
    ItemStat,
    NumericRange,
    SocketEntry,
)

from d4companion.paths import get_runtime_root

_DEFAULT_LEDGER_PATH = get_runtime_root() / "character_gear.json"

_SINGLE_ELEMENT_RESISTS = {
    "fire_resistance": "Fire Resistance",
    "cold_resistance": "Cold Resistance",
    "lightning_resistance": "Lightning Resistance",
    "poison_resistance": "Poison Resistance",
    "shadow_resistance": "Shadow Resistance",
}


def item_from_dict(data: dict[str, Any]) -> Item:
    """Reconstruct an Item dataclass from its JSON dictionary."""
    stats = [
        ItemStat(
            kind=s["kind"],
            raw_text=s.get("raw_text", ""),
            value=s.get("value"),
            range=NumericRange(**s["range"]) if s.get("range") else None,
            comparison_delta=s.get("comparison_delta"),
            comparison_unit=s.get("comparison_unit"),
        )
        for s in data.get("stats", [])
    ]
    affixes = [
        Affix(
            canonical_name=a["canonical_name"],
            display_name=a.get("display_name", a["canonical_name"]),
            raw_text=a.get("raw_text", ""),
            value=a.get("value"),
            is_percent=bool(a.get("is_percent", False)),
            is_multiplicative=bool(a.get("is_multiplicative", False)),
            roll_range=NumericRange(**a["roll_range"]) if a.get("roll_range") else None,
            is_greater_affix=bool(a.get("is_greater_affix", False)),
            is_tempered=bool(a.get("is_tempered", False)),
            is_enchanted=bool(a.get("is_enchanted", False)),
            match_score=float(a.get("match_score", 0.0)),
            slot_scope=a.get("slot_scope"),
        )
        for a in data.get("affixes", [])
    ]
    raw_asp = data.get("aspect")
    aspect = (
        Aspect(
            text=raw_asp.get("text", ""),
            is_imprinted=bool(raw_asp.get("is_imprinted", False)),
            is_unique_power=bool(raw_asp.get("is_unique_power", False)),
            values=list(raw_asp.get("values", [])),
            matched_name=raw_asp.get("matched_name"),
        )
        if raw_asp
        else None
    )
    sockets = [
        SocketEntry(
            display_name=sk.get("display_name", ""),
            raw_text=sk.get("raw_text", ""),
            canonical_name=sk.get("canonical_name"),
            value=sk.get("value"),
            is_percent=bool(sk.get("is_percent", False)),
            is_multiplicative=bool(sk.get("is_multiplicative", False)),
        )
        for sk in data.get("sockets", [])
    ]
    return Item(
        name=data["name"],
        rarity=data.get("rarity", "unknown"),
        slot=data.get("slot", "unknown"),
        item_type=data.get("item_type", ""),
        schema_version=data.get("schema_version", SCHEMA_VERSION),
        is_ancestral=bool(data.get("is_ancestral", False)),
        is_sacred=bool(data.get("is_sacred", False)),
        is_equipped=bool(data.get("is_equipped", False)),
        item_power=data.get("item_power"),
        item_power_bonus=data.get("item_power_bonus"),
        quality=data.get("quality"),
        quality_max=data.get("quality_max"),
        upgrades_current=data.get("upgrades_current"),
        upgrades_max=data.get("upgrades_max"),
        required_level=data.get("required_level"),
        tempers_current=data.get("tempers_current"),
        tempers_max=data.get("tempers_max"),
        stats=stats,
        affixes=affixes,
        aspect=aspect,
        sockets=sockets,
        parse_warnings=list(data.get("parse_warnings", [])),
        raw_ocr_lines=list(data.get("raw_ocr_lines", [])),
    )


@dataclass
class EquippedSlotRecord:
    slot: str
    scanned_at: str
    item: Item

    def age_label(self) -> str:
        try:
            dt = datetime.fromisoformat(self.scanned_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delta = datetime.now(timezone.utc) - dt
            secs = max(0, int(delta.total_seconds()))
            if secs < 60:
                return "scanned just now"
            if secs < 3600:
                return f"scanned {secs // 60}m ago"
            if secs < 86400:
                return f"scanned {secs // 3600}h ago"
            return f"scanned {secs // 86400}d ago"
        except Exception:
            return "scanned earlier"


class GearLedger:
    """Persists scanned EQUIPPED items per build so new drops compare against your actual gear."""

    def __init__(self, path: str | Path = _DEFAULT_LEDGER_PATH) -> None:
        self.path = Path(path)
        self._data: dict[str, dict[str, dict[str, Any]]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._data = {}
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = raw.get("builds", {}) if "builds" in raw else raw
            else:
                self._data = {}
        except Exception:
            self._data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": "1.0",
            "builds": self._data,
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def record_equipped(self, build_id: str, item: Item) -> bool:
        """Save an equipped gear item into the ledger for its slot."""
        if not item.slot or item.slot in ("gem", "unknown"):
            return False
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        build_bucket = self._data.setdefault(build_id or "default", {})
        build_bucket[item.slot] = {
            "slot": item.slot,
            "scanned_at": now_iso,
            "item": item.to_dict(),
        }
        self.save()
        return True

    def record_if_equipped(self, build_id: str, item: Item) -> bool:
        if not item.is_equipped:
            return False
        return self.record_equipped(build_id, item)

    def get_equipped(self, build_id: str, slot: str) -> EquippedSlotRecord | None:
        bucket = self._data.get(build_id or "default", {})
        rec = bucket.get(slot.lower())
        if not rec or "item" not in rec:
            return None
        try:
            return EquippedSlotRecord(
                slot=rec["slot"],
                scanned_at=rec.get("scanned_at", ""),
                item=item_from_dict(rec["item"]),
            )
        except Exception:
            return None

    def get_all_equipped(self, build_id: str) -> dict[str, EquippedSlotRecord]:
        bucket = self._data.get(build_id or "default", {})
        out: dict[str, EquippedSlotRecord] = {}
        for slot, rec in bucket.items():
            if "item" not in rec:
                continue
            try:
                out[slot] = EquippedSlotRecord(
                    slot=slot,
                    scanned_at=rec.get("scanned_at", ""),
                    item=item_from_dict(rec["item"]),
                )
            except Exception:
                continue
        return out

    def find_duplicate_resistance_notes(self, build_id: str, candidate: Item) -> list[str]:
        """Warn if a candidate carries a single-element resistance already stacked on other equipped slots."""
        equipped_map = self.get_all_equipped(build_id)
        if not equipped_map:
            return []
        notes: list[str] = []
        cand_resists = {
            a.canonical_name
            for a in candidate.affixes
            if a.canonical_name in _SINGLE_ELEMENT_RESISTS
        }
        for res_key in sorted(cand_resists):
            other_slots = [
                sl
                for sl, rec in equipped_map.items()
                if sl != candidate.slot
                and any(a.canonical_name == res_key for a in rec.item.affixes)
            ]
            if len(other_slots) >= 2:
                label = _SINGLE_ELEMENT_RESISTS[res_key]
                slots_txt = ", ".join(s.replace("_", " ").title() for s in sorted(other_slots))
                notes.append(
                    f"You already stack {label} on {slots_txt} — consider rerolling it if capped (70%)."
                )
        return notes

    def clear_build(self, build_id: str) -> None:
        if build_id in self._data:
            del self._data[build_id]
            self.save()

    def clear_all(self) -> None:
        self._data = {}
        self.save()
