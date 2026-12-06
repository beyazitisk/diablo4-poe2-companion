from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import BuildProfile, ParagonBoardSpec
from d4companion.i18n import tr
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.state import ProgressStore

_GRID_SIZE = 21


def rotate_grid_coord(index: int, rotation_deg: int) -> tuple[int, int]:
    """Convert flat 21x21 board index into rotated (x, y) coordinates (clockwise 0/90/180/270)."""
    x = index % _GRID_SIZE
    y = index // _GRID_SIZE
    steps = (rotation_deg // 90) % 4
    for _ in range(steps):
        x, y = (_GRID_SIZE - 1) - y, x
    return x, y


class ParagonMiniMapWidget(QWidget):
    """Lightweight read-only 21x21 Paragon board visual path map rendered with QPainter."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._board: ParagonBoardSpec | None = None
        self.setMinimumSize(290, 290)
        self.setMaximumSize(360, 360)

    def set_board(self, board: ParagonBoardSpec | None) -> None:
        self._board = board
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        p.fillRect(rect, QColor("#12100e"))
        p.setPen(QPen(QColor("#3e342a"), 1))
        p.drawRoundedRect(rect.adjusted(1, 1, -2, -2), 6, 6)

        if self._board is None:
            p.setPen(QColor("#8c8276"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "No Paragon Board")
            return

        pad = 12
        side = min(rect.width(), rect.height()) - 2 * pad
        cell = side / float(_GRID_SIZE)
        ox = (rect.width() - side) / 2.0
        oy = (rect.height() - side) / 2.0
        rot = self._board.rotation

        alloc_coords = {rotate_grid_coord(i, rot) for i in self._board.allocated_indices}
        rare_coords = {rotate_grid_coord(i, rot) for i in self._board.rare_indices}
        gate_coords = {rotate_grid_coord(i, rot) for i in self._board.gate_indices}
        sock_coord = rotate_grid_coord(self._board.socket_index, rot) if self._board.socket_index is not None else None
        leg_coord = (
            rotate_grid_coord(self._board.legendary_index, rot) if self._board.legendary_index is not None else None
        )

        # Draw faint Glyph radius (4 cells Manhattan/box around socket)
        if sock_coord is not None:
            sx, sy = sock_coord
            rx = ox + (sx - 4) * cell
            ry = oy + (sy - 4) * cell
            rw = 9 * cell
            p.setPen(QPen(QColor(217, 56, 41, 95), 1, Qt.PenStyle.DashLine))
            p.setBrush(QColor(217, 56, 41, 22))
            p.drawRect(int(rx), int(ry), int(rw), int(rw))

        # Draw faint 21x21 grid dots
        p.setPen(Qt.PenStyle.NoPen)
        for gy in range(_GRID_SIZE):
            for gx in range(_GRID_SIZE):
                cx = ox + (gx + 0.5) * cell
                cy = oy + (gy + 0.5) * cell
                coord = (gx, gy)
                if coord == sock_coord:
                    p.setBrush(QColor("#e74c3c"))
                    r = cell * 0.48
                    p.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
                elif coord == leg_coord:
                    col = QColor("#ff9f1a") if coord in alloc_coords else QColor("#7a5219")
                    p.setBrush(col)
                    r = cell * 0.45
                    p.drawRect(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
                elif coord in gate_coords:
                    col = QColor("#2ecc71") if coord in alloc_coords else QColor("#2a543c")
                    p.setBrush(col)
                    r = cell * 0.36
                    p.drawRect(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
                elif coord in rare_coords:
                    col = QColor("#5dade2") if coord in alloc_coords else QColor("#294152")
                    p.setBrush(col)
                    r = cell * 0.38
                    p.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
                elif coord in alloc_coords:
                    p.setBrush(QColor("#e8c474"))
                    r = cell * 0.30
                    p.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
                else:
                    p.setBrush(QColor("#24201c"))
                    r = max(1.2, cell * 0.13)
                    p.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))
        p.end()


class ParagonHelperWindow(QWidget):
    """Always-on-top dockable Paragon Board Stepper, 21x21 Mini-Map & Pit Glyph Tracker (hotkey F5)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        self.progress = progress
        self.lang = lang
        self._on_layout_changed = on_layout_changed
        self._applying_layout: bool = False
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.setInterval(350)
        self._layout_timer.timeout.connect(self._emit_layout_saved)
        self._build: BuildProfile | None = None
        self._board_idx: int = 0

        self.setWindowTitle(tr("paragon_helper_title", self.lang))
        self.resize(450, 760)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        self._title_lbl = QLabel(tr("paragon_helper_title", self.lang))
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel(tr("opacity_label", self.lang))
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(94)
        self._opacity.setFixedWidth(70)
        self._opacity.valueChanged.connect(self._on_opacity_changed)
        hdr.addWidget(self._opacity)
        root.addLayout(hdr)

        # Ctrl+Click Pro Tip Banner
        tip_frame = QFrame()
        tip_frame.setObjectName("okCard")
        tl = QVBoxLayout(tip_frame)
        tl.setContentsMargins(10, 7, 10, 7)
        self._tip_lbl = QLabel(tr("ctrl_click_tip", self.lang))
        self._tip_lbl.setWordWrap(True)
        self._tip_lbl.setStyleSheet("color: #b7f5d0; font-size: 11.5px;")
        tl.addWidget(self._tip_lbl)
        root.addWidget(tip_frame)

        # Board Navigation Stepper
        nav = QHBoxLayout()
        self._btn_prev = QPushButton(f"< {tr('prev_btn', self.lang)}")
        self._btn_prev.clicked.connect(self._prev_board)
        self._board_pos_lbl = QLabel("")
        self._board_pos_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._board_pos_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #f5ecde;")
        self._btn_next = QPushButton(f"{tr('next_btn', self.lang)} >")
        self._btn_next.clicked.connect(self._next_board)
        nav.addWidget(self._btn_prev)
        nav.addWidget(self._board_pos_lbl, 1)
        nav.addWidget(self._btn_next)
        root.addLayout(nav)

        # Scroll body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self._body_layout = QVBoxLayout(body)
        self._body_layout.setContentsMargins(2, 2, 6, 6)
        self._body_layout.setSpacing(8)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # Board Details Card
        self._info_card = QFrame()
        self._info_card.setObjectName("card")
        il = QVBoxLayout(self._info_card)
        il.setContentsMargins(12, 10, 12, 10)
        il.setSpacing(5)
        self._board_meta_lbl = QLabel("")
        self._board_meta_lbl.setWordWrap(True)
        self._board_meta_lbl.setStyleSheet("font-size: 12px; color: #efe8de;")
        il.addWidget(self._board_meta_lbl)

        self._cb_done = QCheckBox(tr("mark_board_done", self.lang))
        self._cb_done.toggled.connect(self._on_board_done_toggled)
        il.addWidget(self._cb_done)
        self._body_layout.addWidget(self._info_card)

        # Visual 21x21 Mini-Map Card
        map_card = QFrame()
        map_card.setObjectName("card")
        ml = QVBoxLayout(map_card)
        ml.setContentsMargins(10, 10, 10, 10)
        ml.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._minimap = ParagonMiniMapWidget()
        ml.addWidget(self._minimap, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._legend_lbl = QLabel("")
        self._legend_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._legend_lbl.setStyleSheet("font-size: 10.5px; color: #a89e92;")
        ml.addWidget(self._legend_lbl)
        self._body_layout.addWidget(map_card)

        # Pit Glyph Leveling Tracker Card
        self._glyph_card = QFrame()
        self._glyph_card.setObjectName("card")
        self._glyph_layout = QVBoxLayout(self._glyph_card)
        self._glyph_layout.setContentsMargins(12, 10, 12, 10)
        self._glyph_layout.setSpacing(6)
        self._glyph_hdr = QLabel(f"<b>{tr('glyph_tracker', self.lang)}</b>")
        self._glyph_hdr.setStyleSheet("color: #cfa254; font-size: 12px;")
        self._glyph_layout.addWidget(self._glyph_hdr)
        self._glyph_next_lbl = QLabel("")
        self._glyph_next_lbl.setWordWrap(True)
        self._glyph_next_lbl.setStyleSheet("color: #f5c26b; font-size: 11.5px;")
        self._glyph_layout.addWidget(self._glyph_next_lbl)
        self._glyph_rows_container = QVBoxLayout()
        self._glyph_layout.addLayout(self._glyph_rows_container)
        self._body_layout.addWidget(self._glyph_card)

        self._body_layout.addStretch(1)

        self._footer_lbl = QLabel(tr("paragon_footer", self.lang, hotkey="F5"))
        self._footer_lbl.setStyleSheet("font-size: 10.5px; color: #7c7267;")
        root.addWidget(self._footer_lbl)
        self._update_legend()

    def _update_legend(self) -> None:
        self._legend_lbl.setText(
            f"<span style='color:#e8c474;'>&#9679;</span> {tr('legend_path', self.lang)} &nbsp; "
            f"<span style='color:#e74c3c;'>&#9679;</span> {tr('legend_socket', self.lang)} &nbsp; "
            f"<span style='color:#ff9f1a;'>&#9632;</span> {tr('legend_legendary', self.lang)} &nbsp; "
            f"<span style='color:#5dade2;'>&#9679;</span> {tr('legend_rare', self.lang)} &nbsp; "
            f"<span style='color:#2ecc71;'>&#9632;</span> {tr('legend_gate', self.lang)}"
        )

    def set_context(self, build: BuildProfile | None, lang: str) -> None:
        self._build = build
        self.lang = lang
        self._board_idx = 0
        self.setWindowTitle(tr("paragon_helper_title", self.lang))
        self._title_lbl.setText(tr("paragon_helper_title", self.lang))
        self._op_lbl.setText(tr("opacity_label", self.lang))
        self._btn_prev.setText(f"< {tr('prev_btn', self.lang)}")
        self._btn_next.setText(f"{tr('next_btn', self.lang)} >")
        self._tip_lbl.setText(tr("ctrl_click_tip", self.lang))
        self._cb_done.setText(tr("mark_board_done", self.lang))
        self._glyph_hdr.setText(f"<b>{tr('glyph_tracker', self.lang)}</b>")
        self._footer_lbl.setText(tr("paragon_footer", self.lang, hotkey="F5"))
        self._update_legend()
        self._render()

    def _prev_board(self) -> None:
        if self._board_idx > 0:
            self._board_idx -= 1
            self._render_current_board()

    def _next_board(self) -> None:
        boards = self._boards()
        if self._board_idx < len(boards) - 1:
            self._board_idx += 1
            self._render_current_board()

    def _boards(self) -> list[ParagonBoardSpec]:
        if self._build is None or self._build.paragon is None:
            return []
        return self._build.paragon.boards

    def _render(self) -> None:
        self._render_current_board()
        self._render_glyph_tracker()

    def _render_current_board(self) -> None:
        boards = self._boards()
        if not boards or self._build is None:
            self._board_pos_lbl.setText("No Paragon Data" if self.lang == "en" else "Paragon Verisi Yok")
            self._btn_prev.setEnabled(False)
            self._btn_next.setEnabled(False)
            self._cb_done.setVisible(False)
            self._minimap.set_board(None)
            msg = (
                "Bu build dosyasında Paragon verisi bulunmuyor.\n"
                "Build Manager'dan bir Maxroll rehberi aktarırsan tüm 5 tahta, döndürme açıları, Glyph'ler ve 21x21 yol haritası otomatik gelir!"
                if self.lang == "tr"
                else "This build profile has no Paragon data yet.\n"
                "Import any Maxroll build URL in Build Manager to auto-extract all 5 boards, rotations, Glyphs, and 21x21 path maps!"
            )
            self._board_meta_lbl.setText(msg)
            return

        self._board_idx = max(0, min(self._board_idx, len(boards) - 1))
        b = boards[self._board_idx]
        self._btn_prev.setEnabled(self._board_idx > 0)
        self._btn_next.setEnabled(self._board_idx < len(boards) - 1)
        self._cb_done.setVisible(True)

        self._board_pos_lbl.setText(
            f"{tr('board_of', self.lang, i=self._board_idx + 1, n=len(boards))}: {b.name}"
        )

        rot_txt = tr("rotate_label", self.lang, deg=b.rotation)
        lines = [
            f"<b style='color:#f5e6c8; font-size:13.5px;'>{b.name}</b> &nbsp; "
            f"<span style='background:#332818; color:#fde3a7; padding:2px 6px;'>{rot_txt}</span>"
        ]
        if b.glyph:
            lines.append(
                f"{tr('socket_glyph', self.lang)}: <b style='color:#ff8a80;'>{b.glyph}</b> "
                f"({tr('target_lv', self.lang, lv=b.glyph_target_level)})"
            )
        if b.legendary_node:
            lines.append(
                f"{tr('legendary_node', self.lang)}: <b style='color:#ffba52;'>{b.legendary_node}</b>"
            )
        if b.rare_nodes:
            lines.append(
                f"{tr('rare_nodes', self.lang)}: <span style='color:#7cc4f5;'>{', '.join(b.rare_nodes)}</span>"
            )
        lines.append(
            f"<span style='color:#9c9285; font-size:11px;'>{tr('nodes_allocated', self.lang, n=len(b.allocated_indices))}</span>"
        )
        self._board_meta_lbl.setText("<br>".join(lines))

        completed = self.progress.get_completed_boards(self._build.id)
        self._cb_done.blockSignals(True)
        self._cb_done.setChecked(b.index in completed)
        self._cb_done.blockSignals(False)

        self._minimap.set_board(b)

    def _on_board_done_toggled(self, checked: bool) -> None:
        boards = self._boards()
        if self._build is None or not boards:
            return
        b = boards[self._board_idx]
        self.progress.set_board_completed(self._build.id, b.index, checked)

    def _render_glyph_tracker(self) -> None:
        while self._glyph_rows_container.count():
            item = self._glyph_rows_container.takeAt(0)
            if item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()
            elif item.widget():
                item.widget().deleteLater()

        if self._build is None or self._build.paragon is None or not self._build.paragon.glyph_priority:
            self._glyph_next_lbl.setText("")
            return

        prio = self._build.paragon.glyph_priority
        _next_g, advice = self.progress.next_glyph_to_level(self._build.id, prio, lang=self.lang)
        self._glyph_next_lbl.setText(f"Pit: {advice}")

        for idx, gname in enumerate(prio, start=1):
            row = QHBoxLayout()
            lbl = QLabel(f"{idx}. <b>{gname}</b>")
            lbl.setStyleSheet("font-size: 12px;")
            row.addWidget(lbl, 1)

            lv = self.progress.get_glyph_level(self._build.id, gname)
            tier_txt = (
                tr("glyph_tier_leg", self.lang)
                if lv >= 46
                else (tr("glyph_tier_rad", self.lang) if lv >= 15 else tr("glyph_tier_base", self.lang))
            )
            tier_col = "#5fe39d" if lv >= 46 else ("#f5c26b" if lv >= 15 else "#a89e92")
            tlbl = QLabel(tier_txt)
            tlbl.setStyleSheet(f"color: {tier_col}; font-size: 11px;")
            row.addWidget(tlbl)

            spin = QSpinBox()
            spin.setRange(1, 100)
            spin.setPrefix(tr("level_prefix", self.lang))
            spin.setValue(lv)
            spin.setFixedWidth(74)
            spin.valueChanged.connect(lambda val, g=gname, t=tlbl: self._on_glyph_level_changed(g, val, t))
            row.addWidget(spin)
            self._glyph_rows_container.addLayout(row)

    def _on_glyph_level_changed(self, glyph_name: str, level: int, tier_lbl: QLabel) -> None:
        if self._build is None or self._build.paragon is None:
            return
        self.progress.set_glyph_level(self._build.id, glyph_name, level)
        tier_txt = (
            tr("glyph_tier_leg", self.lang)
            if level >= 46
            else (tr("glyph_tier_rad", self.lang) if level >= 15 else tr("glyph_tier_base", self.lang))
        )
        tier_col = "#5fe39d" if level >= 46 else ("#f5c26b" if level >= 15 else "#a89e92")
        tier_lbl.setText(tier_txt)
        tier_lbl.setStyleSheet(f"color: {tier_col}; font-size: 11px;")
        _next_g, advice = self.progress.next_glyph_to_level(
            self._build.id, self._build.paragon.glyph_priority, lang=self.lang
        )
        self._glyph_next_lbl.setText(f"Pit: {advice}")

    def _on_opacity_changed(self, value: int) -> None:
        self.setWindowOpacity(value / 100.0)
        self._schedule_layout_save()

    def export_layout(self) -> dict[str, int]:
        return {
            "x": int(self.x()),
            "y": int(self.y()),
            "w": max(360, int(self.width())),
            "h": max(460, int(self.height())),
            "opacity": int(self._opacity.value()),
        }

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict) or not layout:
            return
        self._applying_layout = True
        try:
            w = max(360, min(1200, int(layout.get("w", 450))))
            h = max(460, min(1300, int(layout.get("h", 760))))
            op = max(55, min(100, int(layout.get("opacity", 94))))
            self._opacity.setValue(op)
            self.setWindowOpacity(op / 100.0)
            self.resize(w, h)
            if "x" in layout and "y" in layout:
                x, y = int(layout["x"]), int(layout["y"])
                screens = QGuiApplication.screens()
                if screens:
                    on_any = any(
                        s.availableGeometry().contains(x + 40, y + 40) for s in screens
                    )
                    if not on_any:
                        g = screens[0].availableGeometry()
                        x = max(g.x() + 12, min(x, g.x() + g.width() - self.width() - 12))
                        y = max(g.y() + 12, min(y, g.y() + g.height() - self.height() - 12))
                self.move(x, y)
        finally:
            self._applying_layout = False

    def _schedule_layout_save(self, immediate: bool = False) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        if immediate:
            self._layout_timer.stop()
            self._emit_layout_saved()
        else:
            self._layout_timer.start()

    def _emit_layout_saved(self) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        self._on_layout_changed(self.export_layout())

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if self.isVisible():
            self._schedule_layout_save()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.isVisible():
            self._schedule_layout_save()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._schedule_layout_save(immediate=True)
        super().hideEvent(event)
