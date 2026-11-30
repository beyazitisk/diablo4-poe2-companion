from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from typing import Callable

# Win32 RegisterHotKey modifiers
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

_MODIFIER_MAP = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "super": MOD_WIN,
}

_SPECIAL_VK: dict[str, int] = {
    **{f"f{i}": 0x70 + (i - 1) for i in range(1, 25)},
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "insert": 0x2D,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "pause": 0x13,
    "tilde": 0xC0,
    "`": 0xC0,
}


def parse_hotkey(spec: str) -> tuple[int, int]:
    """Parse a hotkey string like 'F2', 'Alt+Q', or 'Ctrl+Shift+D' into Win32 (modifiers, vk)."""
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not parts:
        raise ValueError("Hotkey specification cannot be empty.")

    mods = MOD_NOREPEAT
    key_part = parts[-1]
    for p in parts[:-1]:
        if p not in _MODIFIER_MAP:
            raise ValueError(f"Unknown hotkey modifier '{p}' in '{spec}'.")
        mods |= _MODIFIER_MAP[p]

    if key_part in _SPECIAL_VK:
        vk = _SPECIAL_VK[key_part]
    elif len(key_part) == 1 and key_part.isalnum():
        vk = ord(key_part.upper())
    else:
        raise ValueError(f"Unsupported hotkey key '{key_part}' in '{spec}'.")

    return mods, vk


class Win32HotkeyListener:
    """Zero-CPU native Win32 RegisterHotKey listener (no admin, no keyboard hooks)."""

    def __init__(self, hotkey_spec: str, on_trigger: Callable[[], None], hotkey_id: int = 1) -> None:
        self.hotkey_spec = hotkey_spec
        self.mods, self.vk = parse_hotkey(hotkey_spec)
        self.on_trigger = on_trigger
        self.hotkey_id = hotkey_id
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._error: str | None = None

    @property
    def error(self) -> str | None:
        return self._error

    def start(self) -> bool:
        if sys.platform != "win32":
            self._error = "Win32 global hotkeys are only supported on Windows."
            return False
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(target=self._run, name=f"hotkey-{self.hotkey_spec}", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)
        return self._error is None

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        # Ensure a message queue exists for this thread
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        if not user32.RegisterHotKey(None, self.hotkey_id, self.mods, self.vk):
            err_code = int(kernel32.GetLastError())
            self._error = f"Failed to register hotkey '{self.hotkey_spec}' (Win32 error {err_code})."
            self._ready.set()
            return

        self._ready.set()
        try:
            while True:
                res = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
                if res <= 0:  # WM_QUIT (0) or error (-1)
                    break
                if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                    try:
                        self.on_trigger()
                    except Exception:
                        pass
        finally:
            user32.UnregisterHotKey(None, self.hotkey_id)

    def stop(self) -> None:
        if sys.platform == "win32" and self._thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._thread_id = None
