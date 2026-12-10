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


def is_winrt_language_available(lang_tag: str) -> bool:
    """Return True if Windows.Media.Ocr has a recognizer installed for lang_tag (e.g. 'tr-TR', 'en-US')."""
    tag = (lang_tag or "").strip()
    if not tag:
        return False
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        if OcrEngine.is_language_supported(Language(tag)):
            return True
        prefix = tag.split("-")[0].lower()
        for avail in list(OcrEngine.available_recognizer_languages):
            if avail.language_tag.lower().startswith(prefix):
                return True
        return False
    except Exception:
        return False


def _clean_winrt_text(raw: str, fold_diacritics: bool) -> str:
    text = raw.translate(_DIACRITIC_FOLD) if fold_diacritics else raw
    # Normalize WinRT spacing around commas, decimals, signs, and % (both EN '14 %' and TR '+% 14')
    text = re.sub(r"(?<=\d)\s*,\s*(?=\d)", ",", text)
    text = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", text)
    text = re.sub(r"(?<=\d)\s+%", "%", text)
    text = re.sub(r"([+xX\-\[])\s*%\s+(?=\d)", r"\1%", text)
    text = re.sub(r"(?<=\()\s*-\s*(?=\d)", "-", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _needs_dropped_word_retry(line: OcrLine, img_w: int) -> bool:
    """Detect a WinRT affix line where the value/range was read but the stat name words were dropped
    (e.g. '• +174 [153-255]', '• +87 +[83 - 99]', '+1,591', '+%14 [%10 - %18]')."""
    txt = line.text.strip()
    if len(txt) < 4 or line.bbox.x1 > (img_w - 45):
        return False
    stripped = re.sub(r"^[^\w+xX(\[]+", "", txt).strip()
    # Ignore pure comparison deltas like '(+43)' or range-only lines like '[30 -'
    if stripped.startswith(("(", "[")):
        return False
    if not re.match(r"^[+xX]\s*%?\s*\d[\d,\.]*%?(?:\s|$|\[)", stripped):
        return False
    no_rng = re.sub(r"\[[^\]]*\]?", "", stripped)
    no_delta = re.sub(r"\([+-]?%?\s*[\d,\.%]+?\)", "", no_rng)
    words = re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]{3,}", no_delta)
    return len(words) == 0


def _preprocess_retry_strip(strip_bgr: np.ndarray, scale: float = 3.0) -> np.ndarray:
    """High-contrast black-on-white strip with generous white margin for WinRT single-line recovery."""
    mc = strip_bgr.max(axis=2).astype(np.float32)
    stretched = np.clip((mc - 58.0) * (255.0 / 172.0), 0, 255).astype(np.uint8)
    inv = 255 - stretched
    padded = cv2.copyMakeBorder(inv, 12, 12, 18, 18, cv2.BORDER_CONSTANT, value=255)
    return cv2.resize(
        cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR),
        None,
        fx=scale,
        fy=scale,
        interpolation=cv2.INTER_CUBIC,
    )


