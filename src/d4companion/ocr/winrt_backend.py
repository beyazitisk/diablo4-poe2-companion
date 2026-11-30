from __future__ import annotations

import asyncio
import re
import time
from typing import Any

import cv2
import numpy as np

from .base import BBox, OcrLine, OcrResult

_DIACRITIC_FOLD = str.maketrans(
    {
        "İ": "I",
        "ı": "i",
        "Ş": "S",
        "ş": "s",
        "Ğ": "G",
        "ğ": "g",
        "Ü": "U",
        "ü": "u",
        "Ö": "O",
        "ö": "o",
        "Ç": "C",
        "ç": "c",
    }
)


def _clean_winrt_text(raw: str, fold_diacritics: bool) -> str:
    text = raw.translate(_DIACRITIC_FOLD) if fold_diacritics else raw
    # Normalize WinRT spacing around commas, decimals, signs, and %
    text = re.sub(r"(?<=\d)\s*,\s*(?=\d)", ",", text)
    text = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", text)
    text = re.sub(r"(?<=\d)\s+%", "%", text)
    text = re.sub(r"(?<=\()\s*-\s*(?=\d)", "-", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


class WinRtOcrBackend:
    """Fast, zero-ML-dependency OCR using Windows.Media.Ocr (WinRT)."""

    name = "winrt"

    def __init__(
        self,
        scale: float = 2.0,
        invert_max_channel: bool = True,
        preferred_language: str = "en-US",
    ) -> None:
        self.scale = scale
        self.invert_max_channel = invert_max_channel
        self.preferred_language = preferred_language
        self._warnings: list[str] = []
        self._engine, self._language = self._init_engine(preferred_language)
        self._fold_diacritics = not (self._language or "").lower().startswith("en")

    def _init_engine(self, preferred: str) -> tuple[Any, str]:
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine
        except ImportError as exc:
            raise RuntimeError(
                "WinRT OCR packages are not installed. Install winrt-Windows.Media.Ocr on Windows."
            ) from exc

        # 1. Try preferred language (default en-US)
        lang = Language(preferred)
        if OcrEngine.is_language_supported(lang):
            engine = OcrEngine.try_create_from_language(lang)
            if engine is not None:
                return engine, preferred

        # 2. Try any available English recognizer
        available = list(OcrEngine.available_recognizer_languages)
        for avail in available:
            if avail.language_tag.lower().startswith("en"):
                engine = OcrEngine.try_create_from_language(avail)
                if engine is not None:
                    return engine, avail.language_tag

        # 3. Fallback to user profile language with warning
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise RuntimeError("No Windows OCR language pack is available on this system.")

        used_tag = engine.recognizer_language.language_tag
        self._warnings.append(
            f"Windows OCR language '{preferred}' is not installed; fell back to '{used_tag}'. "
            "Installing the Windows English (United States) language pack will further improve accuracy."
        )
        return engine, used_tag

    def _preprocess(self, image_bgr: np.ndarray) -> np.ndarray:
        img = image_bgr
        if self.invert_max_channel:
            # Preserves colored text (red Toughness, blue Quality, orange Aspects) as high-contrast dark-on-light
            max_ch = img.max(axis=2)
            inv = 255 - max_ch
            img = cv2.cvtColor(inv, cv2.COLOR_GRAY2BGR)
        if self.scale != 1.0:
            img = cv2.resize(img, None, fx=self.scale, fy=self.scale, interpolation=cv2.INTER_CUBIC)
        return img

    async def _recognize_async(self, proc_bgr: np.ndarray) -> list[OcrLine]:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        bgra = cv2.cvtColor(proc_bgr, cv2.COLOR_BGR2BGRA)
        h, w = bgra.shape[:2]
        writer = DataWriter()
        writer.write_bytes(bgra.tobytes())
        buf = writer.detach_buffer()
        bmp = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.BGRA8, w, h)
        result = await self._engine.recognize_async(bmp)

        inv_scale = 1.0 / self.scale
        lines: list[OcrLine] = []
        for line in result.lines:
            words = list(line.words)
            if words:
                x1 = min(wd.bounding_rect.x for wd in words) * inv_scale
                y1 = min(wd.bounding_rect.y for wd in words) * inv_scale
                x2 = max(wd.bounding_rect.x + wd.bounding_rect.width for wd in words) * inv_scale
                y2 = max(wd.bounding_rect.y + wd.bounding_rect.height for wd in words) * inv_scale
            else:
                x1 = y1 = x2 = y2 = 0.0
            raw = line.text
            cleaned = _clean_winrt_text(raw, fold_diacritics=self._fold_diacritics)
            lines.append(
                OcrLine(
                    text=cleaned,
                    raw_text=raw,
                    confidence=1.0,
                    bbox=BBox(x1=x1, y1=y1, x2=x2, y2=y2),
                )
            )
        lines.sort(key=lambda ln: (ln.bbox.y1, ln.bbox.x1))
        return lines

    def recognize(self, image_bgr: np.ndarray) -> OcrResult:
        t0 = time.perf_counter()
        proc = self._preprocess(image_bgr)
        lines = asyncio.run(self._recognize_async(proc))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return OcrResult(
            lines=lines,
            engine=self.name,
            elapsed_ms=round(elapsed_ms, 2),
            language=self._language,
            warnings=list(self._warnings),
        )
