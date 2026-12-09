from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QWidget,
)

from d4companion.builds import (
    BuildProfile,
    ParagonBoardSpec,
    ParagonBoardViewModel,
    build_paragon_board_view,
)
from d4companion.builds.paragon_planner import PARAGON_GRID_SIZE
from d4companion.live.win32_window import set_window_click_through
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.state import ProgressStore

_DIR_ARROWS = {"top": "▲", "bottom": "▼", "left": "◀", "right": "▶"}
_OVERLAY_PAD_PX = 18.0


@dataclass(frozen=True)
class CalibrationAnchor:
    """One unmistakable visual landmark on a rotated 21x21 Paragon board used for 2-point click alignment."""

    xy: tuple[int, int]
    kind: str  # "start" | "entry_gate" | "socket" | "legendary" | "exit_gate" | "gate" | "node"
    label_tr: str
    label_en: str
    hint_tr: str
    hint_en: str
    color_hex: str

    def label(self, lang: str = "en") -> str:
        return self.label_tr if lang == "tr" else self.label_en

    def hint(self, lang: str = "en") -> str:
        return self.hint_tr if lang == "tr" else self.hint_en


def _gate_side_labels(xy: tuple[int, int]) -> tuple[str, str]:
    gx, gy = xy
    if gy <= 1:
        return "Üst", "Top"
    if gy >= PARAGON_GRID_SIZE - 2:
        return "Alt", "Bottom"
    if gx <= 1:
        return "Sol", "Left"
    if gx >= PARAGON_GRID_SIZE - 2:
        return "Sağ", "Right"
    return "", ""


def pick_calibration_anchors(vm: ParagonBoardViewModel) -> tuple[CalibrationAnchor, CalibrationAnchor]:
    """Select the 2 clearest, well-separated landmarks on this rotated Paragon board for 2-click alignment."""
    # Point 1: Starting Node (Board 1) or Entry Gate (Board 2+)
    if vm.start_xy is not None:
        a1 = CalibrationAnchor(
            xy=vm.start_xy,
            kind="start",
            label_tr="Başlangıç Düğümü",
            label_en="Starting Node",
            hint_tr="Tahtanın ortasındaki parlak başlangıç yıldızı",
            hint_en="Glowing starting node on Board 1",
            color_hex="#ffe169",
        )
    elif vm.entry_xy is not None:
        s_tr, s_en = _gate_side_labels(vm.entry_xy)
        a1 = CalibrationAnchor(
            xy=vm.entry_xy,
            kind="entry_gate",
            label_tr=f"{s_tr} Giriş Kapısı".strip(),
            label_en=f"{s_en} Entry Gate".strip(),
            hint_tr="Bu tahtayı bağladığın kenar kapı düğümü",
            hint_en="Board attachment gate where you entered this board",
            color_hex="#2ecc71",
        )
    elif vm.socket_xy is not None:
        a1 = CalibrationAnchor(
            xy=vm.socket_xy,
            kind="socket",
            label_tr="Glyph Yuvası",
            label_en="Glyph Socket",
            hint_tr="Kırmızı çerçeveli Glyph soketi",
            hint_en="Red-bordered Glyph Socket",
            color_hex="#ff5e57",
        )
    elif vm.gate_dirs:
        g0 = next(iter(vm.gate_dirs.keys()))
        s_tr, s_en = _gate_side_labels(g0)
        a1 = CalibrationAnchor(
            xy=g0,
            kind="gate",
            label_tr=f"{s_tr} Kapı".strip(),
            label_en=f"{s_en} Gate".strip(),
            hint_tr="Kenardaki tahta bağlantı kapısı",
            hint_en="Edge board attachment gate",
            color_hex="#2ecc71",
        )
    else:
        a1 = CalibrationAnchor(
            xy=(10, 14),
            kind="node",
            label_tr="Alt Merkez Düğüm",
            label_en="Lower Center Node",
            hint_tr="İşaretli referans düğüm",
            hint_en="Highlighted reference node",
            color_hex="#ffe169",
        )

    def _dist(p: tuple[int, int], q: tuple[int, int]) -> float:
        return math.hypot(p[0] - q[0], p[1] - q[1])

    # Candidate list for Point 2 in order of in-game visual unmistakability
    candidates: list[CalibrationAnchor] = []
    if vm.socket_xy is not None and vm.socket_xy != a1.xy:
        glyph_bit = f" ({vm.board.glyph})" if vm.board.glyph else ""
        candidates.append(
            CalibrationAnchor(
                xy=vm.socket_xy,
                kind="socket",
                label_tr=f"Glyph Yuvası{glyph_bit}",
                label_en=f"Glyph Socket{glyph_bit}",
                hint_tr="Kırmızı çerçeveli büyük Glyph yuvasının tam ortası",
                hint_en="Center of the large red-bordered Glyph Socket",
                color_hex="#ff5e57",
            )
        )
    if vm.legendary_xy is not None and vm.legendary_xy != a1.xy:
        leg_bit = f" ({vm.legendary_name})" if vm.legendary_name else ""
        candidates.append(
            CalibrationAnchor(
                xy=vm.legendary_xy,
                kind="legendary",
                label_tr=f"Legendary Düğüm{leg_bit}",
                label_en=f"Legendary Node{leg_bit}",
                hint_tr="Büyük altın/turuncu Legendary düğümün tam ortası",
                hint_en="Center of the large golden Legendary Node",
                color_hex="#f39c12",
            )
        )
    for eg in vm.exit_gates:
        if eg != a1.xy:
            s_tr, s_en = _gate_side_labels(eg)
            candidates.append(
                CalibrationAnchor(
                    xy=eg,
                    kind="exit_gate",
                    label_tr=f"{s_tr} Çıkış Kapısı".strip(),
                    label_en=f"{s_en} Exit Gate".strip(),
                    hint_tr="Sonraki tahtaya geçiş kapısının tam ortası",
                    hint_en="Center of the exit Board Attachment Gate",
                    color_hex="#2ecc71",
                )
            )
    for g in sorted(vm.gate_dirs.keys(), key=lambda pt: _dist(pt, a1.xy), reverse=True):
        if g != a1.xy and all(c.xy != g for c in candidates):
            s_tr, s_en = _gate_side_labels(g)
            candidates.append(
                CalibrationAnchor(
                    xy=g,
                    kind="gate",
                    label_tr=f"{s_tr} Kapı".strip(),
                    label_en=f"{s_en} Gate".strip(),
                    hint_tr="Kenar tahta kapısının tam ortası",
                    hint_en="Center of the edge board gate",
                    color_hex="#2ecc71",
                )
            )

    # Prefer the highest-priority unmistakable landmark at least 5 tiles away from Point 1
    chosen_a2 = next((c for c in candidates if _dist(c.xy, a1.xy) >= 5.0), None)
    if chosen_a2 is None:
        chosen_a2 = next((c for c in candidates if _dist(c.xy, a1.xy) >= 2.5), None)
    if chosen_a2 is None and vm.allocated:
        far = max(vm.allocated, key=lambda pt: _dist(pt, a1.xy))
        chosen_a2 = CalibrationAnchor(
            xy=far,
            kind="node",
            label_tr="Uç Düğüm",
            label_en="Far Node",
            hint_tr="Mini haritada işaretli uzak düğüm",
            hint_en="Highlighted far node on mini-map",
            color_hex="#5dade2",
        )
    if chosen_a2 is None:
        chosen_a2 = CalibrationAnchor(
            xy=(10, 0) if a1.xy != (10, 0) else (10, 20),
            kind="gate",
            label_tr="Üst Kapı",
            label_en="Top Gate",
            hint_tr="Tahtanın üst bağlantı kapısı",
            hint_en="Top board gate",
            color_hex="#2ecc71",
        )
    return a1, chosen_a2


