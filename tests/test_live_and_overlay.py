from __future__ import annotations

import sys
from pathlib import Path

import pytest

from d4companion.live.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    Win32HotkeyListener,
    parse_hotkey,
)
from d4companion.live.capture import capture_screen
from d4companion.live.win32_window import get_cursor_pos, get_foreground_window
from d4companion.overlay.app import discover_builds

ROOT = Path(__file__).resolve().parents[1]
BUILDS_DIR = ROOT / "builds"
TEST_IMAGES = ROOT / "test-images"


def test_parse_hotkey_variants():
    mods, vk = parse_hotkey("F2")
    assert mods == MOD_NOREPEAT
    assert vk == 0x71

    mods, vk = parse_hotkey("Alt+Q")
    assert mods == (MOD_NOREPEAT | MOD_ALT)
    assert vk == ord("Q")

    mods, vk = parse_hotkey("Ctrl+Shift+D")
    assert mods == (MOD_NOREPEAT | MOD_CONTROL | MOD_SHIFT)
    assert vk == ord("D")

    with pytest.raises(ValueError):
        parse_hotkey("")
    with pytest.raises(ValueError):
        parse_hotkey("Bogus+F2")
    with pytest.raises(ValueError):
        parse_hotkey("Ctrl+NotAKey")


def test_discover_builds_loads_yaml_profiles():
    found = discover_builds(BUILDS_DIR)
    ids = {prof.id for _p, prof in found}
    assert "barbarian_earthquake_berserker" in ids
    assert "barbarian_whirlwind_bleed" in ids


@pytest.mark.skipif(sys.platform != "win32", reason="Windows live capture/hotkey APIs")
def test_live_screen_capture_and_win32_helpers():
    frame = capture_screen(target_foreground=False)
    assert frame.image_bgr.ndim == 3
    assert frame.image_bgr.shape[0] >= 480
    assert frame.image_bgr.shape[1] >= 640
    assert frame.elapsed_ms < 250.0

    # Cursor and foreground window queries should never crash
    pt = get_cursor_pos()
    assert pt is None or (isinstance(pt[0], int) and isinstance(pt[1], int))
    _fg = get_foreground_window()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 RegisterHotKey requires Windows")
def test_hotkey_listener_registers_and_stops_cleanly():
    triggered = []
    # Use uncommon chord Ctrl+Alt+Shift+F12 so it never collides with user shortcuts
    listener = Win32HotkeyListener("Ctrl+Alt+Shift+F12", on_trigger=lambda: triggered.append(1), hotkey_id=99)
    ok = listener.start()
    try:
        assert ok, f"Hotkey registration failed: {listener.error}"
    finally:
        listener.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT + PySide6 Windows overlay test")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
def test_overlay_card_renders_evaluation_and_snapshot(tmp_path: Path):
    from d4companion.overlay.app import main as overlay_main

    snap = tmp_path / "overlay_preview.png"
    rc = overlay_main(
        [
            "--preview",
            str(TEST_IMAGES / "item-01 (1).png"),
            "--build",
            str(BUILDS_DIR / "barbarian_earthquake_berserker.yaml"),
            "--snapshot",
            str(snap),
        ]
    )
    assert rc == 0
    assert snap.exists() and snap.stat().st_size > 5000
