from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from d4companion.builds import BuildProfile, EvaluationResult, evaluate_item
from d4companion.detection import DetectMode, DetectionResult, detect_tooltips
from d4companion.models import Item
from d4companion.ocr import OcrBackend, create_ocr_backend
from d4companion.parsing import parse_tooltip


@dataclass
class ScanResult:
    found: bool
    items: list[Item] = field(default_factory=list)
    evaluations: list[EvaluationResult] = field(default_factory=list)
    detection: DetectionResult | None = None
    ocr_engine: str = ""
    total_ms: float = 0.0
    error: str | None = None

    @property
    def primary(self) -> Item | None:
        return self.items[0] if self.items else None

    @property
    def primary_evaluation(self) -> EvaluationResult | None:
        return self.evaluations[0] if self.evaluations else None


class TooltipScanner:
    """End-to-end Diablo IV tooltip scanner: Detect -> OCR -> Parse -> (optional) Evaluate."""

    def __init__(
        self,
        engine: str = "winrt",
        backend: OcrBackend | None = None,
        build: BuildProfile | None = None,
        **backend_kwargs,
    ) -> None:
        self.backend = backend if backend is not None else create_ocr_backend(engine, **backend_kwargs)
        self.build = build

    def scan_image(
        self,
        image_bgr: np.ndarray | None,
        mode: DetectMode = "auto",
        cursor_pos: tuple[int, int] | None = None,
        max_tooltips: int = 2,
        build: BuildProfile | None = None,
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
        items: list[Item] = []
        evaluations: list[EvaluationResult] = []
        for tt in det.tooltips:
            ocr_res = self.backend.recognize(tt.crop)
            item = parse_tooltip(
                ocr_res,
                crop_bgr=tt.crop,
                rarity_hint=tt.rarity_hint,
                is_equipped_hint=tt.is_equipped,
            )
            items.append(item)
            if active_build is not None:
                evaluations.append(evaluate_item(item, active_build))

        return ScanResult(
            found=True,
            items=items,
            evaluations=evaluations,
            detection=det,
            ocr_engine=self.backend.name,
            total_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    def scan_file(
        self,
        image_path: str | Path,
        mode: DetectMode = "auto",
        cursor_pos: tuple[int, int] | None = None,
        max_tooltips: int = 2,
        build: BuildProfile | None = None,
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
            img, mode=mode, cursor_pos=cursor_pos, max_tooltips=max_tooltips, build=build
        )
