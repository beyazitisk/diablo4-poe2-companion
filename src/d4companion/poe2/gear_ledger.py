from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from d4companion.paths import get_runtime_root
from d4companion.poe2.models import Poe2Item, Poe2Mod
from d4companion.poe2.schema import Poe2BuildProfile


def _default_poe2_ledger_path() -> Path:
    return get_runtime_root() / "poe2_gear.json"


def _item_from_dict(raw: dict[str, Any]) -> Poe2Item:
    def _mods(lst: Any) -> list[Poe2Mod]:
        out: list[Poe2Mod] = []
        for m in lst or []:
            if isinstance(m, dict):
                out.append(
                    Poe2Mod(
                        raw_text=str(m.get("raw_text") or ""),
                        canonical_key=str(m.get("canonical_key") or "other_mod"),
                        display_name=str(m.get("display_name") or ""),
                        section=str(m.get("section") or "explicit"),
                        affix_kind=m.get("affix_kind"),
                        mod_name=m.get("mod_name"),
                        tier=int(m["tier"]) if m.get("tier") is not None else None,
                        tags=[str(t) for t in (m.get("tags") or [])],
                        values=[float(v) for v in (m.get("values") or [])],
                        is_percent=bool(m.get("is_percent", False)),
                        is_fractured=bool(m.get("is_fractured", False)),
                    )
                )
        return out

    return Poe2Item(
        item_class=str(raw.get("item_class") or "Unknown"),
        slot=str(raw.get("slot") or "unknown"),
        rarity=str(raw.get("rarity") or "unknown"),
        name=str(raw.get("name") or "Unknown Item"),
        base_type=str(raw.get("base_type") or ""),
        item_level=int(raw["item_level"]) if raw.get("item_level") is not None else None,
        quality=int(raw.get("quality") or 0),
        sockets_total=int(raw.get("sockets_total") or 0),
        sockets_filled=int(raw.get("sockets_filled") or 0),
        armour=int(raw["armour"]) if raw.get("armour") is not None else None,
        evasion=int(raw["evasion"]) if raw.get("evasion") is not None else None,
        energy_shield=int(raw["energy_shield"]) if raw.get("energy_shield") is not None else None,
        block_chance=float(raw["block_chance"]) if raw.get("block_chance") is not None else None,
        spirit_base=int(raw["spirit_base"]) if raw.get("spirit_base") is not None else None,
        pdps=float(raw["pdps"]) if raw.get("pdps") is not None else None,
        edps=float(raw["edps"]) if raw.get("edps") is not None else None,
        total_dps=float(raw["total_dps"]) if raw.get("total_dps") is not None else None,
        aps=float(raw["aps"]) if raw.get("aps") is not None else None,
        crit_chance=float(raw["crit_chance"]) if raw.get("crit_chance") is not None else None,
        req_level=int(raw["req_level"]) if raw.get("req_level") is not None else None,
        req_str=int(raw["req_str"]) if raw.get("req_str") is not None else None,
        req_dex=int(raw["req_dex"]) if raw.get("req_dex") is not None else None,
        req_int=int(raw["req_int"]) if raw.get("req_int") is not None else None,
        waystone_tier=int(raw["waystone_tier"]) if raw.get("waystone_tier") is not None else None,
        waystone_drop_chance=int(raw["waystone_drop_chance"]) if raw.get("waystone_drop_chance") is not None else None,
        is_corrupted=bool(raw.get("is_corrupted", False)),
        is_mirrored=bool(raw.get("is_mirrored", False)),
        is_unidentified=bool(raw.get("is_unidentified", False)),
        has_advanced_info=bool(raw.get("has_advanced_info", False)),
        prefixes_count=int(raw["prefixes_count"]) if raw.get("prefixes_count") is not None else None,
        suffixes_count=int(raw["suffixes_count"]) if raw.get("suffixes_count") is not None else None,
        implicits=_mods(raw.get("implicits")),
        explicits=_mods(raw.get("explicits")),
        rune_mods=_mods(raw.get("rune_mods")),
        enchants=_mods(raw.get("enchants")),
        raw_text=str(raw.get("raw_text") or ""),
    )


