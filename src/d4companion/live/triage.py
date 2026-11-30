from __future__ import annotations

import hashlib
import sys
import threading
import time
from typing import Callable

import cv2
import numpy as np

from .win32_window import get_cursor_pos, is_diablo_foreground


def compute_crop_fingerprint(crop_bgr: np.ndarray) -> str:
    """Fast perceptual-ish hash of a tooltip crop to avoid rescanning the same hovered item."""
    small = cv2.resize(crop_bgr, (32, 48), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    quantized = (gray // 16).astype(np.uint8)
    return hashlib.blake2b(quantized.tobytes(), digest_size=8).hexdigest()


def play_triage_chime(verdict: str) -> None:
    """Play a gentle, unobtrusive Windows chime ONLY on positive hits (silent on SALVAGE/IGNORE)."""
    if sys.platform != "win32":
        return
    if verdict not in ("KEEP", "ENCHANT", "ASPECT"):
        return

    def _beep() -> None:
        try:
            import winsound

            if verdict == "KEEP":
                winsound.Beep(880, 70)
                winsound.Beep(1175, 90)
            elif verdict == "ENCHANT":
                winsound.Beep(740, 80)
            elif verdict == "ASPECT":
                winsound.Beep(660, 75)
        except Exception:
            pass

    threading.Thread(target=_beep, name="triage-chime", daemon=True).start()


class HoverIdleWatcher:
    """Opt-in cursor-idle watcher for Fast Town Triage mode.

    Triggers `on_idle_hover()` once after the cursor remains stationary (within `move_tolerance_px`)
    for `idle_ms` milliseconds, then waits until the cursor moves again before re-arming.
    """

    def __init__(
        self,
        on_idle_hover: Callable[[], None],
        idle_ms: int = 420,
        poll_ms: int = 80,
        move_tolerance_px: int = 8,
        diablo_only: bool = True,
    ) -> None:
        self.on_idle_hover = on_idle_hover
        self.idle_ms = idle_ms
        self.poll_ms = poll_ms
        self.move_tolerance_px = move_tolerance_px
        self.diablo_only = diablo_only

        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_pos: tuple[int, int] | None = None
        self._still_since: float = 0.0
        self._fired_for_pos: bool = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop_evt.clear()
        self._last_pos = get_cursor_pos()
        self._still_since = time.monotonic()
        self._fired_for_pos = True  # Require one mouse movement before first auto-trigger
        self._thread = threading.Thread(target=self._loop, name="hover-idle-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def _loop(self) -> None:
        while not self._stop_evt.wait(self.poll_ms / 1000.0):
            if self.diablo_only and not is_diablo_foreground():
                self._fired_for_pos = True
                continue
            pos = get_cursor_pos()
            if pos is None:
                continue
            now = time.monotonic()
            if self._last_pos is None:
                self._last_pos = pos
                self._still_since = now
                self._fired_for_pos = False
                continue

            dx = abs(pos[0] - self._last_pos[0])
            dy = abs(pos[1] - self._last_pos[1])
            if dx > self.move_tolerance_px or dy > self.move_tolerance_px:
                self._last_pos = pos
                self._still_since = now
                self._fired_for_pos = False
                continue

            if not self._fired_for_pos and (now - self._still_since) * 1000.0 >= self.idle_ms:
                self._fired_for_pos = True
                try:
                    self.on_idle_hover()
                except Exception:
                    pass
