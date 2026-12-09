from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from d4companion.paths import get_bundle_root, get_models_dir

from .base import BBox, OcrLine, OcrResult


def _find_rapidocr_config_path() -> Path | None:
    """Locate rapidocr_onnxruntime's config.yaml in both dev installs and frozen PyInstaller bundles."""
    candidates: list[Path] = []
    try:
        import rapidocr_onnxruntime

        candidates.append(Path(rapidocr_onnxruntime.__file__).resolve().parent / "config.yaml")
    except Exception:
        pass
    bundle = get_bundle_root()
    candidates.append(bundle / "rapidocr_onnxruntime" / "config.yaml")
    candidates.append(bundle / "_internal" / "rapidocr_onnxruntime" / "config.yaml")
    for p in candidates:
        if p.is_file():
            return p
    return None


class RapidOcrBackend:
    """High-accuracy ONNX OCR backend using RapidOCR + optional custom D4 recognition model."""

    name = "rapidocr_d4"

    def __init__(
        self,
        rec_model_path: str | Path | None = None,
        rec_keys_path: str | Path | None = None,
        intra_op_num_threads: int = 4,
        unclip_ratio: float = 2.0,
    ) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "rapidocr-onnxruntime is not installed. Install with: pip install -e '.[onnx]'"
            ) from exc

        models_dir = get_models_dir()
        bundle_models_dir = get_bundle_root() / "models"
        model_path = Path(rec_model_path) if rec_model_path else models_dir / "d4_rec_v3.onnx"
        keys_path = Path(rec_keys_path) if rec_keys_path else models_dir / "en_dict.txt"
        if not (model_path.exists() and keys_path.exists()) and not rec_model_path:
            alt_m = bundle_models_dir / "d4_rec_v3.onnx"
            alt_k = bundle_models_dir / "en_dict.txt"
            if alt_m.exists() and alt_k.exists():
                model_path, keys_path = alt_m, alt_k

        kwargs: dict = {
            "use_cls": False,
            "unclip_ratio": unclip_ratio,
            "intra_op_num_threads": intra_op_num_threads,
            "inter_op_num_threads": 1,
        }
        cfg_path = _find_rapidocr_config_path()
        if cfg_path is not None:
            kwargs["config_path"] = str(cfg_path)
            rapid_models = cfg_path.parent / "models"
            det_onnx = rapid_models / "ch_PP-OCRv4_det_infer.onnx"
            cls_onnx = rapid_models / "ch_ppocr_mobile_v2.0_cls_infer.onnx"
            rec_default_onnx = rapid_models / "ch_PP-OCRv4_rec_infer.onnx"
            if det_onnx.is_file():
                kwargs["det_model_path"] = str(det_onnx)
            if cls_onnx.is_file():
                kwargs["cls_model_path"] = str(cls_onnx)
            if rec_default_onnx.is_file():
                kwargs["rec_model_path"] = str(rec_default_onnx)

        self._warnings: list[str] = []
        if model_path.exists() and keys_path.exists():
            kwargs["rec_model_path"] = str(model_path)
            kwargs["rec_keys_path"] = str(keys_path)
        else:
            self.name = "rapidocr_default"
            self._warnings.append(
                f"Custom D4 ONNX model not found at {model_path}; using default RapidOCR model."
            )

        self._ocr = RapidOCR(**kwargs)

    def recognize(self, image_bgr: np.ndarray) -> OcrResult:
        t0 = time.perf_counter()
        raw_result, _ = self._ocr(image_bgr, use_cls=False)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        lines: list[OcrLine] = []
        if raw_result:
            for box, text, score in raw_result:
                xs = [float(pt[0]) for pt in box]
                ys = [float(pt[1]) for pt in box]
                cleaned = text.strip()
                lines.append(
                    OcrLine(
                        text=cleaned,
                        raw_text=text,
                        confidence=float(score),
                        bbox=BBox(x1=min(xs), y1=min(ys), x2=max(xs), y2=max(ys)),
                    )
                )
        lines.sort(key=lambda ln: (ln.bbox.y1, ln.bbox.x1))
        return OcrResult(
            lines=lines,
            engine=self.name,
            elapsed_ms=round(elapsed_ms, 2),
            language="en",
            warnings=list(self._warnings),
        )
