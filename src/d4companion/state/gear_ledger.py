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

from d4companion.i18n import slot_label
from d4companion.paths import get_runtime_root

_DEFAULT_LEDGER_PATH = get_runtime_root() / "character_gear.json"

_TWIN_SUBSLOTS: dict[str, tuple[str, str]] = {
    "ring": ("ring_1", "ring_2"),
    "one_handed_weapon": ("one_handed_weapon_1", "one_handed_weapon_2"),
    "two_handed_weapon": ("two_handed_bludgeoning", "two_handed_slashing"),
}

_SUBSLOT_TO_CANONICAL: dict[str, str] = {
    sub: canon for canon, subs in _TWIN_SUBSLOTS.items() for sub in subs
}


def canonical_slot_key(storage_slot: str) -> str:
    return _SUBSLOT_TO_CANONICAL.get(storage_slot.lower(), storage_slot.lower())


def resolve_storage_slot(
    item: Item,
    existing_bucket: dict[str, Any],
    cursor_pos: tuple[int, int] | None = None,
) -> str:
    """Resolve storage sub-slot for twin equipment (Ring 1/2, 1H Weapon 1/2, 2H Bludgeoning/Slashing).

    When `cursor_pos` is supplied (live screen scans), uses physical slot icon proximity
    (horizontal separation for Left/Right 1H weapons; vertical separation for Ring 1/Ring 2)
    so dual-wielding never overwrites the other hand even for same-named items.
    """
    slot = item.slot.lower()
    if slot == "two_handed_weapon":
        itype = (item.item_type or "").lower()
        if "mace" in itype or "bludgeon" in itype:
            return "two_handed_bludgeoning"
        if any(k in itype for k in ("sword", "axe", "polearm", "slash", "glaive")):
            return "two_handed_slashing"
        return "two_handed_weapon"

    if slot in ("ring", "one_handed_weapon"):
        s1, s2 = _TWIN_SUBSLOTS[slot]
        r1 = existing_bucket.get(s1)
        r2 = existing_bucket.get(s2)

        def _rec_pos(rec: dict[str, Any] | None) -> tuple[int, int] | None:
            if not isinstance(rec, dict):
                return None
            cp = rec.get("cursor_pos")
            if isinstance(cp, (list, tuple)) and len(cp) == 2:
                try:
                    return (int(cp[0]), int(cp[1]))
                except (TypeError, ValueError):
                    return None
            return None

        if cursor_pos is not None:
            cx, cy = int(cursor_pos[0]), int(cursor_pos[1])
            p1 = _rec_pos(r1)
            p2 = _rec_pos(r2)
            # 1H weapons sit side-by-side (separated horizontally ~60-80px); Rings stack vertically (~100-120px)
            sep_thresh = 35 if slot == "one_handed_weapon" else 45

            def _axis_dist(p: tuple[int, int]) -> int:
                return abs(cx - p[0]) if slot == "one_handed_weapon" else abs(cy - p[1])

            if p1 is not None and p2 is not None:
                return s1 if _axis_dist(p1) <= _axis_dist(p2) else s2
            if p1 is not None and r2 is None:
                return s1 if _axis_dist(p1) < sep_thresh else s2
            if p2 is not None and r1 is None:
                return s2 if _axis_dist(p2) < sep_thresh else s1

        name_up = item.name.upper()
        if r1 is None or (isinstance(r1.get("item"), dict) and str(r1["item"].get("name", "")).upper() == name_up):
            return s1
        if r2 is None or (isinstance(r2.get("item"), dict) and str(r2["item"].get("name", "")).upper() == name_up):
            return s2
        # Both occupied by different names -> replace the older scanned slot
        t1 = str(r1.get("scanned_at", ""))
        t2 = str(r2.get("scanned_at", ""))
        return s1 if t1 <= t2 else s2

    return slot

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

    def age_label(self, lang: str = "en") -> str:
        try:
            dt = datetime.fromisoformat(self.scanned_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            delta = datetime.now(timezone.utc) - dt
            secs = max(0, int(delta.total_seconds()))
            if lang == "tr":
                if secs < 60:
                    return "az önce tarandı"
                if secs < 3600:
                    return f"{secs // 60} dk önce"
                if secs < 86400:
                    return f"{secs // 3600} sa önce"
                return f"{secs // 86400} gün önce"
            if secs < 60:
                return "scanned just now"
            if secs < 3600:
                return f"scanned {secs // 60}m ago"
            if secs < 86400:
                return f"scanned {secs // 3600}h ago"
            return f"scanned {secs // 86400}d ago"
        except Exception:
            return "daha önce tarandı" if lang == "tr" else "scanned earlier"


class GearLedger:
    """Persists scanned EQUIPPED items per character & build (supporting twin slots like Ring 1/2 & 2H weapons)."""

    def __init__(self, path: str | Path = _DEFAULT_LEDGER_PATH) -> None:
        self.path = Path(path)
        self._data: dict[str, dict[str, dict[str, Any]]] = {}
        self.load()

    @staticmethod
    def _bucket_key(build_id: str, character: str = "Default") -> str:
        bid = build_id or "default"
        ch = (character or "Default").strip()
        if not ch or ch == "Default":
            return bid
        return f"{ch}::{bid}"

    def list_characters(self) -> list[str]:
        chars = {"Default"}
        for key in self._data:
            if "::" in key:
                chars.add(key.split("::", 1)[0])
        return sorted(chars, key=lambda c: (0 if c == "Default" else 1, c.lower()))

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
            "schema_version": "1.1",
            "builds": self._data,
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def record_equipped(
        self,
        build_id: str,
        item: Item,
        character: str = "Default",
        sub_slot: str | None = None,
        cursor_pos: tuple[int, int] | None = None,
    ) -> bool:
        """Save an equipped gear item into the ledger for its slot (supports twin slots & characters)."""
        if not item.slot or item.slot in ("gem", "unknown"):
            return False
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        bkey = self._bucket_key(build_id, character)
        build_bucket = self._data.setdefault(bkey, {})
        storage_key = sub_slot or resolve_storage_slot(item, build_bucket, cursor_pos=cursor_pos)
        entry: dict[str, Any] = {
            "slot": storage_key,
            "canonical_slot": item.slot,
            "scanned_at": now_iso,
            "item": item.to_dict(),
        }
        if cursor_pos is not None:
            entry["cursor_pos"] = [int(cursor_pos[0]), int(cursor_pos[1])]
        build_bucket[storage_key] = entry

        # Keep physical ordering canonical when both twin slots have recorded cursor positions:
        # 1H Weapon 1 = Left/Main Hand (smaller X), 1H Weapon 2 = Right/Dual Hand (larger X)
        # Ring 1 = Upper Ring (smaller Y), Ring 2 = Lower Ring (larger Y)
        slot_low = item.slot.lower()
        if sub_slot is None and slot_low in ("one_handed_weapon", "ring"):
            s1, s2 = _TWIN_SUBSLOTS[slot_low]
            e1, e2 = build_bucket.get(s1), build_bucket.get(s2)
            if isinstance(e1, dict) and isinstance(e2, dict):
                p1, p2 = e1.get("cursor_pos"), e2.get("cursor_pos")
                if isinstance(p1, list) and isinstance(p2, list) and len(p1) == 2 and len(p2) == 2:
                    axis = 0 if slot_low == "one_handed_weapon" else 1
                    if int(p1[axis]) > int(p2[axis]):
                        e1["slot"], e2["slot"] = s2, s1
                        build_bucket[s1], build_bucket[s2] = e2, e1

        self.save()
        return True

    def record_if_equipped(
        self,
        build_id: str,
        item: Item,
        character: str = "Default",
        cursor_pos: tuple[int, int] | None = None,
    ) -> bool:
        if not item.is_equipped:
            return False
        return self.record_equipped(build_id, item, character=character, cursor_pos=cursor_pos)

    def get_equipped_list(
        self,
        build_id: str,
        slot: str,
        character: str = "Default",
    ) -> list[EquippedSlotRecord]:
        """Return all equipped records matching a canonical slot (e.g. both Ring 1 & Ring 2)."""
        bucket = self._data.get(self._bucket_key(build_id, character), {})
        sl = slot.lower()
        candidate_keys = [sl] + list(_TWIN_SUBSLOTS.get(sl, ()))
        out: list[EquippedSlotRecord] = []
        seen: set[str] = set()
        for k in candidate_keys:
            if k in seen:
                continue
            seen.add(k)
            rec = bucket.get(k)
            if not rec or "item" not in rec:
                continue
            try:
                out.append(
                    EquippedSlotRecord(
                        slot=rec.get("slot", k),
                        scanned_at=rec.get("scanned_at", ""),
                        item=item_from_dict(rec["item"]),
                    )
                )
            except Exception:
                continue
        return out

    def get_equipped(
        self,
        build_id: str,
        slot: str,
        character: str = "Default",
    ) -> EquippedSlotRecord | None:
        recs = self.get_equipped_list(build_id, slot, character=character)
        return recs[0] if recs else None

    def get_all_equipped(
        self,
        build_id: str,
        character: str = "Default",
    ) -> dict[str, EquippedSlotRecord]:
        bucket = self._data.get(self._bucket_key(build_id, character), {})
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

    def find_duplicate_resistance_notes(
        self,
        build_id: str,
        candidate: Item,
        character: str = "Default",
        lang: str = "en",
    ) -> list[str]:
        """Warn if a candidate carries a single-element resistance already stacked on other equipped slots."""
        equipped_map = self.get_all_equipped(build_id, character=character)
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
                if canonical_slot_key(sl) != candidate.slot
                and any(a.canonical_name == res_key for a in rec.item.affixes)
            ]
            if len(other_slots) >= 2:
                label = _SINGLE_ELEMENT_RESISTS[res_key]
                slots_txt = ", ".join(slot_label(canonical_slot_key(s), lang) for s in sorted(other_slots))
                if lang == "tr":
                    notes.append(
                        f"{slots_txt} slotlarında zaten {label} biriktirmişsin — %70 sınırındaysan bunu Enchant ile değiştir."
                    )
                else:
                    notes.append(
                        f"You already stack {label} on {slots_txt} — consider rerolling it if capped (70%)."
                    )
        return notes

    def clear_build(self, build_id: str, character: str = "Default") -> None:
        bkey = self._bucket_key(build_id, character)
        if bkey in self._data:
            del self._data[bkey]
            self.save()

    def clear_all(self) -> None:
        self._data = {}
        self.save()