def solve_board_rect_from_two_points(
    g1: tuple[int, int],
    p1: tuple[float, float],
    g2: tuple[int, int],
    p2: tuple[float, float],
    *,
    pad: float = _OVERLAY_PAD_PX,
) -> tuple[int, int, int, float] | None:
    """Compute exact global canvas `(win_x, win_y, win_size, cell_px)` from 2 clicked landmark centers.

    Uses signed isotropic least-squares projection along the axis-aligned grid vector `(g2 - g1)` so
    minor perpendicular click jitter is automatically cancelled and reversed/wrong-rotation clicks
    are cleanly rejected (returns `None`).
    """
    dgx = float(g2[0] - g1[0])
    dgy = float(g2[1] - g1[1])
    g_norm2 = dgx * dgx + dgy * dgy
    if g_norm2 < 1.0:
        return None

    dpx = float(p2[0] - p1[0])
    dpy = float(p2[1] - p1[1])
    p_dist = math.hypot(dpx, dpy)
    if p_dist < 18.0:
        return None

    # Signed least-squares cell pitch (immune to perpendicular jitter)
    cell = (dpx * dgx + dpy * dgy) / g_norm2
    if cell < 12.0 or cell > 180.0:
        return None

    # Reject clicks whose angle is wildly inconsistent with the expected board rotation (e.g. rotated wrong in-game)
    g_dist = math.sqrt(g_norm2)
    perp_err = abs(dpx * dgy - dpy * dgx) / g_dist
    if perp_err > max(cell * 2.5, p_dist * 0.45):
        return None

    ox1 = float(p1[0]) - (float(g1[0]) + 0.5) * cell
    oy1 = float(p1[1]) - (float(g1[1]) + 0.5) * cell
    ox2 = float(p2[0]) - (float(g2[0]) + 0.5) * cell
    oy2 = float(p2[1]) - (float(g2[1]) + 0.5) * cell
    ox = 0.5 * (ox1 + ox2)
    oy = 0.5 * (oy1 + oy2)

    side = cell * float(PARAGON_GRID_SIZE)
    win_size = max(280, min(3800, int(round(side + 2.0 * pad))))
    win_x = int(round(ox - pad))
    win_y = int(round(oy - pad))
    return win_x, win_y, win_size, cell


def _diamond_polygon(cx: float, cy: float, r: float) -> QPolygonF:
    return QPolygonF(
        [
            QPointF(cx, cy - r),
            QPointF(cx + r, cy),
            QPointF(cx, cy + r),
            QPointF(cx - r, cy),
        ]
    )


