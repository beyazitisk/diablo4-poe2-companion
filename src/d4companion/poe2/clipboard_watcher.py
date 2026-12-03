from __future__ import annotations

"""100% Read-Only Passive Clipboard Watcher for Path of Exile 2.

NEVER sends synthetic keypresses (Ctrl+C, Ctrl+Alt+C, or anything else).
Listens passively via QClipboard.dataChanged (when user presses PoE 2's built-in Ctrl+C / Ctrl+Alt+C)
and triggers evaluation only when clipboard text matches Path of Exile 2's native Item Class format.
"""

import hashlib
import time
from typing import Callable

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication

from d4companion.live.win32_window import is_poe2_foreground
from d4companion.poe2.clipboard_parser import is_poe2_clipboard_text


class Poe2ClipboardWatcher(QObject):
    """Passively monitors OS clipboard changes for PoE 2 Ctrl+C / Ctrl+Alt+C item text."""

    def __init__(
        self,
        on_poe2_clipboard: Callable[[str], None],
        poe2_only: bool = True,
        enabled: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.on_poe2_clipboard = on_poe2_clipboard
        self.poe2_only = poe2_only
        self.enabled = enabled
        self._last_hash: str | None = None
        self._last_ts: float = 0.0
        self._connected = False

    def start(self) -> None:
        if self._connected:
            return
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.dataChanged.connect(self._on_clipboard_changed)
            self._connected = True

    def stop(self) -> None:
        if not self._connected:
            return
        cb = QGuiApplication.clipboard()
        if cb is not None:
            try:
                cb.dataChanged.disconnect(self._on_clipboard_changed)
            except Exception:
                pass
        self._connected = False

    def _on_clipboard_changed(self) -> None:
        if not self.enabled:
            return
        if self.poe2_only and not is_poe2_foreground():
            return
        cb = QGuiApplication.clipboard()
        if cb is None:
            return
        txt = (cb.text() or "").strip()
        if not is_poe2_clipboard_text(txt):
            return
        digest = hashlib.sha1(txt.encode("utf-8", errors="ignore")).hexdigest()
        now = time.monotonic()
        # Allow re-scanning same item after 1.5s, debounce instant duplicate clipboard signals
        if digest == self._last_hash and (now - self._last_ts) < 1.5:
            return
        self._last_hash = digest
        self._last_ts = now
        self.on_poe2_clipboard(txt)
