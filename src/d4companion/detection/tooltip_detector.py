from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal

import cv2
import numpy as np


@dataclass(frozen=True)
class TooltipBox:
    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        return self.width * self.height


@dataclass
class DetectedTooltip:
    box: TooltipBox
    crop: np.ndarray
    score: float
    is_equipped: bool = False
    rarity_hint: str | None = None


@dataclass
class DetectionResult:
    found: bool
    tooltips: list[DetectedTooltip] = field(default_factory=list)
    mode_used: str = "auto"
    failure_reason: str | None = None
    elapsed_ms: float = 0.0

    @property
    def primary(self) -> DetectedTooltip | None:
        return self.tooltips[0] if self.tooltips else None


DetectMode = Literal["auto", "fullscreen", "cropped"]


def _classify_rarity_from_header(crop_bgr: np.ndarray) -> str | None:
    """Rough rarity hint from the colored top inner border/glow of the tooltip."""
    h, w = crop_bgr.shape[:2]
    if h < 80 or w < 100:
        return None
    # Scale header inspection height with tooltip width (handles 1080p, 1440p, 4K)
    crop_scale = max(0.75, w / 385.0)
    header_h = min(h, int(round(180 * crop_scale)))
    min_sat_px = max(160, int(round(250 * crop_scale * crop_scale)))
    # Inspect the top border/title band (skipping possible EQUIPPED banner if present)
    hsv = cv2.cvtColor(crop_bgr[:header_h, :], cv2.COLOR_BGR2HSV)
    # Focus on saturated pixels (S >= 65, V >= 65) in the header area
    sat_mask = (hsv[:, :, 1] >= 65) & (hsv[:, :, 2] >= 65)
    if int(sat_mask.sum()) < min_sat_px:
        return "common_or_gem"
    hues = hsv[:, :, 0][sat_mask]
    sats = hsv[:, :, 1][sat_mask]
    med_h = float(np.median(hues))
    med_s = float(np.median(sats))
    if 100 <= med_h <= 135:
        return "magic"
    if 136 <= med_h <= 165:
        return "mythic"
    if 22 <= med_h <= 38 and med_s >= 140:
        return "rare"
    if 6 <= med_h <= 21 and med_s >= 145:
        return "legendary"
    if 10 <= med_h <= 25 and med_s < 145:
        return "unique"
    return None


def _is_likely_cropped(img: np.ndarray) -> bool:
    h, w = img.shape[:2]
    # Standard Diablo IV tooltip crops at 1080p (~385px), 1440p (~515px), and 4K (~770px)
    # are tall narrow panels (w <= 900 and aspect h/w >= 1.05). Fullscreen frames are always landscape.
    if w <= 900 and h >= 220 and (h / max(1, w)) >= 1.05:
        return True
    return False


