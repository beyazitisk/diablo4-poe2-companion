from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from d4companion.data import (
    DlcConfig,
    adapt_drop_source_for_dlc,
    lookup_aspect_source,
    lookup_dlc_unique,
    lookup_slot_farm_tip,
    lookup_unique_source,
)
from d4companion.i18n import action_label, slot_label
from d4companion.state import GearLedger

from .evaluator import EvaluationResult, evaluate_item
from .schema import BuildProfile

SlotHealth = Literal["STRONG", "NEEDS_WORK", "WEAK", "NOT_SCANNED"]


@dataclass
class FarmTarget:
    slot: str
    kind: Literal["unique", "aspect"]
    name: str
    source: str


@dataclass
class SlotAuditEntry:
    slot: str
    health: SlotHealth
    equipped_name: str | None = None
    scanned_age: str | None = None
    matched_count: int = 0
    total_affixes: int = 0
    target_matches_needed: int = 2
    verdict: str | None = None
    summary: str = ""
    crafting_alerts: list[str] = field(default_factory=list)
    evaluation: EvaluationResult | None = None


@dataclass
class CharacterAuditReport:
    build_id: str
    build_name: str
    stage: str | None
    scanned_slots: int
    total_slots: int
    slot_entries: list[SlotAuditEntry] = field(default_factory=list)
    farm_targets: list[FarmTarget] = field(default_factory=list)
    best_obol_slot: str | None = None
    best_obol_reason: str = ""
    crafting_alerts: list[str] = field(default_factory=list)

    def format_text(self) -> str:
        stage_txt = f" [{self.stage}]" if self.stage else ""
        lines = [
            f"=== Build Audit: {self.build_name}{stage_txt} ===",
            f"Scanned Equipped Slots: {self.scanned_slots}/{self.total_slots}",
        ]
        if self.best_obol_slot:
            lines.append(f"Best Obol Gambling Slot Right Now: {self.best_obol_slot.replace('_', ' ').title()}")
            lines.append(f"  -> {self.best_obol_reason}")

        if self.farm_targets:
            lines.append("\nMissing Uniques & Aspects (Where to Farm):")
            for ft in self.farm_targets:
                lines.append(f"  * [{ft.slot}] {ft.name} ({ft.kind}) -> {ft.source}")

        if self.crafting_alerts:
            lines.append("\nUnfinished Crafting Actions:")
            for alert in self.crafting_alerts:
                lines.append(f"  * {alert}")

        lines.append("\nSlot-by-Slot Status:")
        for e in self.slot_entries:
            label = e.slot.replace("_", " ").title()
            if e.health == "NOT_SCANNED":
                lines.append(f"  - {label:18s} [NOT SCANNED] Hover your equipped {label} and press F2.")
            else:
                lines.append(f"  - {label:18s} [{e.health:10s}] {e.equipped_name} — {e.summary}")
        return "\n".join(lines)


