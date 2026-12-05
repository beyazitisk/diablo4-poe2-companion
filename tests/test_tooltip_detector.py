from __future__ import annotations

import json
import sys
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


def test_short_rare_tooltip_over_pitch_dark_background():
    """Regression: shorter Rare/Magic tooltips over dark scenery must not merge screen height and dilute edges."""
    canvas = np.full((1080, 1920, 3), 12, dtype=np.uint8)
    # Draw a realistic 390x440 Rare tooltip box in the middle-right over pitch-dark scenery
    x1, y1, x2, y2 = 1050, 180, 1440, 620
    canvas[y1:y2, x1:x2] = (14, 14, 14)
    cv2.rectangle(canvas, (x1, y1), (x2, y2), (110, 108, 102), 2)
    # Rare yellow title band + divider lines + white text lines
    cv2.line(canvas, (x1 + 10, y1 + 36), (x2 - 10, y1 + 36), (130, 130, 125), 2)
    cv2.line(canvas, (x1 + 10, y1 + 140), (x2 - 10, y1 + 140), (95, 90, 80), 2)
    cv2.line(canvas, (x1 + 10, y1 + 340), (x2 - 10, y1 + 340), (95, 90, 80), 2)
    cv2.putText(canvas, "TITAN'S REVENGE", (x1 + 20, y1 + 75), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (40, 225, 245), 2)
    cv2.putText(canvas, "Rare Chest Armor", (x1 + 20, y1 + 105), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (40, 210, 235), 2)
    for row_i, txt in enumerate(["333 Armor", "+1 Life on Kill", "+2 Energy Regeneration", "1.5% Resource Cost Reduction"]):
        cv2.putText(canvas, txt, (x1 + 24, y1 + 180 + row_i * 34), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (220, 220, 215), 2)

    res = detect_tooltips(canvas, mode="auto")
    assert res.found, f"Failed on short dark-bg Rare tooltip: {res.failure_reason}"
    assert res.mode_used == "fullscreen"
    assert res.primary is not None
    assert abs(res.primary.box.x1 - x1) <= 12
    assert abs(res.primary.box.y1 - y1) <= 15
    assert 375 <= res.primary.box.width <= 415
    assert 410 <= res.primary.box.height <= 470


@pytest.mark.skipif(not (ROOT / "ocrfail" / "ocrfail.png").exists(), reason="Local ocrfail/ screenshot not present")
def test_real_ocrfail_short_rare_equipped_tooltip_detects_cleanly():
    img = cv2.imread(str(ROOT / "ocrfail" / "ocrfail.png"))
    assert img is not None
    res = detect_tooltips(img, mode="auto")
    assert res.found, f"Failed on ocrfail.png: {res.failure_reason}"
    assert res.mode_used == "fullscreen"
    assert len(res.tooltips) == 1
    tt = res.primary
    assert tt is not None
    assert 375 <= tt.box.width <= 420
    assert 500 <= tt.box.height <= 640
    assert tt.rarity_hint == "rare"


