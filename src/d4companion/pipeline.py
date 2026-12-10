from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from d4companion.builds import (
    BuildProfile,
    EvaluationResult,
    LootStrictness,
    UpgradeComparison,
    compare_items,
    evaluate_item,
)
from d4companion.data import DlcConfig
from d4companion.detection import DetectMode, DetectionResult, detect_tooltips
from d4companion.models import Item
from d4companion.ocr import OcrBackend, create_ocr_backend
from d4companion.parsing import parse_tooltip
from d4companion.state import CodexTracker, GearLedger


@dataclass
class ScanResult:
    found: bool
    items: list[Item] = field(default_factory=list)
    evaluations: list[EvaluationResult] = field(default_factory=list)
    detection: DetectionResult | None = None
    ocr_engine: str = ""
    total_ms: float = 0.0
    error: str | None = None
    is_compare_view: bool = False
    comparison: UpgradeComparison | None = None
    equipped_recorded: bool = False

    @property
    def primary(self) -> Item | None:
        return self.items[0] if self.items else None

    @property
    def primary_evaluation(self) -> EvaluationResult | None:
        return self.evaluations[0] if self.evaluations else None


class TooltipScanner:
    """End-to-end Diablo IV tooltip scanner: Detect -> OCR -> Parse -> Evaluate (+ GearLedger & Compare View)."""

    def __init__(
        self,
        engine: str = "winrt",
        backend: OcrBackend | None = None,
        build: BuildProfile | None = None,
        stage: str | None = None,
        ledger: GearLedger | None = None,
        codex_tracker: CodexTracker | None = None,
        character: str = "Default",
        owns_dlc: bool = False,
        dlc_config: DlcConfig | None = None,
        lang: str = "en",
        ocr_lang: str = "en",
        strictness: LootStrictness = "balanced",
        **backend_kwargs,
    ) -> None:
        self.ocr_lang = "tr" if (ocr_lang or "").strip().lower() == "tr" else "en"
        if backend is None and engine.strip().lower() == "winrt" and self.ocr_lang == "tr":
            backend_kwargs.setdefault("preferred_language", "tr-TR")
        self.backend = backend if backend is not None else create_ocr_backend(engine, **backend_kwargs)
        self.build = build.with_stage(stage) if (build is not None and stage) else build
        self.ledger = ledger
        self.codex_tracker = codex_tracker
        self.character = character
        self.dlc_config = dlc_config if dlc_config is not None else DlcConfig.from_bool(owns_dlc)
        self.owns_dlc = self.dlc_config.any_dlc
        self.lang = lang
        self.strictness: LootStrictness = strictness

    def scan_image(
        self,
        image_bgr: np.ndarray | None,
        mode: DetectMode = "auto",
        cursor_pos: tuple[int, int] | None = None,
        max_tooltips: int = 2,
        build: BuildProfile | None = None,
        stage: str | None = None,
        ledger: GearLedger | None = None,
        codex_tracker: CodexTracker | None = None,
        character: str | None = None,
        owns_dlc: bool | None = None,
        dlc_config: DlcConfig | None = None,
        lang: str | None = None,
        ocr_lang: str | None = None,
        other_builds: list[BuildProfile] | None = None,
        strictness: LootStrictness | None = None,
    ) -> ScanResult:
        t0 = time.perf_counter()
        det = detect_tooltips(
            image_bgr, mode=mode, cursor_pos=cursor_pos, max_tooltips=max_tooltips
        )
        if not det.found:
            return ScanResult(
                found=False,
                detection=det,
                ocr_engine=self.backend.name,
                total_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error=det.failure_reason or "No tooltip detected.",
            )

        active_build = build if build is not None else self.build
        if active_build is not None and stage:
            active_build = active_build.with_stage(stage)
        active_ledger = ledger if ledger is not None else self.ledger
        active_codex = codex_tracker if codex_tracker is not None else self.codex_tracker
        active_char = character if character is not None else self.character
        effective_dlc = (
            dlc_config
            if dlc_config is not None
            else (DlcConfig.from_bool(owns_dlc) if owns_dlc is not None else self.dlc_config)
        )
        effective_lang = lang if lang is not None else self.lang
        effective_ocr_lang = (
            ("tr" if ocr_lang.strip().lower() == "tr" else "en")
            if ocr_lang is not None
            else self.ocr_lang
        )
        effective_strictness: LootStrictness = (
            strictness if strictness is not None else self.strictness
        )

        items: list[Item] = []
        for tt in det.tooltips:
            ocr_res = self.backend.recognize(tt.crop)
            item = parse_tooltip(
                ocr_res,
                crop_bgr=tt.crop,
                rarity_hint=tt.rarity_hint,
                is_equipped_hint=tt.is_equipped,
                ocr_lang=effective_ocr_lang,
            )
            items.append(item)

        equipped_recorded = False
        if active_ledger is not None:
            build_key = active_build.id if active_build is not None else "default"
            # Pass cursor_pos only on single-tooltip scans so Shift-Compare (2 tooltips) never mis-tags coordinates
            eq_cursor = cursor_pos if len(items) == 1 else None
            for it in items:
                if active_ledger.record_if_equipped(
                    build_key, it, character=active_char, cursor_pos=eq_cursor
                ):
                    equipped_recorded = True

        evaluations: list[EvaluationResult] = []
        is_compare_view = len(items) == 2
        comparison: UpgradeComparison | None = None

        if active_build is not None:
            if is_compare_view:
                # Identify equipped vs candidate in Shift-Compare view
                eq_item: Item | None = None
                cand_item: Item | None = None
                if items[0].is_equipped and not items[1].is_equipped:
                    eq_item, cand_item = items[0], items[1]
                elif items[1].is_equipped and not items[0].is_equipped:
                    eq_item, cand_item = items[1], items[0]

                if eq_item is not None and cand_item is not None:
                    comparison = compare_items(
                        candidate=cand_item,
                        equipped=eq_item,
                        build=active_build,
                        equipped_scanned_at="canlı kıyas" if effective_lang == "tr" else "live compare",
                        lang=effective_lang,
                    )

                for it in items:
                    if cand_item is not None and it is cand_item and eq_item is not None:
                        dup_notes = (
                            active_ledger.find_duplicate_resistance_notes(
                                active_build.id, it, character=active_char, lang=effective_lang
                            )
                            if active_ledger
                            else None
                        )
                        ev = evaluate_item(
                            it,
                            active_build,
                            equipped_item=eq_item,
                            equipped_scanned_at="canlı kıyas" if effective_lang == "tr" else "live compare",
                            duplicate_resist_notes=dup_notes,
                            dlc_config=effective_dlc,
                            lang=effective_lang,
                            codex_tracker=active_codex,
                            other_builds=other_builds,
                            strictness=effective_strictness,
                        )
                    else:
                        ev = evaluate_item(
                            it,
                            active_build,
                            dlc_config=effective_dlc,
                            lang=effective_lang,
                            codex_tracker=active_codex,
                            other_builds=other_builds,
                            strictness=effective_strictness,
                        )
                    evaluations.append(ev)
            else:
                for it in items:
                    eq_ref = None
                    eq_when = None
                    dup_notes = None
                    if active_ledger is not None and not it.is_equipped:
                        eq_recs = active_ledger.get_equipped_list(
                            active_build.id, it.slot, character=active_char
                        )
                        if len(eq_recs) == 1:
                            rec = eq_recs[0]
                            eq_ref = rec.item
                            eq_when = rec.age_label(lang=effective_lang)
                        elif len(eq_recs) > 1:
                            # For twin slots (Ring 1 & Ring 2, 1H Weapon 1 & 2), compare against the weaker
                            # equipped piece (or whichever yields the stronger upgrade delta) so the player
                            # immediately sees whether a drop replaces their weaker ring/weapon!
                            status_rank = {"UPGRADE": 2, "SIDEGRADE": 1, "DOWNGRADE": 0}
                            best_rec = eq_recs[0]
                            best_key = (-1, -99999)
                            for rec in eq_recs:
                                cmp_probe = compare_items(
                                    candidate=it,
                                    equipped=rec.item,
                                    build=active_build,
                                    lang=effective_lang,
                                )
                                ip_d = (it.item_power or 0) - (rec.item.item_power or 0)
                                key = (status_rank.get(cmp_probe.status, 0), ip_d)
                                if key > best_key:
                                    best_key = key
                                    best_rec = rec
                            eq_ref = best_rec.item
                            slot_tag = best_rec.slot.replace("_", " ").title()
                            eq_when = f"{slot_tag} • {best_rec.age_label(lang=effective_lang)}"
                        dup_notes = active_ledger.find_duplicate_resistance_notes(
                            active_build.id, it, character=active_char, lang=effective_lang
                        )
                    ev = evaluate_item(
                        it,
                        active_build,
                        equipped_item=eq_ref,
                        equipped_scanned_at=eq_when,
                        duplicate_resist_notes=dup_notes,
                        dlc_config=effective_dlc,
                        lang=effective_lang,
                        codex_tracker=active_codex,
                        other_builds=other_builds,
                        strictness=effective_strictness,
                    )
                    evaluations.append(ev)
                    if ev.upgrade_comparison is not None:
                        comparison = ev.upgrade_comparison

        return ScanResult(
            found=True,
            items=items,
            evaluations=evaluations,
            detection=det,
            ocr_engine=self.backend.name,
            total_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            is_compare_view=is_compare_view,
            comparison=comparison,
            equipped_recorded=equipped_recorded,
        )

    def scan_file(
        self,
        image_path: str | Path,
        mode: DetectMode = "auto",
        cursor_pos: tuple[int, int] | None = None,
        max_tooltips: int = 2,
        build: BuildProfile | None = None,
        stage: str | None = None,
        ledger: GearLedger | None = None,
        owns_dlc: bool | None = None,
        dlc_config: DlcConfig | None = None,
        lang: str | None = None,
        ocr_lang: str | None = None,
        other_builds: list[BuildProfile] | None = None,
        strictness: LootStrictness | None = None,
    ) -> ScanResult:
        path = Path(image_path)
        if not path.exists():
            return ScanResult(
                found=False,
                ocr_engine=self.backend.name,
                error=f"Image file not found: {path}",
            )
        img = cv2.imread(str(path))
        if img is None:
            return ScanResult(
                found=False,
                ocr_engine=self.backend.name,
                error=f"Failed to decode image: {path}",
            )
        return self.scan_image(
            img,
            mode=mode,
            cursor_pos=cursor_pos,
            max_tooltips=max_tooltips,
            build=build,
            stage=stage,
            ledger=ledger,
            owns_dlc=owns_dlc,
            dlc_config=dlc_config,
            lang=lang,
            ocr_lang=ocr_lang,
            other_builds=other_builds,
            strictness=strictness,
        )