def draw_paragon_board(
    painter: QPainter,
    rect: QRectF,
    vm: ParagonBoardViewModel | None,
    *,
    overlay_mode: bool = False,
    locked: bool = True,
    show_waypoints: bool = True,
    hover_xy: tuple[int, int] | None = None,
    lang: str = "en",
) -> tuple[float, float, float]:
    """Render a crisp 21x21 Diablo IV Paragon board (shared by F5 interactive panel & transparent game overlay).

    Returns ``(origin_x, origin_y, cell_size)`` for hit-testing hover coordinates.
    """
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    pad = 14.0 if not overlay_mode else 18.0
    side = max(42.0, min(rect.width(), rect.height()) - 2.0 * pad)
    cell = side / float(PARAGON_GRID_SIZE)
    ox = rect.left() + (rect.width() - side) / 2.0
    oy = rect.top() + (rect.height() - side) / 2.0

    # 1. Background / Alignment Frame
    if not overlay_mode:
        painter.fillRect(rect, QColor("#110e0c"))
        painter.setPen(QPen(QColor("#3f352b"), 1.2))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1.5, -1.5), 8, 8)
    elif not locked:
        # Translucent alignment frame so player can snap grid directly over Diablo IV's Paragon board
        board_box = QRectF(ox, oy, side, side)
        painter.setBrush(QColor(14, 12, 10, 68))
        painter.setPen(QPen(QColor(232, 196, 116, 215), 2.0, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(board_box, 8, 8)

        # Crisp corner L-brackets + center crosshairs to make aligning 1-second effortless
        bracket = max(14.0, cell * 1.1)
        painter.setPen(QPen(QColor("#ffd66b"), 3.0))
        l, t, r, b = board_box.left(), board_box.top(), board_box.right(), board_box.bottom()
        for (px, py, dx, dy) in (
            (l, t, 1, 1),
            (r, t, -1, 1),
            (l, b, 1, -1),
            (r, b, -1, -1),
        ):
            painter.drawLine(QPointF(px, py), QPointF(px + dx * bracket, py))
            painter.drawLine(QPointF(px, py), QPointF(px, py + dy * bracket))

        # Faint 21x21 center axis crosshairs (aligned directly with the 4 Board Gates!)
        mid_x = ox + 10.5 * cell
        mid_y = oy + 10.5 * cell
        painter.setPen(QPen(QColor(46, 204, 113, 90), 1.0, Qt.PenStyle.DotLine))
        painter.drawLine(QPointF(mid_x, oy), QPointF(mid_x, oy + side))
        painter.drawLine(QPointF(ox, mid_y), QPointF(ox + side, mid_y))

    if vm is None:
        if not overlay_mode:
            painter.setPen(QColor("#8c8276"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Paragon Verisi Yok" if lang == "tr" else "No Paragon Board")
        return ox, oy, cell

    def _center(gx: int, gy: int) -> QPointF:
        return QPointF(ox + (gx + 0.5) * cell, oy + (gy + 0.5) * cell)

    # 2. Glyph 4-Tile Radius Zone (Diamond/Box around Socket)
    if vm.socket_xy is not None:
        sx, sy = vm.socket_xy
        rx = ox + max(0, sx - 4) * cell
        ry = oy + max(0, sy - 4) * cell
        rx2 = ox + min(PARAGON_GRID_SIZE, sx + 5) * cell
        ry2 = oy + min(PARAGON_GRID_SIZE, sy + 5) * cell
        rad_rect = QRectF(rx, ry, rx2 - rx, ry2 - ry)
        alpha_fill = 16 if overlay_mode else 26
        alpha_stroke = 115 if (overlay_mode and locked) else 155
        painter.setPen(QPen(QColor(235, 77, 75, alpha_stroke), 1.3, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(235, 77, 75, alpha_fill))
        painter.drawRoundedRect(rad_rect, 4, 4)

    # 3. Unallocated Board Silhouette Tiles (ONLY real tiles on this Diablo IV board — zero void noise!)
    draw_silhouette = (not overlay_mode) or (not locked)
    if draw_silhouette:
        if vm.has_real_layout:
            for (gx, gy), code in vm.tiles.items():
                if (gx, gy) in vm.allocated:
                    continue
                c = _center(gx, gy)
                if code == "S":
                    continue  # Drawn below as socket
                elif code == "L":
                    r_sz = cell * 0.34
                    painter.setPen(QPen(QColor(175, 118, 42, 145 if not overlay_mode else 120), 1.2))
                    painter.setBrush(QColor(82, 54, 18, 125 if not overlay_mode else 45))
                    painter.drawRect(QRectF(c.x() - r_sz, c.y() - r_sz, 2 * r_sz, 2 * r_sz))
                elif code == "R":
                    r_sz = cell * 0.30
                    painter.setPen(QPen(QColor(82, 132, 170, 150 if not overlay_mode else 120), 1.1))
                    painter.setBrush(QColor(34, 54, 72, 155 if not overlay_mode else 45))
                    painter.drawEllipse(c, r_sz, r_sz)
                elif code == "G":
                    r_sz = cell * 0.32
                    painter.setPen(QPen(QColor(46, 204, 113, 150), 1.4))
                    painter.setBrush(QColor(30, 74, 48, 130 if not overlay_mode else 60))
                    painter.drawPolygon(_diamond_polygon(c.x(), c.y(), r_sz))
                elif code == "M":
                    r_sz = cell * 0.22
                    painter.setPen(QPen(QColor(72, 108, 156, 130 if not overlay_mode else 95), 1.0))
                    painter.setBrush(QColor(32, 46, 68, 150 if not overlay_mode else 35))
                    painter.drawPolygon(_diamond_polygon(c.x(), c.y(), r_sz))
                else:
                    # Normal unallocated real tile
                    r_sz = max(1.6, cell * 0.17)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(60, 52, 44, 185 if not overlay_mode else 80))
                    painter.drawEllipse(c, r_sz, r_sz)
        else:
            # Fallback faint reference grid when board layout isn't bundled
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(46, 40, 34, 120 if not overlay_mode else 55))
            r_dot = max(1.1, cell * 0.11)
            for gy in range(PARAGON_GRID_SIZE):
                for gx in range(PARAGON_GRID_SIZE):
                    if (gx, gy) not in vm.allocated:
                        painter.drawEllipse(_center(gx, gy), r_dot, r_dot)

    # 4. Glowing Connected Path Beams (connects adjacent allocated nodes into a clear visual road!)
    # In overlay_mode, trim both line ends at each hollow ring's outer edge so the real in-game node center stays 100% clear!
    if vm.edges:
        outer_w = max(3.6, cell * 0.24)
        inner_w = max(1.8, cell * 0.11)
        glow_pen = QPen(
            QColor(255, 205, 92, 95 if overlay_mode else 80),
            outer_w,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        core_pen = QPen(
            QColor(255, 224, 130, 215 if overlay_mode else 230),
            inner_w,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        segments: list[tuple[QPointF, QPointF]] = []
        trim = cell * 0.34 if overlay_mode else 0.0
        for (x1, y1), (x2, y2) in vm.edges:
            p1, p2 = _center(x1, y1), _center(x2, y2)
            if trim > 0.0:
                dx = p2.x() - p1.x()
                dy = p2.y() - p1.y()
                dist = math.hypot(dx, dy)
                if dist > 2.0 * trim:
                    ux, uy = dx / dist, dy / dist
                    p1 = QPointF(p1.x() + ux * trim, p1.y() + uy * trim)
                    p2 = QPointF(p2.x() - ux * trim, p2.y() - uy * trim)
                else:
                    continue
            segments.append((p1, p2))
        painter.setPen(glow_pen)
        for p1, p2 in segments:
            painter.drawLine(p1, p2)
        painter.setPen(core_pen)
        for p1, p2 in segments:
            painter.drawLine(p1, p2)

    # 5. Allocated Nodes + Key Special Nodes (Socket, Legendary, Rares, Gates, Start)
    # In overlay_mode, draw HOLLOW glowing reticles so the real in-game Diablo IV node stays 100% visible inside!
    special_coords: set[tuple[int, int]] = set()
    if vm.socket_xy:
        special_coords.add(vm.socket_xy)
    if vm.legendary_xy:
        special_coords.add(vm.legendary_xy)
    if vm.start_xy:
        special_coords.add(vm.start_xy)
    special_coords.update(vm.gate_dirs.keys())

    # 5a. Regular & Magic & Rare allocated nodes
    for gx, gy in vm.allocated:
        if (gx, gy) in special_coords:
            continue
        c = _center(gx, gy)
        code = vm.tiles.get((gx, gy), "N")
        is_rare = (code == "R") or ((gx, gy) in vm.rare_names_xy)
        is_magic = code == "M"

        if is_rare:
            r_sz = cell * (0.41 if overlay_mode else 0.36)
            if overlay_mode:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(72, 205, 255, 110), max(3.6, cell * 0.16)))
                painter.drawEllipse(c, r_sz, r_sz)
                painter.setPen(QPen(QColor("#5cd6ff"), max(2.0, cell * 0.09)))
                painter.drawEllipse(c, r_sz, r_sz)
            else:
                painter.setPen(QPen(QColor("#a8e6ff"), 1.5))
                painter.setBrush(QColor("#2c97df"))
                painter.drawEllipse(c, r_sz, r_sz)
        elif is_magic:
            r_sz = cell * (0.35 if overlay_mode else 0.29)
            if overlay_mode:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#92d7ff"), max(2.0, cell * 0.085)))
                painter.drawPolygon(_diamond_polygon(c.x(), c.y(), r_sz))
            else:
                painter.setPen(QPen(QColor("#cfe9ff"), 1.2))
                painter.setBrush(QColor("#59a8e6"))
                painter.drawPolygon(_diamond_polygon(c.x(), c.y(), r_sz))
        else:
            r_sz = cell * (0.32 if overlay_mode else 0.25)
            if overlay_mode:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(255, 210, 95, 100), max(3.2, cell * 0.14)))
                painter.drawEllipse(c, r_sz, r_sz)
                painter.setPen(QPen(QColor("#ffe082"), max(1.8, cell * 0.08)))
                painter.drawEllipse(c, r_sz, r_sz)
            else:
                painter.setPen(QPen(QColor("#fff0be"), 1.0))
                painter.setBrush(QColor("#e8c474"))
                painter.drawEllipse(c, r_sz, r_sz)

    # 5b. Board Gates (always visible on unlocked overlay & F5 panel; allocated gates always bright!)
    for gxy, gdir in vm.gate_dirs.items():
        is_alloc = gxy in vm.allocated
        if overlay_mode and locked and not is_alloc:
            continue
        c = _center(gxy[0], gxy[1])
        r_sz = cell * (0.45 if is_alloc else 0.34)
        poly = _diamond_polygon(c.x(), c.y(), r_sz)
        if overlay_mode:
            painter.setBrush(QColor(46, 204, 113, 40 if is_alloc else 20))
            painter.setPen(QPen(QColor("#2ecc71" if is_alloc else "#56a678"), 2.6 if is_alloc else 1.6))
            painter.drawPolygon(poly)
        else:
            painter.setPen(QPen(QColor("#b8ffd3" if is_alloc else "#4f7c60"), 1.6))
            painter.setBrush(QColor("#27ae60" if is_alloc else "#234230"))
            painter.drawPolygon(poly)

        # Draw crisp directional arrow on allocated / active gates
        if is_alloc or not locked:
            arrow = _DIR_ARROWS.get(gdir, "")
            if arrow:
                afont = QFont("Segoe UI", max(7, int(cell * 0.36)), QFont.Weight.Bold)
                painter.setFont(afont)
                painter.setPen(QColor("#ffffff" if is_alloc else "#8be0ac"))
                painter.drawText(QRectF(c.x() - cell * 0.5, c.y() - cell * 0.5, cell, cell), Qt.AlignmentFlag.AlignCenter, arrow)

    # 5c. Start Node (Board 1 origin)
    if vm.start_xy is not None:
        c = _center(vm.start_xy[0], vm.start_xy[1])
        r_sz = cell * 0.42
        painter.setPen(QPen(QColor("#ffffff"), 2.2))
        painter.setBrush(QColor(245, 224, 165, 55 if overlay_mode else 220))
        painter.drawPolygon(_diamond_polygon(c.x(), c.y(), r_sz))

    # 5d. Legendary Node
    if vm.legendary_xy is not None:
        is_alloc = vm.legendary_xy in vm.allocated
        if is_alloc or not (overlay_mode and locked):
            c = _center(vm.legendary_xy[0], vm.legendary_xy[1])
            r_sz = cell * (0.46 if is_alloc else 0.38)
            lrect = QRectF(c.x() - r_sz, c.y() - r_sz, 2 * r_sz, 2 * r_sz)
            if overlay_mode:
                painter.setBrush(QColor(255, 159, 26, 38 if is_alloc else 18))
                painter.setPen(QPen(QColor(255, 159, 26, 125), max(4.2, cell * 0.18)))
                painter.drawRoundedRect(lrect, 3, 3)
                painter.setPen(QPen(QColor("#ffb142" if is_alloc else "#9a6b28"), 2.4))
                painter.drawRoundedRect(lrect, 3, 3)
            else:
                painter.setPen(QPen(QColor("#ffe2a8" if is_alloc else "#94682b"), 2.0))
                painter.setBrush(QColor("#ff9f1a" if is_alloc else "#5e3e12"))
                painter.drawRoundedRect(lrect, 3, 3)

    # 5e. Glyph Socket (bright crimson target ring + floating Glyph name pill!)
    if vm.socket_xy is not None:
        c = _center(vm.socket_xy[0], vm.socket_xy[1])
        r_sz = cell * 0.48
        if overlay_mode:
            painter.setBrush(QColor(255, 71, 87, 36))
            painter.setPen(QPen(QColor(255, 71, 87, 130), max(4.4, cell * 0.19)))
            painter.drawEllipse(c, r_sz, r_sz)
            painter.setPen(QPen(QColor("#ff5252"), 2.5))
            painter.drawEllipse(c, r_sz, r_sz)
        else:
            painter.setPen(QPen(QColor("#ff9e9e"), 2.0))
            painter.setBrush(QColor("#d93829"))
            painter.drawEllipse(c, r_sz, r_sz)

        # Compact Glyph name badge right beneath the socket (never covers socket center!)
        if vm.board.glyph:
            gfont = QFont("Segoe UI", max(8, int(cell * 0.34)), QFont.Weight.Bold)
            painter.setFont(gfont)
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(vm.board.glyph) + 12
            th = fm.height() + 4
            bx = max(ox + 2, min(c.x() - tw / 2.0, ox + side - tw - 2))
            by = min(oy + side - th - 2, c.y() + r_sz + 3)
            pill = QRectF(bx, by, tw, th)
            painter.setPen(QPen(QColor("#ff5252"), 1.2))
            painter.setBrush(QColor(20, 14, 14, 215))
            painter.drawRoundedRect(pill, 4, 4)
            painter.setPen(QColor("#ffd0cc"))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, vm.board.glyph)

    # 6. Numbered Ctrl+Click Waypoint Badges (1, 2, 3, ...) offset to upper-right corner so node center stays clear!
    if show_waypoints and vm.waypoints:
        badge_r = max(7.0, min(12.0, cell * 0.34))
        wfont = QFont("Segoe UI", max(7, int(badge_r * 0.95)), QFont.Weight.Bold)
        painter.setFont(wfont)
        for wp in vm.waypoints:
            c = _center(wp.x, wp.y)
            bx = c.x() + cell * 0.34
            by = c.y() - cell * 0.34
            bc = QPointF(bx, by)
            border_col = (
                QColor("#ff5252")
                if wp.kind == "socket"
                else (
                    QColor("#ffb142")
                    if wp.kind == "legendary"
                    else (
                        QColor("#2ecc71")
                        if wp.kind == "exit_gate"
                        else (QColor("#5cd6ff") if wp.kind == "rare" else QColor("#ffe082"))
                    )
                )
            )
            painter.setPen(QPen(border_col, 1.5))
            painter.setBrush(QColor(16, 13, 11, 232))
            painter.drawEllipse(bc, badge_r, badge_r)
            painter.setPen(QColor("#fff8e7"))
            painter.drawText(
                QRectF(bx - badge_r, by - badge_r, 2 * badge_r, 2 * badge_r),
                Qt.AlignmentFlag.AlignCenter,
                str(wp.order),
            )

    # 7. Interactive Hover Selection Ring (F5 Panel)
    if not overlay_mode and hover_xy is not None:
        hx, hy = hover_xy
        if 0 <= hx < PARAGON_GRID_SIZE and 0 <= hy < PARAGON_GRID_SIZE:
            c = _center(hx, hy)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#ffffff"), 2.0))
            painter.drawRoundedRect(QRectF(c.x() - cell * 0.48, c.y() - cell * 0.48, cell * 0.96, cell * 0.96), 4, 4)

    # 8. Alignment Tip Pill when Unlocked in Overlay Mode
    if overlay_mode and not locked:
        tip = (
            "Üst çubuktan '🎯 2 Noktayla Hizala'ya bas → 2 tıkla tahtaya milimetrik oturt!"
            if lang == "tr"
            else "Click '🎯 2-Point Align' on the top bar → 2 clicks snap exactly onto your board!"
        )
        tfont = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        painter.setFont(tfont)
        fm = painter.fontMetrics()
        tw = min(rect.width() - 24, fm.horizontalAdvance(tip) + 22)
        th = fm.height() + 10
        trect = QRectF(rect.left() + (rect.width() - tw) / 2.0, rect.bottom() - th - 4, tw, th)
        painter.setPen(QPen(QColor("#cfa254"), 1.2))
        painter.setBrush(QColor(18, 15, 13, 228))
        painter.drawRoundedRect(trect, 6, 6)
        painter.setPen(QColor("#f6e7c6"))
        painter.drawText(trect, Qt.AlignmentFlag.AlignCenter, tip)

    return ox, oy, cell