class WinRtOcrBackend:
    """Fast, zero-ML-dependency OCR using Windows.Media.Ocr (WinRT)."""

    name = "winrt"

    def __init__(
        self,
        scale: float = 2.0,
        invert_max_channel: bool = True,
        preferred_language: str = "en-US",
        fold_diacritics: bool | None = None,
    ) -> None:
        self.scale = scale
        self.invert_max_channel = invert_max_channel
        self.preferred_language = preferred_language
        self._warnings: list[str] = []
        self._engine, self._language = self._init_engine(preferred_language)
        if fold_diacritics is not None:
            self._fold_diacritics = bool(fold_diacritics)
        elif preferred_language.lower().startswith("tr"):
            # Preserve Turkish diacritics (ğ, ş, ı, İ, ö, ü, ç) when reading Turkish tooltips
            self._fold_diacritics = False
        else:
            self._fold_diacritics = not (self._language or "").lower().startswith("en")

    def _init_engine(self, preferred: str) -> tuple[Any, str]:
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine
        except ImportError as exc:
            raise RuntimeError(
                "WinRT OCR packages are not installed. Install winrt-Windows.Media.Ocr on Windows."
            ) from exc

        # 1. Try exact preferred language (e.g. en-US or tr-TR)
        lang = Language(preferred)
        if OcrEngine.is_language_supported(lang):
            engine = OcrEngine.try_create_from_language(lang)
            if engine is not None:
                return engine, preferred

        # 2. Try any available recognizer sharing the preferred primary language prefix
        pref_prefix = preferred.split("-")[0].lower()
        available = list(OcrEngine.available_recognizer_languages)
        for avail in available:
            if avail.language_tag.lower().startswith(pref_prefix):
                engine = OcrEngine.try_create_from_language(avail)
                if engine is not None:
                    return engine, avail.language_tag

        # 3. Fallback to user profile language with clear warning
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise RuntimeError("No Windows OCR language pack is available on this system.")

        used_tag = engine.recognizer_language.language_tag
        self._warnings.append(
            f"Windows OCR language '{preferred}' is not installed; fell back to '{used_tag}'. "
            f"Installing the Windows '{preferred}' language pack will further improve accuracy."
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

    async def _recognize_bitmap_async(self, proc_bgr: np.ndarray, scale: float) -> list[OcrLine]:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        bgra = cv2.cvtColor(proc_bgr, cv2.COLOR_BGR2BGRA)
        h, w = bgra.shape[:2]
        writer = DataWriter()
        writer.write_bytes(bgra.tobytes())
        buf = writer.detach_buffer()
        bmp = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.BGRA8, w, h)
        result = await self._engine.recognize_async(bmp)

        inv_scale = 1.0 / scale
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

    async def _recognize_async(
        self,
        proc_bgr: np.ndarray,
        orig_bgr: np.ndarray | None = None,
    ) -> list[OcrLine]:
        lines = await self._recognize_bitmap_async(proc_bgr, scale=self.scale)
        if orig_bgr is None or orig_bgr.size == 0:
            return lines

        # Targeted ~10ms single-line recovery whenever WinRT drops the affix label words on a tooltip line
        h, w = orig_bgr.shape[:2]
        retries = 0
        for idx, ln in enumerate(lines):
            if retries >= 4:
                break
            if not _needs_dropped_word_retry(ln, w):
                continue
            y1 = max(0, int(ln.bbox.y1) - 6)
            y2 = min(h, int(ln.bbox.y2) + 6)
            x1 = max(14, min(int(ln.bbox.x1) - 10, w // 4))
            x2 = min(w - 10, w)
            if y2 - y1 < 8 or x2 - x1 < 40:
                continue
            retries += 1
            strip_proc = _preprocess_retry_strip(orig_bgr[y1:y2, x1:x2], scale=3.0)
            retry_lines = await self._recognize_bitmap_async(strip_proc, scale=3.0)
            joined = _clean_winrt_text(
                " ".join(rl.text for rl in retry_lines if rl.text.strip()),
                fold_diacritics=self._fold_diacritics,
            )
            # Accept retried line only if it genuinely recovered at least one alphabetic stat word
            no_rng = re.sub(r"\[[^\]]*\]?", "", joined)
            if len(re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]{3,}", no_rng)) >= 1:
                lines[idx] = OcrLine(
                    text=joined,
                    raw_text=joined,
                    confidence=ln.confidence,
                    bbox=ln.bbox,
                )
        return lines

    def recognize(self, image_bgr: np.ndarray) -> OcrResult:
        t0 = time.perf_counter()
        proc = self._preprocess(image_bgr)
        lines = asyncio.run(self._recognize_async(proc, orig_bgr=image_bgr))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return OcrResult(
            lines=lines,
            engine=self.name,
            elapsed_ms=round(elapsed_ms, 2),
            language=self._language,
            warnings=list(self._warnings),
        )
