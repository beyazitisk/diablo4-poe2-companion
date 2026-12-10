from __future__ import annotations

from .base import BBox, OcrBackend, OcrLine, OcrResult
from .rapidocr_backend import RapidOcrBackend
from .winrt_backend import WinRtOcrBackend, is_winrt_language_available


def create_ocr_backend(engine: str = "winrt", **kwargs) -> OcrBackend:
    """Create an OCR backend by name ('winrt' or 'rapidocr')."""
    key = engine.strip().lower()
    if key == "winrt":
        return WinRtOcrBackend(**kwargs)
    if key in ("rapidocr", "rapidocr_d4", "onnx"):
        return RapidOcrBackend(**kwargs)
    raise ValueError(f"Unknown OCR engine '{engine}'. Expected 'winrt' or 'rapidocr'.")


__all__ = [
    "BBox",
    "OcrBackend",
    "OcrLine",
    "OcrResult",
    "RapidOcrBackend",
    "WinRtOcrBackend",
    "create_ocr_backend",
    "is_winrt_language_available",
]
