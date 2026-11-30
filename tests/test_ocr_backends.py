from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import pytest

from d4companion.detection import detect_tooltips
from d4companion.ocr import create_ocr_backend

ROOT = Path(__file__).resolve().parents[1]
TEST_IMAGES = ROOT / "test-images"
GT_PATH = ROOT / "tests" / "data" / "ground_truth.json"


def _load_gt() -> dict:
    return json.loads(GT_PATH.read_text(encoding="utf-8"))


@pytest.mark.skipif(sys.platform != "win32", reason="WinRT OCR runs on Windows")
@pytest.mark.skipif(not TEST_IMAGES.exists(), reason="Local test-images/ directory not present")
def test_end_to_end_fullscreen_detect_plus_winrt_ocr():
    backend = create_ocr_backend("winrt")
    gt = _load_gt()
    fullscreen_items = [it for it in gt["items"] if it["kind"] == "fullscreen"]

    for item in fullscreen_items:
        img = cv2.imread(str(TEST_IMAGES / item["file"]))
        det = detect_tooltips(img, mode="auto")
        assert det.found and det.primary is not None

        ocr = backend.recognize(det.primary.crop)
        assert ocr.elapsed_ms < 250.0, f"WinRT OCR too slow on {item['file']}: {ocr.elapsed_ms}ms"
        text_lower = ocr.full_text.lower()
        assert item["item_power"] in text_lower
        assert item["type"].split("(")[0].strip().lower() in text_lower
        # Verify at least all numeric tokens of every affix appear in the OCR output
        for affix in item["affixes"]:
            val_token = affix.split()[0].lstrip("+x")
            assert val_token in ocr.full_text, f"Missing '{val_token}' from {item['file']} OCR:\n{ocr.full_text}"
