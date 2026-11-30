from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import mss
import numpy as np

from .win32_window import get_cursor_pos, get_foreground_window


@dataclass
class CaptureFrame:
    image_bgr: np.ndarray
    monitor_left: int
    monitor_top: int
    cursor_pos: tuple[int, int] | None  # Relative to captured image top-left
    elapsed_ms: float


def capture_screen(
    target_foreground: bool = True,
    debug_dir: str | Path | None = None,
) -> CaptureFrame:
    """Capture the monitor containing the foreground window (or cursor/primary monitor)."""
    t0 = time.perf_counter()
    cursor_abs = get_cursor_pos()
    fg = get_foreground_window() if target_foreground else None

    with mss.MSS() as sct:
        # monitors[0] is virtual desktop; monitors[1:] are physical displays
        monitors = sct.monitors[1:] or [sct.monitors[0]]
        chosen = monitors[0]

        # Pick monitor containing foreground window center or cursor
        ref_pt: tuple[int, int] | None = None
        if fg is not None and fg.width > 200 and fg.height > 200:
            ref_pt = (fg.left + fg.width // 2, fg.top + fg.height // 2)
        elif cursor_abs is not None:
            ref_pt = cursor_abs

        if ref_pt is not None:
            rx, ry = ref_pt
            for mon in monitors:
                if (
                    mon["left"] <= rx < mon["left"] + mon["width"]
                    and mon["top"] <= ry < mon["top"] + mon["height"]
                ):
                    chosen = mon
                    break

        shot = sct.grab(chosen)
        # mss returns BGRA bytes
        bgra = np.asarray(shot)
        bgr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2BGR)

    cursor_rel: tuple[int, int] | None = None
    if cursor_abs is not None:
        cx = cursor_abs[0] - int(chosen["left"])
        cy = cursor_abs[1] - int(chosen["top"])
        if 0 <= cx < bgr.shape[1] and 0 <= cy < bgr.shape[0]:
            cursor_rel = (cx, cy)

    if debug_dir is not None:
        out_dir = Path(debug_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        cv2.imwrite(str(out_dir / f"capture_{ts}.png"), bgr)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return CaptureFrame(
        image_bgr=bgr,
        monitor_left=int(chosen["left"]),
        monitor_top=int(chosen["top"]),
        cursor_pos=cursor_rel,
        elapsed_ms=elapsed_ms,
    )
