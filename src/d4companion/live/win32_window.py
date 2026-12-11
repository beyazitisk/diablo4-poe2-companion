from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    left: int
    top: int
    width: int
    height: int
    exe_name: str = ""


# Win32 extended window style flags for click-through, non-activating topmost overlay
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011  # Windows 10 2004+ / 11: hide overlay from screen capture (prevents self-OCR!)
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_BROWSER_EXE_NAMES: frozenset[str] = frozenset(
    {
        "chrome.exe",
        "msedge.exe",
        "firefox.exe",
        "brave.exe",
        "opera.exe",
        "opera_gx.exe",
        "vivaldi.exe",
        "arc.exe",
        "waterfox.exe",
        "zen.exe",
    }
)
_POE2_EXE_NAMES: frozenset[str] = frozenset(
    {
        "pathofexilesteam.exe",
        "pathofexile.exe",
        "pathofexile_x64.exe",
        "pathofexile_x64steam.exe",
        "pathofexile_kg.exe",
        "pathofexile2.exe",
        "pathofexile2steam.exe",
    }
)
_D4_EXE_NAMES: frozenset[str] = frozenset({"diablo iv.exe"})


def _get_window_process_exe(hwnd: int) -> str:
    """Return lowercase executable basename (e.g. 'pathofexilesteam.exe') for a Win32 HWND."""
    if sys.platform != "win32" or not hwnd:
        return ""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return ""
        try:
            buf_len = wintypes.DWORD(520)
            buf = ctypes.create_unicode_buffer(buf_len.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len)):
                full_path = buf.value.replace("\\", "/")
                return full_path.rsplit("/", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def get_foreground_window() -> WindowInfo | None:
    """Return metadata for the currently active foreground window on Windows."""
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    hwnd = int(user32.GetForegroundWindow())
    if not hwnd:
        return None

    length = int(user32.GetWindowTextLengthW(hwnd))
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)

    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return WindowInfo(
        hwnd=hwnd,
        title=buf.value,
        left=rect.left,
        top=rect.top,
        width=max(0, rect.right - rect.left),
        height=max(0, rect.bottom - rect.top),
        exe_name=_get_window_process_exe(hwnd),
    )


def is_diablo_foreground(title_match: str = "Diablo IV") -> bool:
    """Return True if Diablo IV is the active foreground window."""
    info = get_foreground_window()
    if info is None:
        return False
    if info.exe_name:
        if info.exe_name in _BROWSER_EXE_NAMES:
            return False
        if info.exe_name in _D4_EXE_NAMES:
            return True
    return title_match.lower() in info.title.lower()


def is_poe2_foreground(title_match: str = "Path of Exile 2") -> bool:
    """Return True if Path of Exile 2 is the active foreground window."""
    info = get_foreground_window()
    if info is None:
        return False
    if info.exe_name:
        if info.exe_name in _BROWSER_EXE_NAMES:
            return False
        if info.exe_name in _POE2_EXE_NAMES:
            return True
    return title_match.lower() in info.title.lower()


def detect_foreground_game(window_title: str | None = None) -> str | None:
    """Return 'd4' if Diablo IV is active, 'poe2' if Path of Exile 2 is active, else None."""
    title = window_title
    exe = ""
    if title is None:
        info = get_foreground_window()
        title = info.title if info is not None else ""
        exe = info.exe_name if info is not None else ""
    if exe:
        if exe in _BROWSER_EXE_NAMES:
            return None
        if exe in _POE2_EXE_NAMES:
            return "poe2"
        if exe in _D4_EXE_NAMES:
            return "d4"
    low = (title or "").lower()
    if "path of exile 2" in low:
        return "poe2"
    if "diablo iv" in low:
        return "d4"
    return None


def get_cursor_pos() -> tuple[int, int] | None:
    """Return current desktop cursor coordinates (x, y) on Windows."""
    if sys.platform != "win32":
        return None
    pt = wintypes.POINT()
    if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
        return (int(pt.x), int(pt.y))
    return None


# DPI awareness context constants (Windows 10 1703+)
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


def enable_dpi_awareness() -> bool:
    """Enable Per-Monitor-V2 DPI awareness so GetCursorPos and screen capture share physical coordinates.

    Must be called early at startup (before creating Qt windows). Safe no-op on non-Windows.
    """
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
            if user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
                return True
    except Exception:
        pass
    try:
        # Fallback for older Windows 10/8.1 builds
        shcore = ctypes.windll.shcore
        if shcore.SetProcessDpiAwareness(2) == 0:  # PROCESS_PER_MONITOR_DPI_AWARE
            return True
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        return True
    except Exception:
        return False


def get_system_dpi_scale() -> float:
    """Return primary display Windows DPI scale factor (e.g., 1.0, 1.25, 1.5, 2.0)."""
    if sys.platform != "win32":
        return 1.0
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "GetDpiForSystem"):
            dpi = int(user32.GetDpiForSystem())
            if dpi > 0:
                return round(dpi / 96.0, 2)
    except Exception:
        pass
    return 1.0


def apply_clickthrough_overlay_flags(hwnd: int) -> None:
    """Apply Win32 click-through topmost styles + exclude overlay from screen capture (no self-OCR)."""
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    style = int(get_long(hwnd, GWL_EXSTYLE))
    new_style = (
        style
        | WS_EX_LAYERED
        | WS_EX_TRANSPARENT
        | WS_EX_TOPMOST
        | WS_EX_TOOLWINDOW
        | WS_EX_NOACTIVATE
    )
    set_long(hwnd, GWL_EXSTYLE, new_style)
    try:
        user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), wintypes.DWORD(WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        pass


def set_window_click_through(hwnd: int, enabled: bool, *, exclude_from_capture: bool = True) -> None:
    """Dynamically toggle Win32 click-through (WS_EX_TRANSPARENT) on an overlay window.

    When enabled=True, mouse hovers and clicks pass straight through into Diablo IV.
    When enabled=False, the window is interactive for drag-to-align / resize.
    """
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    style = int(get_long(hwnd, GWL_EXSTYLE))
    if enabled:
        new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
    else:
        new_style = (style | WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW) & ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
    if new_style != style:
        set_long(hwnd, GWL_EXSTYLE, new_style)
        try:
            user32.SetWindowPos(
                wintypes.HWND(hwnd),
                wintypes.HWND(0),
                0,
                0,
                0,
                0,
                0x0002 | 0x0001 | 0x0004 | 0x0020,  # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
            )
        except Exception:
            pass
    if exclude_from_capture:
        try:
            user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), wintypes.DWORD(WDA_EXCLUDEFROMCAPTURE))
        except Exception:
            pass