def audit_character(
    build: BuildProfile,
    ledger: GearLedger,
    owns_dlc: bool = False,
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
    character: str = "Default",
) -> CharacterAuditReport:
    """Audit all saved equipped gear in GearLedger against a BuildProfile."""
    eff_dlc = dlc_config if dlc_config is not None else DlcConfig.from_bool(owns_dlc)
    equipped_map = ledger.get_all_equipped(build.id, character=character)
    slot_entries: list[SlotAuditEntry] = []
    farm_targets: list[FarmTarget] = []
    all_crafting_alerts: list[str] = []

    weakest_gamble_candidate: tuple[float, str, str] | None = None  # (score, slot, reason)

    def _resolve_unique_src(uname: str, explicit_src: str | None) -> str:
        u_adv = lookup_dlc_unique(uname, eff_dlc, lang=lang)
        if u_adv is not None and not u_adv.is_owned:
            return (
                f"[DLC Gerekli] Alternatif: {u_adv.alternative}"
                if lang == "tr"
                else f"[Requires DLC] Base-Game Alt: {u_adv.alternative}"
            )
        return adapt_drop_source_for_dlc(lookup_unique_source(uname, explicit_src), eff_dlc, lang=lang)

    def _expand_display_slots(slot_name: str) -> list[str]:
        """Expand twin equipment slots so dual-wield 1H weapons, twin Rings, and Barbarian 2H weapons all appear."""
        sl = slot_name.lower()
        cls_low = (build.class_name or "").lower()
        if sl == "ring":
            return ["ring_1", "ring_2"]
        if sl == "one_handed_weapon":
            is_dual = (
                cls_low in ("rogue", "barbarian")
                or "offhand" not in build.slots
                or "one_handed_weapon_2" in equipped_map
            )
            return ["one_handed_weapon_1", "one_handed_weapon_2"] if is_dual else ["one_handed_weapon_1"]
        if sl == "two_handed_weapon":
            if cls_low == "barbarian" or (
                "two_handed_bludgeoning" in equipped_map and "two_handed_slashing" in equipped_map
            ):
                return ["two_handed_bludgeoning", "two_handed_slashing"]
            return ["two_handed_weapon"]
        return [slot_name]

    seen_farm_keys: set[tuple[str, str, str]] = set()

    def _add_farm_target(slot_k: str, kind: Literal["unique", "aspect"], name: str, source: str) -> None:
        fkey = (slot_k, kind, name.lower())
        if fkey not in seen_farm_keys:
            seen_farm_keys.add(fkey)
            farm_targets.append(FarmTarget(slot=slot_k, kind=kind, name=name, source=source))

    for slot_name, rules in build.slots.items():
        display_slots = _expand_display_slots(slot_name)
        for idx_sub, disp_slot in enumerate(display_slots):
            rec = equipped_map.get(disp_slot)
            if rec is None and idx_sub == 0:
                # Backwards compatibility: check canonical slot key if stored without _1 suffix
                rec = equipped_map.get(slot_name)
                if rec is None and len(display_slots) == 1 and slot_name == "two_handed_weapon":
                    rec = equipped_map.get("two_handed_bludgeoning") or equipped_map.get("two_handed_slashing")

            if rec is None:
                # Slot hasn't been scanned yet — still surface target uniques/aspects to farm
                for u in rules.preferred_uniques:
                    _add_farm_target(slot_name, "unique", u.name, _resolve_unique_src(u.name, u.source))
                slot_entries.append(
                    SlotAuditEntry(
                        slot=disp_slot,
                        health="NOT_SCANNED",
                        target_matches_needed=rules.min_matches_keep,
                        summary="Henüz taranmadı." if lang == "tr" else "Not scanned yet.",
                    )
                )
                continue

            item = rec.item
            ev = evaluate_item(item, build, dlc_config=eff_dlc, lang=lang)
            matched_n = len(ev.matched_affixes)
            total_n = len(item.affixes)
            needed = rules.min_matches_keep

            if ev.verdict == "KEEP" and (ev.unique_match or matched_n >= needed):
                health: SlotHealth = "STRONG"
            elif ev.verdict == "ENCHANT" or matched_n == max(1, needed - 1):
                health = "NEEDS_WORK"
            else:
                health = "WEAK"

            # Missing target Unique?
            if rules.preferred_uniques and not ev.unique_match:
                for u in rules.preferred_uniques:
                    _add_farm_target(slot_name, "unique", u.name, _resolve_unique_src(u.name, u.source))

            # Missing target Aspect (on non-unique slot or when unique not equipped)?
            if not ev.unique_match and rules.preferred_aspects and not ev.aspect_match:
                a = rules.preferred_aspects[0]
                _add_farm_target(slot_name, "aspect", a.name, lookup_aspect_source(a.name, a.source))

            # Unfinished crafting alerts
            slot_alerts: list[str] = []
            for step in ev.crafting_plan[:2]:
                sl_disp = slot_label(disp_slot, lang)
                act_disp = action_label(step.action, lang)
                alert = f"{sl_disp} ({item.name}): [{act_disp}] {step.detail}"
                slot_alerts.append(alert)
                all_crafting_alerts.append(alert)

            slot_entries.append(
                SlotAuditEntry(
                    slot=disp_slot,
                    health=health,
                    equipped_name=item.name,
                    scanned_age=rec.age_label(),
                    matched_count=matched_n,
                    total_affixes=total_n,
                    target_matches_needed=needed,
                    verdict=ev.verdict,
                    summary=ev.headline,
                    crafting_alerts=slot_alerts,
                    evaluation=ev,
                )
            )

            # Score slot for Obol gambling recommendation (lower ratio = bigger upgrade opportunity!)
            if not ev.unique_match:
                ratio = matched_n / max(1.0, float(needed))
                if item.rarity in ("common", "magic"):
                    ratio -= 0.5
                tip = lookup_slot_farm_tip(slot_name, lang=lang)
                reason = (
                    f"Şu an {matched_n}/{total_n} hedef stat var ({item.name}). Öneri: {tip}."
                    if lang == "tr"
                    else f"Currently {matched_n}/{total_n} build affixes ({item.name}, {item.rarity}). Try: {tip}."
                )
                if weakest_gamble_candidate is None or ratio < weakest_gamble_candidate[0]:
                    weakest_gamble_candidate = (ratio, slot_name, reason)

    best_slot = weakest_gamble_candidate[1] if weakest_gamble_candidate else None
    best_reason = weakest_gamble_candidate[2] if weakest_gamble_candidate else (
        "Üstündeki ekipmanların üzerine gelip F2 ile taradıkça en zayıf Obol slotun otomatik hesaplanır."
        if lang == "tr"
        else "Scan your equipped gear (hover each piece and press F2) to unlock personalized Obol recommendations."
    )

    scanned_n = sum(1 for e in slot_entries if e.health != "NOT_SCANNED")
    return CharacterAuditReport(
        build_id=build.id,
        build_name=build.name,
        stage=build.stage_label,
        scanned_slots=scanned_n,
        total_slots=len(slot_entries),
        slot_entries=slot_entries,
        farm_targets=farm_targets,
        best_obol_slot=best_slot,
        best_obol_reason=best_reason,
        crafting_alerts=all_crafting_alerts,
    )