def _detect_fullscreen_candidates(
    img: np.ndarray,
    cursor_pos: tuple[int, int] | None = None,
    max_tooltips: int = 2,
) -> list[DetectedTooltip]:
    h, w = img.shape[:2]
    # Diablo IV scales tooltips strictly by vertical screen height, which also handles 21:9/32:9 Ultrawide.
    scale = h / 1080.0

    # Expected tooltip border-to-border width at 1080p is tightly ~374..404 px
    min_tw = int(round(366 * scale))
    max_tw = int(round(408 * scale))
    # Support short Rare/Magic/Gem tooltips (~240px+ at 1080p) as well as tall Legendary/Unique tooltips
    min_th = int(round(240 * scale))

    # Adaptive downscale keeps effective working resolution ~540p across 1080p, 1440p, 4K, and Ultrawide (<10 ms)
    if h >= 1900:
        ds = 4
    elif h >= 1350:
        ds = 3
    elif h >= 900:
        ds = 2
    else:
        ds = 1
    small = cv2.resize(img, (w // ds, h // ds), interpolation=cv2.INTER_AREA) if ds > 1 else img
    sh, sw = small.shape[:2]

    s_min_tw = max(40, min_tw // ds)
    s_max_tw = max(s_min_tw + 4, max_tw // ds)
    s_min_th = max(60, min_th // ds)

    maxc = small.max(axis=2)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

    # Strong vertical & horizontal edges
    sx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3))
    sy = np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    vx_mask = sx > 28.0
    hy_mask = sy > 28.0

    # Optional horizontal search window if cursor position is provided
    x_search_start = 2
    x_search_end = sw - s_min_tw - 2
    if cursor_pos is not None:
        cx_s = cursor_pos[0] // ds
        margin_s = int(round(1050 * scale / ds))
        x_search_start = max(2, cx_s - margin_s)
        x_search_end = min(sw - s_min_tw - 2, cx_s + margin_s - s_min_tw)

    # Precompute dark pixel mask (tooltip interior background is near-black)
    dark_mask = (maxc < 42).astype(np.uint8)
    # Prefix sum along columns for O(1) horizontal dark-fraction queries per row
    dark_csum = np.cumsum(dark_mask, axis=1, dtype=np.int32)
    hy_csum = np.cumsum(hy_mask.astype(np.int32), axis=1, dtype=np.int32)

    # Find columns that have at least one long vertical edge run (potential tooltip left/right borders)
    # Allow small 2px horizontal jitter via 3-col max pool
    vx_dil = cv2.dilate(vx_mask.astype(np.uint8), np.ones((1, 3), np.uint8)) > 0

    # Precompute vertical prefix sum of dilated vertical edges for O(1) continuity & interior wall checks
    vx_u8 = vx_dil.astype(np.int32)
    vx_csum = np.zeros((sh + 1, sw), dtype=np.int32)
    np.cumsum(vx_u8, axis=0, out=vx_csum[1:])

    # Compute longest (or dense) vertical edge span per column
    col_edge_counts = vx_csum[sh]
    cand_cols = np.where(col_edge_counts >= int(s_min_th * 0.65))[0]
    cand_cols = cand_cols[(cand_cols >= x_search_start) & (cand_cols <= sw - 3)]

    if len(cand_cols) < 2:
        return []

    raw_candidates: list[tuple[float, int, int, int, int]] = []
    # Deduplicate adjacent candidate columns by keeping local maxima within 3px
    peaks: list[int] = []
    for c in cand_cols:
        if peaks and c - peaks[-1] <= 3:
            if col_edge_counts[c] > col_edge_counts[peaks[-1]]:
                peaks[-1] = int(c)
        else:
            peaks.append(int(c))

    gap_k = max(5, int(round(22 * scale / ds)))
    min_both_rows = int(s_min_th * 0.55)
    pad_ix = max(4, int(round(8 * scale / ds)))

    for i, x1 in enumerate(peaks):
        if x1 > x_search_end:
            break
        col1 = vx_dil[:, x1]
        for x2 in peaks[i + 1 :]:
            tw = x2 - x1
            if tw < s_min_tw:
                continue
            if tw > s_max_tw:
                break

            # Segment vertical blocks strictly from bilateral tooltip borders (left + right vertical edges),
            # NOT from dark rows: dark game backgrounds (dungeons/night/forest) above/below a shorter
            # Rare/Magic tooltip would otherwise merge the entire screen height and dilute edge continuity.
            ys = np.flatnonzero(col1 & vx_dil[:, x2])
            if len(ys) < min_both_rows:
                continue

            # Closing gaps <= gap_k in 1D is equivalent to splitting only where consecutive edges are > gap_k apart
            split_idx = np.flatnonzero(np.diff(ys) > gap_k) + 1
            starts = np.concatenate(([0], split_idx))
            ends = np.concatenate((split_idx - 1, [len(ys) - 1]))

            ix1 = x1 + pad_ix
            ix2 = x2 - pad_ix
            iw = ix2 - ix1
            if iw <= 20:
                continue
            mx1 = x1 + int(tw * 0.18)
            mx2 = x2 - int(tw * 0.18)

            for s_i, e_i in zip(starts, ends):
                by1 = int(ys[s_i])
                by2 = int(ys[e_i])
                bh = by2 - by1 + 1
                if bh < s_min_th:
                    continue

                # O(1) continuous vertical edge check on BOTH left and right sides within [by1..by2]
                left_cont = float(vx_csum[by2 + 1, x1] - vx_csum[by1, x1]) / float(bh)
                right_cont = float(vx_csum[by2 + 1, x2] - vx_csum[by1, x2]) / float(bh)
                if left_cont < 0.80 or right_cont < 0.80:
                    continue

                # O(1) interior vertical wall rejection: rejects multi-column UI panels (Character Sheet + Equipment)
                if mx2 > mx1:
                    max_mid_wall = float((vx_csum[by2 + 1, mx1:mx2] - vx_csum[by1, mx1:mx2]).max()) / float(bh)
                    if max_mid_wall >= 0.70:
                        continue

                # Require dark interior overall and across middle third (sliced strictly over [by1..by2])
                row_dark = (dark_csum[by1 : by2 + 1, ix2] - dark_csum[by1 : by2 + 1, ix1]) / float(iw)
                interior_dark = float(row_dark.mean())
                if interior_dark < 0.65:
                    continue
                t1 = max(1, bh // 3)
                t2 = max(2, (2 * bh) // 3)
                mid_dark = float(row_dark[t1:t2].mean())
                if mid_dark < 0.68:
                    continue

                # Check for horizontal frame lines (top border, divider, or bottom border) spanning >= 60% of width
                row_hedge = (hy_csum[by1 : by2 + 1, ix2] - hy_csum[by1 : by2 + 1, ix1]) / float(iw)
                strong_hlines = int((row_hedge >= 0.60).sum())
                if strong_hlines < 2:
                    continue

                # Check that interior actually contains bright text/icons (not an empty black rectangle!)
                interior_patch = maxc[by1 : by2 + 1, ix1:ix2]
                text_frac = float((interior_patch > 110).mean())
                if text_frac < 0.025 or text_frac > 0.45:
                    continue

                # Score combines bilateral border continuity, horizontal frame evidence, interior darkness,
                # vertical completeness, and healthy text density so an almost-empty dark footer sub-slice
                # cannot outscore the full enclosing tooltip (which has a brighter icon/title header).
                dark_score = 1.5 * min(interior_dark, 0.78)
                height_score = 0.65 * min(1.0, (bh * ds) / (600.0 * scale))
                text_score = 0.40 * min(1.0, text_frac / 0.07)
                score = (
                    2.0 * min(left_cont, right_cont)
                    + 1.0 * (left_cont + right_cont) / 2.0
                    + dark_score
                    + min(1.0, strong_hlines / 8.0)
                    + height_score
                    + text_score
                )
                if score < 4.50:
                    continue
                raw_candidates.append((score, x1 * ds, by1 * ds, x2 * ds, by2 * ds))

    if not raw_candidates:
        return []

    # Sort best-first and apply horizontal NMS so we keep distinct tooltips (e.g. Compare View side-by-side)
    raw_candidates.sort(key=lambda t: t[0], reverse=True)
    selected: list[tuple[float, int, int, int, int]] = []
    for cand in raw_candidates:
        _, x1, y1, x2, y2 = cand
        overlaps = False
        for _, sx1, sy1, sx2, sy2 in selected:
            inter_x = max(0, min(x2, sx2) - max(x1, sx1))
            min_w = max(1, min(x2 - x1, sx2 - sx1))
            if inter_x / min_w > 0.30:
                overlaps = True
                break
        if not overlaps:
            selected.append(cand)
            if len(selected) >= max_tooltips:
                break

    # Sort left-to-right for deterministic output
    selected.sort(key=lambda t: t[1])

    pad = int(round(4 * scale))
    results: list[DetectedTooltip] = []
    for score, x1, y1, x2, y2 in selected:
        px1 = max(0, x1 - pad)
        py1 = max(0, y1 - pad)
        px2 = min(w, x2 + pad)
        py2 = min(h, y2 + pad)
        crop = img[py1:py2, px1:px2].copy()
        rarity = _classify_rarity_from_header(crop)
        # Heuristic: EQUIPPED banner is a light-grey LOW-SATURATION metallic bar (rejects bright grass/scenery)
        top_band = crop[: min(crop.shape[0], int(round(42 * scale))), :]
        is_equipped = False
        if top_band.size > 0:
            tb_hsv = cv2.cvtColor(top_band, cv2.COLOR_BGR2HSV)
            is_equipped = bool(float(top_band.mean()) > 65.0 and float(tb_hsv[:, :, 1].mean()) < 28.0)
        results.append(
            DetectedTooltip(
                box=TooltipBox(px1, py1, px2, py2),
                crop=crop,
                score=round(score, 3),
                is_equipped=is_equipped,
                rarity_hint=rarity,
            )
        )
    return results


def detect_tooltips(
    image_bgr: np.ndarray | None,
    mode: DetectMode = "auto",
    cursor_pos: tuple[int, int] | None = None,
    max_tooltips: int = 2,
) -> DetectionResult:
    """Detect Diablo IV item tooltip(s) in a screenshot or return cropped fallback cleanly."""
    t0 = time.perf_counter()

    if image_bgr is None or image_bgr.size == 0:
        return DetectionResult(
            found=False,
            mode_used=mode,
            failure_reason="Input image is empty or could not be decoded.",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    h, w = image_bgr.shape[:2]
    if h < 100 or w < 100:
        return DetectionResult(
            found=False,
            mode_used=mode,
            failure_reason=f"Input image is too small ({w}x{h}) to contain a Diablo IV tooltip.",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    use_cropped = mode == "cropped" or (mode == "auto" and _is_likely_cropped(image_bgr))
    if use_cropped:
        rarity = _classify_rarity_from_header(image_bgr)
        crop_scale = max(1.0, w / 385.0)
        top_band = image_bgr[: min(h, int(round(42 * crop_scale))), :]
        is_equipped = bool(top_band.size > 0 and float(top_band.mean()) > 55.0)
        tt = DetectedTooltip(
            box=TooltipBox(0, 0, w, h),
            crop=image_bgr.copy(),
            score=1.0,
            is_equipped=is_equipped,
            rarity_hint=rarity,
        )
        return DetectionResult(
            found=True,
            tooltips=[tt],
            mode_used="cropped",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    tooltips = _detect_fullscreen_candidates(
        image_bgr, cursor_pos=cursor_pos, max_tooltips=max_tooltips
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if not tooltips:
        return DetectionResult(
            found=False,
            mode_used="fullscreen",
            failure_reason="No Diablo IV item tooltip frame detected in screenshot.",
            elapsed_ms=elapsed_ms,
        )

    return DetectionResult(
        found=True,
        tooltips=tooltips,
        mode_used="fullscreen",
        elapsed_ms=elapsed_ms,
    )