def test_full_tooltip_beats_darker_empty_bottom_footer_subslice_and_jewelry_affixes():
    from d4companion.parsing.affix_catalog import fix_common_ocr_typos, match_affix_label

    # Synthetic 1920x1080 frame replicating an equipped Ring/Amulet tooltip over the right-side
    # Character/Inventory border where an outer right vertical edge splits at y=660 creating an
    # almost-empty pitch-dark bottom footer slice (y=678..960) alongside the full tooltip (y=260..910).
    canvas = np.full((1080, 1920, 3), 24, dtype=np.uint8)
    x1, y1, x2, y2 = 1416, 260, 1812, 910
    canvas[y1:y2, x1:x2] = (14, 15, 16)
    cv2.rectangle(canvas, (x1, y1), (x2, y2), (105, 102, 96), 2)
    # Bright EQUIPPED header bar + Rare yellow title glow + item icon (makes top less dark than empty bottom)
    cv2.rectangle(canvas, (x1 + 2, y1 + 2), (x2 - 2, y1 + 36), (112, 114, 118), -1)
    cv2.rectangle(canvas, (x1 + 10, y1 + 42), (x2 - 10, y1 + 170), (24, 130, 155), 2)
    cv2.rectangle(canvas, (x2 - 88, y1 + 54), (x2 - 20, y1 + 126), (185, 190, 195), -1)
    for ty in (y1 + 72, y1 + 102, y1 + 132, y1 + 160, y1 + 210, y1 + 250, y1 + 285, y1 + 320, y1 + 360):
        cv2.line(canvas, (x1 + 22, ty), (x1 + 245, ty), (205, 200, 190), 3)
    # Horizontal dividers inside tooltip + sparse footer lines
    for dy in (y1 + 190, y1 + 430, y1 + 540, y2 - 60):
        cv2.line(canvas, (x1 + 12, dy), (x2 - 12, dy), (92, 90, 86), 2)
    for fy in (y1 + 470, y1 + 505, y1 + 575, y1 + 610):
        cv2.line(canvas, (x1 + 190, fy), (x2 - 22, fy), (160, 155, 145), 2)
    # Competing outer inventory panel edge right beside x2 (x=1824) with a gap at y=640..678
    # that forms a darker lower slice y=678..960
    cv2.line(canvas, (1824, 240), (1824, 640), (110, 108, 102), 2)
    cv2.line(canvas, (1824, 678), (1824, 960), (110, 108, 102), 2)
    cv2.line(canvas, (1416, 910), (1416, 960), (105, 102, 96), 2)
    cv2.line(canvas, (1420, 958), (1822, 958), (95, 92, 88), 2)

    res = detect_tooltips(canvas, mode="auto")
    assert res.found and res.primary is not None
    # Must capture the FULL tooltip starting near y=260, NOT the severed y=678..960 footer stub!
    assert abs(res.primary.box.y1 - y1) <= 20, f"Cropped top of tooltip: got {res.primary.box}"
    assert res.primary.box.height >= 580

    # Verify Season 16 jewelry affix aliases & OCR % fix
    k_res, _, sc_res = match_affix_label("All Resist")
    assert k_res == "resistance_to_all_elements" and sc_res == 100.0
    k_csd, _, sc_csd = match_affix_label("Critical Strike Damage Multiplier")
    assert k_csd == "critical_strike_damage" and sc_csd == 100.0
    assert fix_common_ocr_typos("• +2.096 AttackSpeed") == "+2.0% Attack Speed"


@pytest.mark.skipif(
    sys.platform != "win32"
    or not (ROOT / "dist" / "SanctumForge" / "debug-captures" / "capture_20261206_005741_367176.png").exists(),
    reason="Local debug-captures Ring/Amulet screenshots not present",
)
def test_real_debug_captures_rings_and_amulet_parse_exact_slots():
    from d4companion.ocr import create_ocr_backend
    from d4companion.parsing.tooltip_parser import parse_tooltip

    cap_dir = ROOT / "dist" / "SanctumForge" / "debug-captures"
    backend = create_ocr_backend("winrt")
    expected = [
        ("capture_20261206_005741_367176.png", "ring", "rare", 243),
        ("capture_20261206_005743_127547.png", "ring", "rare", 290),
        ("capture_20261206_005825_803695.png", "amulet", "legendary", 403),
    ]
    for fname, exp_slot, exp_rarity, exp_ip in expected:
        p = cap_dir / fname
        if not p.exists():
            continue
        img = cv2.imread(str(p))
        det = detect_tooltips(img, mode="auto")
        assert det.found and det.primary is not None, f"Failed detecting {fname}"
        ocr = backend.recognize(det.primary.crop)
        item = parse_tooltip(
            ocr,
            crop_bgr=det.primary.crop,
            rarity_hint=det.primary.rarity_hint,
            is_equipped_hint=det.primary.is_equipped,
        )
        assert item.slot == exp_slot, f"{fname}: got slot={item.slot!r}"
        assert item.rarity == exp_rarity
        assert item.item_power == exp_ip