class ParagonTwoPointCalibrator(QWidget):
    """Full-monitor translucent crosshair overlay that captures 2 landmark clicks to snap the board pixel-exact."""

    def __init__(
        self,
        *,
        on_calibrated: Callable[[int, int, int, float], None],
        on_cancelled: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._on_calibrated = on_calibrated
        self._on_cancelled = on_cancelled
        self._vm: ParagonBoardViewModel | None = None
        self._anchors: tuple[CalibrationAnchor, CalibrationAnchor] | None = None
        self._lang: str = "en"
        self._step: int = 0  # 0 = waiting for point 1, 1 = waiting for point 2
        self._p1_global: tuple[float, float] | None = None
        self._p1_local: QPointF | None = None
        self._mouse_local: QPointF | None = None
        self._error_msg: str = ""

    @property
    def step(self) -> int:
        return self._step

    @property
    def anchors(self) -> tuple[CalibrationAnchor, CalibrationAnchor] | None:
        return self._anchors

    def begin(
        self,
        vm: ParagonBoardViewModel,
        *,
        lang: str = "en",
        target_screen_pos: QPoint | None = None,
    ) -> None:
        self._vm = vm
        self._anchors = pick_calibration_anchors(vm)
        self._lang = lang
        self._step = 0
        self._p1_global = None
        self._p1_local = None
        self._mouse_local = None
        self._error_msg = ""

        # ALWAYS cover Monitor 1 (Primary/Game monitor) where Diablo IV runs, even when triggered from Monitor 2!
        screen = QGuiApplication.primaryScreen()
        if screen is None and target_screen_pos is not None:
            screen = QGuiApplication.screenAt(target_screen_pos)
        if screen is None:
            screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is not None:
            geo = screen.geometry()
            self.setGeometry(geo)
        else:
            self.setGeometry(0, 0, 1920, 1080)

        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.update()

    def cancel(self) -> None:
        self._step = 0
        self._p1_global = None
        self._p1_local = None
        self._error_msg = ""
        self.hide()
        if self._on_cancelled:
            self._on_cancelled()

    def submit_global_click(self, gx: float, gy: float, local_pos: QPointF | None = None) -> bool:
        """Record a click at global screen coordinates `(gx, gy)`. Returns True once calibration completes."""
        if self._vm is None or self._anchors is None:
            return False

        a1, a2 = self._anchors
        if self._step == 0:
            self._p1_global = (float(gx), float(gy))
            self._p1_local = local_pos if local_pos is not None else QPointF(gx - self.x(), gy - self.y())
            self._step = 1
            self._error_msg = ""
            self.update()
            return False

        # Step 2: solve exact canvas rect
        assert self._p1_global is not None
        solved = solve_board_rect_from_two_points(a1.xy, self._p1_global, a2.xy, (float(gx), float(gy)))
        if solved is None:
            rot = self._vm.board.rotation
            self._error_msg = (
                f"⚠ Noktalar ters veya tahta dönüşü ({rot}°) farklı görünüyor — 1. noktadan tekrar tıkla!"
                if self._lang == "tr"
                else f"⚠ Points look reversed or board rotation ({rot}°) doesn't match — click Point 1 again!"
            )
            self._step = 0
            self._p1_global = None
            self._p1_local = None
            self.update()
            return False

        win_x, win_y, win_size, cell = solved
        self.hide()
        self._on_calibrated(win_x, win_y, win_size, cell)
        return True

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._mouse_local = event.position()
        self.update()
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            gp = event.globalPosition()
            self.submit_global_click(gp.x(), gp.y(), local_pos=event.position())
            event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def _draw_mini_anchor_preview(self, painter: QPainter, box: QRectF) -> None:
        """Draw a crisp 88x88 schematic showing the board silhouette + pulsing active anchor landmark."""
        painter.setPen(QPen(QColor("#524535"), 1.2))
        painter.setBrush(QColor(15, 13, 11, 240))
        painter.drawRoundedRect(box, 6, 6)
        if self._vm is None or self._anchors is None:
            return

        pad = 6.0
        side = min(box.width(), box.height()) - 2.0 * pad
        cell = side / float(PARAGON_GRID_SIZE)
        ox = box.left() + (box.width() - side) / 2.0
        oy = box.top() + (box.height() - side) / 2.0

        # Faint board silhouette
        painter.setPen(Qt.PenStyle.NoPen)
        for (tx, ty), code in self._vm.tiles.items():
            cx = ox + (tx + 0.5) * cell
            cy = oy + (ty + 0.5) * cell
            if code == "S":
                painter.setBrush(QColor(235, 77, 75, 160))
                r = max(2.2, cell * 0.55)
            elif code == "L":
                painter.setBrush(QColor(243, 156, 18, 175))
                r = max(2.0, cell * 0.48)
            elif code == "G":
                painter.setBrush(QColor(46, 204, 113, 165))
                r = max(2.0, cell * 0.48)
            elif (tx, ty) in self._vm.allocated:
                painter.setBrush(QColor(240, 198, 92, 130))
                r = max(1.2, cell * 0.32)
            else:
                painter.setBrush(QColor(125, 116, 106, 75))
                r = max(1.0, cell * 0.25)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        # Draw both anchors, highlighting the active step loudly!
        for idx, anc in enumerate(self._anchors):
            ax = ox + (anc.xy[0] + 0.5) * cell
            ay = oy + (anc.xy[1] + 0.5) * cell
            is_cur = idx == self._step
            is_done = idx < self._step
            if is_cur:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ffffff"), 2.0))
                painter.drawEllipse(QPointF(ax, ay), max(6.5, cell * 1.45), max(6.5, cell * 1.45))
                painter.setPen(QPen(QColor(anc.color_hex), 2.2))
                painter.setBrush(QColor(anc.color_hex))
                painter.drawEllipse(QPointF(ax, ay), max(3.2, cell * 0.72), max(3.2, cell * 0.72))
            elif is_done:
                painter.setPen(QPen(QColor("#2ecc71"), 1.6))
                painter.setBrush(QColor("#2ecc71"))
                painter.drawEllipse(QPointF(ax, ay), max(2.8, cell * 0.6), max(2.8, cell * 0.6))
            else:
                painter.setPen(QPen(QColor(anc.color_hex), 1.3))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QPointF(ax, ay), max(4.0, cell * 0.9), max(4.0, cell * 0.9))

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Barely-tinted wash so Diablo IV's Paragon board stays crystal clear underneath
        p.fillRect(self.rect(), QColor(8, 7, 6, 34))

        # Subtle live crosshair hairlines at cursor
        if self._mouse_local is not None:
            mx, my = self._mouse_local.x(), self._mouse_local.y()
            p.setPen(QPen(QColor(255, 224, 130, 80), 1.0, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(mx, 0), QPointF(mx, self.height()))
            p.drawLine(QPointF(0, my), QPointF(self.width(), my))
            p.setPen(QPen(QColor("#ffd66b"), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self._mouse_local, 12.0, 12.0)

        # Pin marker for Point 1 + live rubber-band connector to cursor
        if self._p1_local is not None:
            if self._mouse_local is not None:
                p.setPen(QPen(QColor(255, 214, 107, 170), 1.8, Qt.PenStyle.DashLine))
                p.drawLine(self._p1_local, self._mouse_local)
            p.setPen(QPen(QColor("#ffffff"), 2.2))
            p.setBrush(QColor("#2ecc71"))
            p.drawEllipse(self._p1_local, 8.0, 8.0)
            p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            p.drawText(
                QRectF(self._p1_local.x() - 8, self._p1_local.y() - 8, 16, 16),
                Qt.AlignmentFlag.AlignCenter,
                "1",
            )

        # Top-center floating instruction banner + 88x88 schematic preview
        if self._anchors is not None and self._vm is not None:
            cur_anc = self._anchors[self._step]
            step_num = self._step + 1
            is_tr = self._lang == "tr"
            title_txt = (
                f"ADIM {step_num}/2  —  Oyundaki \"{cur_anc.label('tr')}\" üzerine tıkla"
                if is_tr
                else f"STEP {step_num}/2  —  Click \"{cur_anc.label('en')}\" on your in-game board"
            )
            sub_txt = (
                f"{cur_anc.hint('tr')}   •   İptal: Sağ Tık veya ESC"
                if is_tr
                else f"{cur_anc.hint('en')}   •   Cancel: Right-Click or ESC"
            )
            rot_txt = (
                f"Tahta: {self._vm.board.name} ({self._vm.board.rotation}° döndürme)"
                if is_tr
                else f"Board: {self._vm.board.name} ({self._vm.board.rotation}° rotation)"
            )

            banner_w = min(self.width() - 48, 690)
            banner_h = 108 if not self._error_msg else 128
            bx = (self.width() - banner_w) / 2.0
            by = 28.0
            brect = QRectF(bx, by, banner_w, banner_h)

            p.setPen(QPen(QColor("#e8b654"), 2.0))
            p.setBrush(QColor(18, 15, 13, 240))
            p.drawRoundedRect(brect, 10, 10)

            mini_box = QRectF(bx + 12, by + 10, 88, 88)
            self._draw_mini_anchor_preview(p, mini_box)

            tx = bx + 114
            tw = banner_w - 126
            p.setPen(QColor("#cfa254"))
            p.setFont(QFont("Segoe UI", 9.5, QFont.Weight.DemiBold))
            p.drawText(QRectF(tx, by + 10, tw, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, rot_txt)

            p.setPen(QColor("#fff6de"))
            p.setFont(QFont("Segoe UI", 12.5, QFont.Weight.Bold))
            p.drawText(QRectF(tx, by + 32, tw, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title_txt)

            p.setPen(QColor("#b8afa2"))
            p.setFont(QFont("Segoe UI", 9.5))
            p.drawText(QRectF(tx, by + 62, tw, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub_txt)

            if self._error_msg:
                p.setPen(QColor("#ff8b80"))
                p.setFont(QFont("Segoe UI", 9.5, QFont.Weight.Bold))
                p.drawText(
                    QRectF(tx, by + 90, tw, 26),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    self._error_msg,
                )

        p.end()


class ParagonBoardOverlayCanvas(QWidget):
    """Frameless pure-transparent 21x21 Paragon board overlay projected directly onto Diablo IV's Paragon screen."""

    def __init__(
        self,
        *,
        on_geometry_changed: Callable[[], None] | None = None,
        on_scale_delta: Callable[[int], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._vm: ParagonBoardViewModel | None = None
        self._locked: bool = False
        self._show_waypoints: bool = True
        self._lang: str = "en"
        self._on_geometry_changed = on_geometry_changed
        self._on_scale_delta = on_scale_delta

        self._dragging: bool = False
        self._resizing: bool = False
        self._drag_offset = QPoint()
        self._resize_start_global = QPoint()
        self._resize_start_size: int = 720

    def set_state(
        self,
        vm: ParagonBoardViewModel | None,
        *,
        locked: bool,
        show_waypoints: bool,
        lang: str,
    ) -> None:
        self._vm = vm
        self._locked = locked
        self._show_waypoints = show_waypoints
        self._lang = lang
        self._apply_win32_click_through()
        self.update()

    def _apply_win32_click_through(self) -> None:
        try:
            hwnd = int(self.winId())
        except Exception:
            hwnd = 0
        if hwnd:
            set_window_click_through(hwnd, self._locked, exclude_from_capture=True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_win32_click_through()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        draw_paragon_board(
            p,
            QRectF(self.rect()),
            self._vm,
            overlay_mode=True,
            locked=self._locked,
            show_waypoints=self._show_waypoints,
            lang=self._lang,
        )
        p.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._locked or event.button() != Qt.MouseButton.LeftButton:
            return
        self._dragging = True
        self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._locked:
            return
        if self._dragging:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            if self._on_geometry_changed:
                self._on_geometry_changed()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._dragging = False
            if self._on_geometry_changed:
                self._on_geometry_changed()
            event.accept()

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self._locked:
            return
        delta = 18 if event.angleDelta().y() > 0 else -18
        if self._on_scale_delta:
            self._on_scale_delta(delta)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._locked:
            return
        step = 10 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1
        key = event.key()
        if key == Qt.Key.Key_Left:
            self.move(self.x() - step, self.y())
        elif key == Qt.Key.Key_Right:
            self.move(self.x() + step, self.y())
        elif key == Qt.Key.Key_Up:
            self.move(self.x(), self.y() - step)
        elif key == Qt.Key.Key_Down:
            self.move(self.x(), self.y() + step)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            if self._on_scale_delta:
                self._on_scale_delta(12)
        elif key == Qt.Key.Key_Minus:
            if self._on_scale_delta:
                self._on_scale_delta(-12)
        else:
            super().keyPressEvent(event)
            return
        if self._on_geometry_changed:
            self._on_geometry_changed()
        event.accept()


class ParagonGameOverlayController(QWidget):
    """Coordinated floating Control Toolbar + Click-Through 21x21 Transparent Board Overlay directly over Diablo IV."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        on_board_changed: Callable[[int], None] | None = None,
        on_closed: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.progress = progress
        self.lang = lang
        self._on_layout_changed = on_layout_changed
        self._on_board_changed = on_board_changed
        self._on_closed = on_closed

        self._build: BuildProfile | None = None
        self._board_idx: int = 0
        self._locked: bool = False
        self._show_waypoints: bool = True
        self._board_size: int = 740
        self._opacity_pct: int = 92
        self._applying_layout: bool = False
        self._has_saved_pos: bool = False
        self._dragging_bar: bool = False
        self._bar_drag_offset = QPoint()

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._emit_layout_saved)

        self.setStyleSheet(DESKTOP_THEME_QSS)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        # Frameless compact control bar pill (NEVER click-through so you can always lock/unlock/switch boards!)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        pill = QFrame()
        pill.setObjectName("card")
        pill.setStyleSheet(
            "QFrame#card { background: rgba(20, 17, 15, 240); border: 1.5px solid #cfa254; border-radius: 10px; }"
            "QPushButton { padding: 4px 8px; font-size: 11.5px; font-weight: 600; }"
        )
        bar = QHBoxLayout(pill)
        bar.setContentsMargins(10, 6, 10, 6)
        bar.setSpacing(6)
        outer.addWidget(pill)

        self._btn_prev = QPushButton("◀")
        self._btn_prev.setFixedWidth(30)
        self._btn_prev.clicked.connect(self._prev_board)
        bar.addWidget(self._btn_prev)

        self._lbl_board = QLabel("")
        self._lbl_board.setStyleSheet("color: #f6e7c6; font-size: 12px; font-weight: 700; padding: 0 4px;")
        bar.addWidget(self._lbl_board)

        self._btn_next = QPushButton("▶")
        self._btn_next.setFixedWidth(30)
        self._btn_next.clicked.connect(self._next_board)
        bar.addWidget(self._btn_next)

        # Hero 2-Point Click-to-Align button (replaces manual +/- scale & corner dragging!)
        self._btn_calibrate = QPushButton()
        self._btn_calibrate.setStyleSheet(
            "background: #5c4014; color: #ffe59e; border: 1.5px solid #e8b654; "
            "border-radius: 6px; padding: 4px 10px; font-weight: 700;"
        )
        self._btn_calibrate.clicked.connect(self.start_two_point_calibration)
        bar.addWidget(self._btn_calibrate)

        # 1-Click Next Board + Launch 2-Point Align immediately
        self._btn_next_align = QPushButton()
        self._btn_next_align.setStyleSheet(
            "background: #23384d; color: #c7e6ff; border: 1px solid #4e8fc2; "
            "border-radius: 6px; padding: 4px 8px; font-weight: 700;"
        )
        self._btn_next_align.clicked.connect(self.advance_and_calibrate)
        bar.addWidget(self._btn_next_align)

        self._btn_lock = QPushButton()
        self._btn_lock.clicked.connect(self.toggle_lock)
        bar.addWidget(self._btn_lock)

        self._btn_wp = QPushButton("①②③")
        self._btn_wp.setCheckable(True)
        self._btn_wp.setChecked(True)
        self._btn_wp.clicked.connect(self._toggle_waypoints)
        bar.addWidget(self._btn_wp)

        self._op_slider = QSlider(Qt.Orientation.Horizontal)
        self._op_slider.setRange(25, 100)
        self._op_slider.setValue(self._opacity_pct)
        self._op_slider.setFixedWidth(64)
        self._op_slider.valueChanged.connect(self._on_opacity_changed)
        bar.addWidget(self._op_slider)

        self._cb_done = QCheckBox("✓")
        self._cb_done.toggled.connect(self._on_done_toggled)
        bar.addWidget(self._cb_done)

        self._btn_close = QPushButton("✕")
        self._btn_close.setFixedWidth(28)
        self._btn_close.clicked.connect(self.hide_overlay)
        bar.addWidget(self._btn_close)

        # Coordinated transparent 21x21 board canvas & 2-point click calibrator
        self.canvas = ParagonBoardOverlayCanvas(
            on_geometry_changed=self._on_canvas_geometry_changed,
            on_scale_delta=self._adjust_scale,
        )
        self.calibrator = ParagonTwoPointCalibrator(
            on_calibrated=self._on_two_point_calibrated,
            on_cancelled=self._on_calibration_cancelled,
        )
        self._update_lock_button_style()
        self._apply_tooltips()

    @property
    def is_locked(self) -> bool:
        return self._locked

    @property
    def board_index(self) -> int:
        return self._board_idx

    def _apply_tooltips(self) -> None:
        if self.lang == "tr":
            self._btn_calibrate.setText("🎯 2 Noktayla Hizala")
            self._btn_calibrate.setToolTip(
                "Oyundaki 2 referans noktaya tıkla → konum ve zoom otomatik milimetrik hesaplanır (slider yok!)"
            )
            self._btn_next_align.setText("▶🎯 Sonraki & Hizala")
            self._btn_next_align.setToolTip(
                "Tek tıkla sonraki tahtaya geç ve hemen 2-nokta hizalamayı aç"
            )
            self._btn_wp.setToolTip("Numaralı Ctrl+Tık hedeflerini (①②③) aç/kapat")
            self._op_slider.setToolTip("Şeffaflık")
            self._cb_done.setToolTip("Bu tahtayı tamamlandı olarak işaretle")
            self._btn_close.setToolTip("Oyun üstü Paragon overlay'ini kapat")
        else:
            self._btn_calibrate.setText("🎯 2-Point Align")
            self._btn_calibrate.setToolTip(
                "Click 2 landmarks on your in-game board → auto-calculates exact position & zoom (no manual scale!)"
            )
            self._btn_next_align.setText("▶🎯 Next & Align")
            self._btn_next_align.setToolTip(
                "Switch to the next Paragon board and launch 2-point alignment in 1 click"
            )
            self._btn_wp.setToolTip("Toggle numbered Ctrl+Click waypoints (①②③)")
            self._op_slider.setToolTip("Overlay opacity")
            self._cb_done.setToolTip("Mark current board completed")
            self._btn_close.setToolTip("Close in-game Paragon overlay")

    def _update_lock_button_style(self) -> None:
        if self._locked:
            txt = "🔒 Kilitli" if self.lang == "tr" else "🔒 Locked"
            self._btn_lock.setText(txt)
            self._btn_lock.setToolTip(
                "Tıklama geçirgen mod açık — doğrudan oyundaki düğümlere Ctrl+Tık yapabilirsin"
                if self.lang == "tr"
                else "Click-through active — Ctrl+Click nodes directly in Diablo IV"
            )
            self._btn_lock.setStyleSheet(
                "background: #1d4a31; color: #b7f5d0; border: 1px solid #39b56a; border-radius: 6px; padding: 4px 8px;"
            )
        else:
            txt = "🔓 Açık" if self.lang == "tr" else "🔓 Unlocked"
            self._btn_lock.setText(txt)
            self._btn_lock.setToolTip(
                "Tıklama geçirgen moda geçmek için kilitle (veya '2 Noktayla Hizala' kullan)"
                if self.lang == "tr"
                else "Lock into click-through mode (or click '2-Point Align')"
            )
            self._btn_lock.setStyleSheet(
                "background: #3d3326; color: #e8dcc8; border: 1px solid #756550; border-radius: 6px; padding: 4px 8px;"
            )

    def advance_and_calibrate(self) -> bool:
        """Advance to the next Paragon board and immediately launch 2-point alignment on Monitor 1."""
        boards = self._boards()
        if not boards or self._board_idx >= len(boards) - 1:
            return False
        self._board_idx += 1
        self._refresh()
        if self._on_board_changed:
            self._on_board_changed(self._board_idx)
        self.start_two_point_calibration()
        return True

    def start_two_point_calibration(self) -> None:
        """Launch the full-screen 2-click landmark calibrator for the current Paragon board."""
        boards = self._boards()
        if not boards or self._build is None:
            return
        self._board_idx = max(0, min(self._board_idx, len(boards) - 1))
        b = boards[self._board_idx]
        vm = build_paragon_board_view(b, class_name=self._build.class_name, lang=self.lang)
        # Hide the overlay canvas briefly while picking points so Diablo IV's board is 100% unobstructed
        self.canvas.hide()
        self.calibrator.begin(vm, lang=self.lang, target_screen_pos=self.frameGeometry().center())

    def _on_two_point_calibrated(self, win_x: int, win_y: int, win_size: int, _cell: float) -> None:
        self._board_size = win_size
        self.canvas.resize(win_size, win_size)
        self.canvas.move(win_x, win_y)
        self._has_saved_pos = True
        # Auto-lock into click-through mode immediately so player can Ctrl+Click right away!
        self._locked = True
        self._update_lock_button_style()
        self._refresh()
        self.canvas.setWindowOpacity(self._opacity_pct / 100.0)
        self.canvas.show()
        self.raise_()
        self._schedule_save(immediate=True)

    def _on_calibration_cancelled(self) -> None:
        if self.isVisible():
            self.canvas.show()
            self.raise_()

    def _boards(self) -> list[ParagonBoardSpec]:
        if self._build is None or self._build.paragon is None:
            return []
        return self._build.paragon.boards

    def set_context(self, build: BuildProfile | None, lang: str, board_idx: int | None = None) -> None:
        self._build = build
        self.lang = lang
        if board_idx is not None:
            self._board_idx = max(0, board_idx)
        self._apply_tooltips()
        self._update_lock_button_style()
        self._refresh()

    def set_board_index(self, idx: int) -> None:
        boards = self._boards()
        if not boards:
            return
        self._board_idx = max(0, min(idx, len(boards) - 1))
        self._refresh()

    def show_overlay(self) -> None:
        if not self._has_saved_pos:
            self.center_on_primary_screen()
        self._refresh()
        self.canvas.setWindowOpacity(self._opacity_pct / 100.0)
        self.canvas.show()
        self.adjustSize()
        self.show()
        self.raise_()
        try:
            hwnd_bar = int(self.winId())
            if hwnd_bar:
                set_window_click_through(hwnd_bar, False, exclude_from_capture=True)
        except Exception:
            pass

    def hide_overlay(self) -> None:
        self._schedule_save(immediate=True)
        self.calibrator.hide()
        self.canvas.hide()
        self.hide()
        if self._on_closed:
            self._on_closed()

    def is_active(self) -> bool:
        return self.isVisible() or self.canvas.isVisible()

    def center_on_primary_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.geometry()
            # Default ~72% of monitor height matches Diablo IV's zoomed-out Paragon view nicely
            sz = max(460, min(1400, int(round(geo.height() * 0.72))))
            self._board_size = sz
            cx = geo.x() + (geo.width() - sz) // 2
            cy = geo.y() + (geo.height() - sz) // 2 + 12
        else:
            sz = 720
            self._board_size = sz
            cx, cy = 200, 120

        self.canvas.resize(sz, sz)
        self.canvas.move(cx, cy)
        self.adjustSize()
        bar_x = max(12, cx + (sz - self.width()) // 2)
        bar_y = max(12, cy - self.height() - 8)
        self.move(bar_x, bar_y)
        self._has_saved_pos = True
        self._schedule_save()

    def toggle_lock(self) -> None:
        self._locked = not self._locked
        self._update_lock_button_style()
        self._refresh()
        self._schedule_save()

    def set_locked(self, locked: bool) -> None:
        if self._locked != locked:
            self._locked = locked
            self._update_lock_button_style()
            self._refresh()
            self._schedule_save()

    def _toggle_waypoints(self) -> None:
        self._show_waypoints = self._btn_wp.isChecked()
        self._refresh()
        self._schedule_save()

    def _adjust_scale(self, delta: int) -> None:
        old_sz = self.canvas.width() or self._board_size
        new_sz = max(280, min(3800, old_sz + delta))
        if new_sz == old_sz:
            return
        # Scale around board center so aligned Glyph Socket stays dead-center!
        half_diff = (new_sz - old_sz) // 2
        self._board_size = new_sz
        self.canvas.resize(new_sz, new_sz)
        self.canvas.move(self.canvas.x() - half_diff, self.canvas.y() - half_diff)
        self._schedule_save()

    def _on_opacity_changed(self, value: int) -> None:
        self._opacity_pct = max(25, min(100, int(value)))
        self.canvas.setWindowOpacity(self._opacity_pct / 100.0)
        self._schedule_save()

    def _on_canvas_geometry_changed(self) -> None:
        self._board_size = self.canvas.width()
        self._has_saved_pos = True
        self._schedule_save()

    def _prev_board(self) -> None:
        if self._board_idx > 0:
            self._board_idx -= 1
            self._refresh()
            if self._on_board_changed:
                self._on_board_changed(self._board_idx)

    def _next_board(self) -> None:
        boards = self._boards()
        if self._board_idx < len(boards) - 1:
            self._board_idx += 1
            self._refresh()
            if self._on_board_changed:
                self._on_board_changed(self._board_idx)

    def _on_done_toggled(self, checked: bool) -> None:
        boards = self._boards()
        if self._build is None or not boards:
            return
        b = boards[self._board_idx]
        self.progress.set_board_completed(self._build.id, b.index, checked)

    def _refresh(self) -> None:
        boards = self._boards()
        if not boards or self._build is None:
            self._lbl_board.setText("Paragon Verisi Yok" if self.lang == "tr" else "No Paragon Boards")
            self._btn_prev.setEnabled(False)
            self._btn_next.setEnabled(False)
            self._btn_calibrate.setEnabled(False)
            self._btn_next_align.setEnabled(False)
            self._cb_done.setVisible(False)
            self.canvas.set_state(None, locked=self._locked, show_waypoints=self._show_waypoints, lang=self.lang)
            return

        self._board_idx = max(0, min(self._board_idx, len(boards) - 1))
        b = boards[self._board_idx]
        has_next = self._board_idx < len(boards) - 1
        self._btn_prev.setEnabled(self._board_idx > 0)
        self._btn_next.setEnabled(has_next)
        self._btn_next_align.setEnabled(has_next)
        self._cb_done.setVisible(True)

        glyph_part = f" • {b.glyph}" if b.glyph else ""
        self._lbl_board.setText(f"{self._board_idx + 1}/{len(boards)} {b.name} ({b.rotation}°){glyph_part}")
        self._btn_calibrate.setEnabled(True)

        completed = self.progress.get_completed_boards(self._build.id)
        self._cb_done.blockSignals(True)
        self._cb_done.setChecked(b.index in completed)
        self._cb_done.blockSignals(False)

        vm = build_paragon_board_view(b, class_name=self._build.class_name, lang=self.lang)
        self.canvas.set_state(vm, locked=self._locked, show_waypoints=self._show_waypoints, lang=self.lang)
        self.adjustSize()

    # Dragging the floating toolbar itself
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging_bar = True
            self._bar_drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging_bar:
            self.move(event.globalPosition().toPoint() - self._bar_drag_offset)
            self._schedule_save()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._dragging_bar:
            self._dragging_bar = False
            self._schedule_save()
            event.accept()

    def export_layout(self) -> dict[str, int]:
        return {
            "x": int(self.canvas.x()),
            "y": int(self.canvas.y()),
            "size": max(320, int(self.canvas.width() or self._board_size)),
            "bar_x": int(self.x()),
            "bar_y": int(self.y()),
            "opacity": int(self._opacity_pct),
            "waypoints": 1 if self._show_waypoints else 0,
        }

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict) or not layout:
            return
        self._applying_layout = True
        try:
            sz = max(280, min(3800, int(layout.get("size", 740))))
            op = max(25, min(100, int(layout.get("opacity", 92))))
            self._board_size = sz
            self._opacity_pct = op
            self._show_waypoints = bool(int(layout.get("waypoints", 1)))
            self._btn_wp.setChecked(self._show_waypoints)
            self._op_slider.setValue(op)
            self.canvas.setWindowOpacity(op / 100.0)
            self.canvas.resize(sz, sz)
            if "x" in layout and "y" in layout:
                cx, cy = int(layout["x"]), int(layout["y"])
                screens = QGuiApplication.screens()
                if screens and not any(s.geometry().contains(cx + sz // 2, cy + sz // 2) for s in screens):
                    self.center_on_primary_screen()
                else:
                    self.canvas.move(cx, cy)
                    self._has_saved_pos = True
            if "bar_x" in layout and "bar_y" in layout:
                bx, by = int(layout["bar_x"]), int(layout["bar_y"])
                screens = QGuiApplication.screens()
                if not screens or any(s.availableGeometry().contains(bx + 40, by + 16) for s in screens):
                    self.move(bx, by)
        finally:
            self._applying_layout = False

    def _schedule_save(self, immediate: bool = False) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        if immediate:
            self._save_timer.stop()
            self._emit_layout_saved()
        else:
            self._save_timer.start()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._schedule_save(immediate=True)
        self.calibrator.close()
        self.canvas.close()
        super().closeEvent(event)

    def _emit_layout_saved(self) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        self._on_layout_changed(self.export_layout())
