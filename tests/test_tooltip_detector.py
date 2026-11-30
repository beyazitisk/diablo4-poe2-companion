from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from d4companion.detection import detect_tooltips

ROOT = Path(__file__).resolve().parents[1]
TEST_IMAGES = ROOT / "test-images"
GT_PATH = ROOT / "tests" / "data" / "ground_truth.json"


def _load_gt() -> dict:
    return json.loads(GT_PATH.read_text(encoding="utf-8"))


def test_empty_and_tiny_images_fail_gracefully():
    res_none = detect_tooltips(None)
    assert not res_none.found
    assert res_none.primary is None
    assert res_none.failure_reason is not None

    tiny = np.zeros((40, 40, 3), dtype=np.uint8)
    res_tiny = detect_tooltips(tiny)
    assert not res_tiny.found
    assert "too small" in (res_tiny.failure_reason or "").lower()

    blank_1080p = np.zeros((1080, 1920, 3), dtype=np.uint8)
    res_blank = detect_tooltips(blank_1080p)
    assert not res_blank.found
    assert res_blank.failure_reason is not None


@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize("fname", _load_gt()["negative_fullscreen"])
def test_negative_fullscreen_screenshots_reject_false_positives(fname: str):
    img = cv2.imread(str(TEST_IMAGES / fname))
    assert img is not None
    res = detect_tooltips(img, mode="auto")
    assert not res.found, f"False positive on {fname}: {res.tooltips}"
    assert res.mode_used == "fullscreen"
    assert res.failure_reason is not None


@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize(
    "item",
    [it for it in _load_gt()["items"] if it["kind"] == "fullscreen"],
    ids=lambda it: it["file"],
)
def test_positive_fullscreen_screenshots_detect_exact_tooltip(item: dict):
    img = cv2.imread(str(TEST_IMAGES / item["file"]))
    assert img is not None
    res = detect_tooltips(img, mode="auto")
    assert res.found, f"Failed to detect tooltip in {item['file']}: {res.failure_reason}"
    assert res.mode_used == "fullscreen"
    assert len(res.tooltips) == 1
    tt = res.primary
    assert tt is not None
    # At ~1080p, tooltip width should be ~370..430 px and height >= 500 px
    assert 365 <= tt.box.width <= 435, f"Unexpected tooltip width: {tt.box}"
    assert tt.box.height >= 500, f"Unexpected tooltip height: {tt.box}"
    assert res.elapsed_ms < 150.0, f"Detection too slow: {res.elapsed_ms} ms"


@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
def test_compare_view_two_tooltips_side_by_side():
    """Compose a realistic 1920x1080 Compare View with two real tooltips side by side."""
    bg = cv2.imread(str(TEST_IMAGES / "item-01 (2).png"))
    tt_left = cv2.imread(str(TEST_IMAGES / "item-01 (11).png"))
    tt_right = cv2.imread(str(TEST_IMAGES / "item-01 (1).png"))
    assert bg is not None and tt_left is not None and tt_right is not None

    canvas = bg.copy()
    # Place two tooltips side-by-side to the left of the inventory panel
    canvas[80 : 80 + tt_left.shape[0], 400 : 400 + tt_left.shape[1]] = tt_left
    canvas[80 : 80 + tt_right.shape[0], 805 : 805 + tt_right.shape[1]] = tt_right

    res = detect_tooltips(canvas, mode="fullscreen", max_tooltips=2)
    assert res.found
    assert len(res.tooltips) == 2
    # Sorted left-to-right
    assert res.tooltips[0].box.x1 < res.tooltips[1].box.x1
    assert abs(res.tooltips[0].box.x1 - 400) <= 15
    assert abs(res.tooltips[1].box.x1 - 805) <= 15


@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
def test_cursor_guided_detection_finds_tooltip_near_cursor():
    img = cv2.imread(str(TEST_IMAGES / "item-01 (5).png"))
    assert img is not None
    # Cursor hovering over Legs slot (~1500, 450)
    res = detect_tooltips(img, mode="fullscreen", cursor_pos=(1500, 450))
    assert res.found
    assert len(res.tooltips) == 1
    assert res.elapsed_ms < 100.0


@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
@pytest.mark.parametrize(
    "item",
    [it for it in _load_gt()["items"] if it["kind"] == "cropped"],
    ids=lambda it: it["file"],
)
def test_cropped_tooltips_use_cropped_fallback(item: dict):
    img = cv2.imread(str(TEST_IMAGES / item["file"]))
    assert img is not None
    res = detect_tooltips(img, mode="auto")
    assert res.found
    assert res.mode_used == "cropped"
    assert res.primary is not None
    assert res.primary.crop.shape == img.shape