@dataclass
class Poe2EquippedRecord:
    slot: str
    item: Poe2Item
    updated_at: float = 0.0
    character: str = "Default"


class Poe2GearLedger:
    """Persistent per-character / per-build equipped Path of Exile 2 gear tracker (`poe2_gear.json`)."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else _default_poe2_ledger_path()
        self._data: dict[str, Any] = {"version": 1, "characters": {}}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("characters"), dict):
                self._data = raw
        except Exception:
            pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def _slot_map(self, build_id: str, character: str = "Default") -> dict[str, Any]:
        ch = (character or "Default").strip() or "Default"
        chars = self._data.setdefault("characters", {})
        c_ent = chars.setdefault(ch, {})
        return c_ent.setdefault(build_id or "default", {})

    def set_equipped(
        self,
        build_id: str,
        item: Poe2Item,
        *,
        character: str = "Default",
        subslot: str | None = None,
    ) -> str:
        smap = self._slot_map(build_id, character)
        base_slot = item.slot or "unknown"
        key = subslot or base_slot
        if key == "ring":
            if "ring_1" not in smap:
                key = "ring_1"
            elif "ring_2" not in smap:
                key = "ring_2"
            else:
                # Replace the older ring entry
                t1 = float(smap["ring_1"].get("updated_at", 0.0))
                t2 = float(smap["ring_2"].get("updated_at", 0.0))
                key = "ring_1" if t1 <= t2 else "ring_2"
        smap[key] = {
            "slot": key,
            "updated_at": time.time(),
            "item": item.to_dict(),
        }
        self._save()
        return key

    def get_equipped_list(
        self,
        build_id: str,
        slot: str,
        *,
        character: str = "Default",
    ) -> list[Poe2EquippedRecord]:
        smap = self._slot_map(build_id, character)
        keys = ["ring_1", "ring_2"] if slot == "ring" else [slot]
        out: list[Poe2EquippedRecord] = []
        for k in keys:
            rec = smap.get(k)
            if isinstance(rec, dict) and isinstance(rec.get("item"), dict):
                out.append(
                    Poe2EquippedRecord(
                        slot=k,
                        item=_item_from_dict(rec["item"]),
                        updated_at=float(rec.get("updated_at") or 0.0),
                        character=character,
                    )
                )
        return out

    def list_all(self, build_id: str, *, character: str = "Default") -> list[Poe2EquippedRecord]:
        smap = self._slot_map(build_id, character)
        out: list[Poe2EquippedRecord] = []
        for k, rec in sorted(smap.items()):
            if isinstance(rec, dict) and isinstance(rec.get("item"), dict):
                out.append(
                    Poe2EquippedRecord(
                        slot=k,
                        item=_item_from_dict(rec["item"]),
                        updated_at=float(rec.get("updated_at") or 0.0),
                        character=character,
                    )
                )
        return out

    def clear_build(self, build_id: str, *, character: str = "Default") -> None:
        ch = (character or "Default").strip() or "Default"
        chars = self._data.get("characters", {})
        if ch in chars and build_id in chars[ch]:
            del chars[ch][build_id]
            self._save()

    def characters(self) -> list[str]:
        names = sorted(self._data.get("characters", {}).keys())
        return names or ["Default"]

    def aggregate_gear_totals(self, build_id: str, *, character: str = "Default") -> dict[str, float]:
        """Sum elemental/chaos resistances, Spirit & attributes across recorded equipped PoE 2 items."""
        fire = cold = light = chaos = spirit = str_v = dex_v = int_v = 0.0
        for rec in self.list_all(build_id, character=character):
            it = rec.item
            if it.spirit_base:
                spirit += float(it.spirit_base)
            for m in it.all_combat_mods:
                val = m.values[0] if m.values else 0.0
                k = m.canonical_key
                if k == "fire_resistance":
                    fire += val
                elif k == "cold_resistance":
                    cold += val
                elif k == "lightning_resistance":
                    light += val
                elif k == "all_elemental_resistances":
                    fire += val
                    cold += val
                    light += val
                elif k == "chaos_resistance":
                    chaos += val
                elif k == "spirit":
                    spirit += val
                elif k == "strength":
                    str_v += val
                elif k == "dexterity":
                    dex_v += val
                elif k == "intelligence":
                    int_v += val
                elif k == "all_attributes":
                    str_v += val
                    dex_v += val
                    int_v += val
        return {
            "fire_res": round(fire, 1),
            "cold_res": round(cold, 1),
            "lightning_res": round(light, 1),
            "chaos_res": round(chaos, 1),
            "spirit_gear": round(spirit, 1),
            "str_gear": round(str_v, 1),
            "dex_gear": round(dex_v, 1),
            "int_gear": round(int_v, 1),
        }


@dataclass
class Poe2UpgradeComparison:
    status: str  # UPGRADE | SIDEGRADE | DOWNGRADE
    equipped_name: str
    score_delta: float = 0.0
    dps_delta: float = 0.0
    res_delta: float = 0.0
    summary: str = ""


def _score_item_for_compare(item: Poe2Item, build: Poe2BuildProfile | None) -> float:
    score = 0.0
    slot_target = build.slots.get(item.slot) if build else None
    prio_map = {mp.key: mp for mp in (slot_target.mods if slot_target else [])}
    if item.rarity == "unique" and slot_target:
        for pu in slot_target.preferred_uniques:
            if pu.lower() in item.name.lower() or item.name.lower() in pu.lower():
                score += 90.0
                break
    for mod in item.explicits + item.implicits:
        mp = prio_map.get(mod.canonical_key)
        if mp is None and mod.canonical_key in ("fire_resistance", "cold_resistance", "lightning_resistance", "all_elemental_resistances"):
            mp = prio_map.get("all_elemental_resistances") or prio_map.get("elemental_resistances")
        if mp is not None:
            score += 30.0 if mp.priority == "core" else (20.0 if mp.priority == "high" else 10.0)
            if mod.tier is not None and mod.tier <= 2:
                score += 6.0
    if item.total_dps:
        score += min(60.0, item.total_dps / 10.0)
    score += min(25.0, (item.total_elemental_res + item.chaos_res * 1.5) / 6.0)
    if item.energy_shield:
        score += min(20.0, item.energy_shield / 25.0)
    return round(score, 1)


def compare_poe2_items(
    candidate: Poe2Item,
    equipped: Poe2Item,
    build: Poe2BuildProfile | None = None,
    *,
    lang: str = "en",
) -> Poe2UpgradeComparison:
    """Compare a candidate PoE 2 item against the currently equipped item in the same slot."""
    c_score = _score_item_for_compare(candidate, build)
    e_score = _score_item_for_compare(equipped, build)
    s_delta = round(c_score - e_score, 1)
    dps_delta = round((candidate.total_dps or 0.0) - (equipped.total_dps or 0.0), 1)
    res_delta = round(
        (candidate.total_elemental_res + candidate.chaos_res)
        - (equipped.total_elemental_res + equipped.chaos_res),
        1,
    )

    if s_delta >= 8.0 or (dps_delta >= 40.0 and s_delta >= -5.0):
        status = "UPGRADE"
    elif s_delta <= -8.0 or (dps_delta <= -40.0 and s_delta <= 5.0):
        status = "DOWNGRADE"
    else:
        status = "SIDEGRADE"

    deltas: list[str] = []
    if abs(dps_delta) >= 5.0:
        deltas.append(f"{dps_delta:+.0f} DPS")
    if abs(res_delta) >= 5.0:
        deltas.append(f"{res_delta:+.0f}% {'Direnç' if lang == 'tr' else 'Res'}")
    if (candidate.item_level or 0) != (equipped.item_level or 0) and candidate.item_level and equipped.item_level:
        ilvl_d = candidate.item_level - equipped.item_level
        if abs(ilvl_d) >= 3:
            deltas.append(f"{ilvl_d:+d} iLvl")
    delta_txt = " • ".join(deltas) if deltas else (f"Skor {s_delta:+.0f}" if lang == "tr" else f"Score {s_delta:+.0f}")
    vs_lbl = "Takılıya göre" if lang == "tr" else "vs Equipped"
    summary = f"{vs_lbl} ({equipped.name}): {delta_txt}"
    return Poe2UpgradeComparison(
        status=status,
        equipped_name=equipped.name,
        score_delta=s_delta,
        dps_delta=dps_delta,
        res_delta=res_delta,
        summary=summary,
    )


@dataclass
class Poe2AuditReport:
    build_name: str
    equipped_count: int
    total_slots: int
    findings: list[str] = field(default_factory=list)


def audit_poe2_character(
    build: Poe2BuildProfile | None,
    ledger: Poe2GearLedger,
    *,
    character: str = "Default",
    lang: str = "en",
) -> Poe2AuditReport:
    """Audit equipped PoE 2 items in Poe2GearLedger against the active Poe2BuildProfile."""
    if build is None:
        return Poe2AuditReport(build_name="—", equipped_count=0, total_slots=0, findings=[])

    records = ledger.list_all(build.id, character=character)
    rec_by_slot: dict[str, list[Poe2EquippedRecord]] = {}
    for r in records:
        base_s = "ring" if r.slot.startswith("ring_") else r.slot
        rec_by_slot.setdefault(base_s, []).append(r)

    findings: list[str] = []
    for sname, target in build.slots.items():
        eq_list = rec_by_slot.get(sname, [])
        if not eq_list:
            if target.preferred_uniques:
                u_txt = ", ".join(target.preferred_uniques)
                findings.append(
                    f"[{sname.upper()}] Kayıtlı değil — Hedef Unique: {u_txt}"
                    if lang == "tr"
                    else f"[{sname.upper()}] Not recorded — Target Unique: {u_txt}"
                )
            continue
        for rec in eq_list:
            it = rec.item
            if target.preferred_uniques and it.rarity != "unique":
                findings.append(
                    f"[{rec.slot.upper()}] {it.name} → Hedef Unique aranıyor: {', '.join(target.preferred_uniques)}"
                    if lang == "tr"
                    else f"[{rec.slot.upper()}] {it.name} → Missing target Unique: {', '.join(target.preferred_uniques)}"
                )
            if sname == "amulet" and not it.enchants and build.anoint_notable:
                findings.append(
                    f"[AMULET] {it.name} → Anoint eksik! '{build.anoint_notable}' bas."
                    if lang == "tr"
                    else f"[AMULET] {it.name} → Missing Anoint! Instill '{build.anoint_notable}'."
                )
            max_socks = 2 if sname in ("body_armour", "weapon") else (1 if sname in ("helmet", "gloves", "boots", "shield", "focus", "sceptre") else 0)
            if max_socks > 0 and it.sockets_total < max_socks and not it.is_corrupted:
                findings.append(
                    f"[{rec.slot.upper()}] {it.name} → Soket eksik ({it.sockets_total}/{max_socks}) — Artificer's Orb kullan."
                    if lang == "tr"
                    else f"[{rec.slot.upper()}] {it.name} → Missing socket ({it.sockets_total}/{max_socks}) — use Artificer's Orb."
                )
            if it.quality < 20 and sname in ("helmet", "body_armour", "gloves", "boots", "shield", "weapon", "sceptre", "focus") and not it.is_corrupted:
                findings.append(
                    f"[{rec.slot.upper()}] {it.name} → Kalite +{it.quality}%/20%."
                    if lang == "tr"
                    else f"[{rec.slot.upper()}] {it.name} → Quality +{it.quality}%/20%."
                )

    if not findings:
        findings.append(
            "Kayıtlı PoE 2 ekipmanlarında eksik Anoint, soket veya kalite bulunmadı!"
            if (lang == "tr" and records)
            else (
                "No missing Anoints, sockets, or quality found on recorded PoE 2 gear!"
                if records
                else (
                    "Henüz takılı PoE 2 eşyası kaydedilmedi — Craft sayfasından 'Takılı Olarak Kaydet' butonunu kullan."
                    if lang == "tr"
                    else "No equipped PoE 2 items recorded yet — use 'Mark Equipped' on the Crafting & Tester page."
                )
            )
        )

    return Poe2AuditReport(
        build_name=build.name,
        equipped_count=len(records),
        total_slots=len(build.slots),
        findings=findings,
    )
