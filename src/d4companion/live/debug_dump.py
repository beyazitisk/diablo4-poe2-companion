from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from d4companion.live.capture import CaptureFrame
from d4companion.pipeline import ScanResult

DEFAULT_MAX_DEBUG_BUNDLES = 60


def classify_scan_problem(res: ScanResult | None, error: str | None = None) -> str | None:
    """Return a short problem tag if a scan failed detection, OCR, or parsing; None if healthy."""
    if error:
        return "exception"
    if res is None:
        return "empty_result"
    if not res.found or not res.items:
        return "no_tooltip"
    for idx, it in enumerate(res.items):
        ev = res.evaluations[idx] if idx < len(res.evaluations) else None
        if it.slot == "unknown":
            return "unknown_slot"
        if it.rarity == "unknown" and it.slot not in ("gem", "nightmare_sigil", "talisman", "seal", "charm"):
            return "unknown_rarity"
        if not it.name or len(it.name.strip()) < 2:
            return "missing_name"
        if it.slot not in ("gem", "nightmare_sigil", "talisman", "seal", "charm") and not it.affixes:
            return "no_affixes"
        if ev is not None and ev.verdict == "UNKNOWN":
            return "unknown_verdict"
    return None


def _draw_annotated_screen(
    image_bgr: np.ndarray,
    cursor_pos: tuple[int, int] | None,
    res: ScanResult | None,
    tag: str,
) -> np.ndarray:
    """Draw cursor crosshair + detected tooltip boxes + summary label on a copy of the screenshot."""
    vis = image_bgr.copy()
    h, w = vis.shape[:2]

    if res is not None and res.detection is not None:
        for i, tt in enumerate(res.detection.tooltips):
            b = tt.box
            col = (0, 215, 255) if i == 0 else (255, 180, 60)
            cv2.rectangle(vis, (b.x1, b.y1), (b.x2, b.y2), col, 2)
            lbl = f"#{i} {tt.rarity_hint} eq={tt.is_equipped} ({b.width}x{b.height})"
            ty = max(22, b.y1 - 8)
            cv2.putText(vis, lbl, (max(4, b.x1), ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(vis, lbl, (max(4, b.x1), ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 1, cv2.LINE_AA)

    if cursor_pos is not None:
        cx, cy = int(cursor_pos[0]), int(cursor_pos[1])
        if 0 <= cx < w and 0 <= cy < h:
            cv2.drawMarker(vis, (cx, cy), (60, 255, 80), cv2.MARKER_CROSS, 28, 2, cv2.LINE_AA)
            cv2.circle(vis, (cx, cy), 6, (60, 255, 80), 2, cv2.LINE_AA)

    banner = f"SanctumForge OCR Debug | tag={tag} | res={w}x{h} | cursor={cursor_pos}"
    cv2.rectangle(vis, (0, 0), (min(w, 920), 30), (16, 14, 13), -1)
    cv2.putText(vis, banner, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (230, 215, 190), 1, cv2.LINE_AA)
    return vis


def prune_debug_dir(debug_dir: Path, max_bundles: int = DEFAULT_MAX_DEBUG_BUNDLES) -> int:
    """Keep at most `max_bundles` newest diagnostic bundles (by *_diag.json mtime) to prevent disk bloat."""
    if not debug_dir.exists() or max_bundles <= 0:
        return 0
    diag_files = sorted(debug_dir.glob("*_diag.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old_diag in diag_files[max_bundles:]:
        prefix = old_diag.name[: -len("_diag.json")]
        for f in debug_dir.glob(f"{prefix}_*"):
            try:
                f.unlink(missing_ok=True)
                removed += 1
            except Exception:
                pass
    return removed


def count_debug_bundles(debug_dir: Path) -> tuple[int, int]:
    """Return (diag_bundle_count, total_file_count) inside debug_dir."""
    if not debug_dir.exists():
        return 0, 0
    diags = list(debug_dir.glob("*_diag.json"))
    all_files = [p for p in debug_dir.iterdir() if p.is_file()]
    return len(diags), len(all_files)


def clear_debug_dir(debug_dir: Path) -> int:
    """Delete all saved debug screenshots and JSON files in debug_dir."""
    if not debug_dir.exists():
        return 0
    deleted = 0
    for f in debug_dir.iterdir():
        if f.is_file():
            try:
                f.unlink(missing_ok=True)
                deleted += 1
            except Exception:
                pass
    return deleted


def save_scan_debug_bundle(
    debug_dir: Path,
    frame: CaptureFrame,
    res: ScanResult | None,
    *,
    is_triage: bool = False,
    problem_tag: str | None = None,
    error: str | None = None,
    build_id: str | None = None,
    stage: str | None = None,
    max_bundles: int = DEFAULT_MAX_DEBUG_BUNDLES,
) -> Path | None:
    """Save a complete OCR & parsing diagnostic bundle:
    - `<prefix>_screen.png` (raw captured screen)
    - `<prefix>_annotated.png` (screen with detected bounding boxes + cursor crosshair)
    - `<prefix>_crop0.png` ... (exact tooltip crops passed to OCR)
    - `<prefix>_diag.json` (detection boxes, raw OCR lines, parsed items, evaluations, error)
    """
    try:
        debug_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        tag = problem_tag or ("triage_ok" if is_triage else "ok")
        prefix = f"{ts}_{tag}"

        screen_path = debug_dir / f"{prefix}_screen.png"
        cv2.imwrite(str(screen_path), frame.image_bgr)

        annotated = _draw_annotated_screen(frame.image_bgr, frame.cursor_pos, res, tag)
        annotated_path = debug_dir / f"{prefix}_annotated.png"
        cv2.imwrite(str(annotated_path), annotated)

        crop_files: list[str] = []
        det_boxes: list[dict[str, Any]] = []
        if res is not None and res.detection is not None:
            for idx, tt in enumerate(res.detection.tooltips):
                crop_name = f"{prefix}_crop{idx}.png"
                cv2.imwrite(str(debug_dir / crop_name), tt.crop)
                crop_files.append(crop_name)
                det_boxes.append(
                    {
                        "index": idx,
                        "bbox": [tt.box.x1, tt.box.y1, tt.box.x2, tt.box.y2],
                        "width": tt.box.width,
                        "height": tt.box.height,
                        "rarity_hint": tt.rarity_hint,
                        "is_equipped": tt.is_equipped,
                    }
                )

        h, w = frame.image_bgr.shape[:2]
        payload: dict[str, Any] = {
            "timestamp": ts,
            "tag": tag,
            "is_problem": problem_tag is not None,
            "is_triage": is_triage,
            "build_id": build_id,
            "stage": stage,
            "resolution": [int(w), int(h)],
            "monitor_origin": [int(frame.monitor_left), int(frame.monitor_top)],
            "cursor_pos": list(frame.cursor_pos) if frame.cursor_pos is not None else None,
            "capture_ms": frame.elapsed_ms,
            "ocr_engine": res.ocr_engine if res is not None else None,
            "total_ms": res.total_ms if res is not None else None,
            "found": res.found if res is not None else False,
            "detection_failure_reason": (
                res.detection.failure_reason if (res is not None and res.detection is not None) else None
            ),
            "scan_error": error or (res.error if res is not None else None),
            "files": {
                "screen": screen_path.name,
                "annotated": annotated_path.name,
                "crops": crop_files,
            },
            "detected_tooltips": det_boxes,
            "parsed_items": [it.to_dict() for it in (res.items if res is not None else [])],
            "evaluations": [ev.to_dict() for ev in (res.evaluations if res is not None else [])],
        }
        diag_path = debug_dir / f"{prefix}_diag.json"
        diag_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        prune_debug_dir(debug_dir, max_bundles=max_bundles)
        return diag_path
    except Exception:
        return None
