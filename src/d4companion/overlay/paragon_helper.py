from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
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
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        self.progress = progress
        self.lang = lang
        self._build: BuildProfile | None = None
        self._board_idx: int = 0

        self.setWindowTitle(tr("paragon_helper_title", self.lang))
        self.resize(450, 760)
        self.setStyleSheet(
            """
            QWidget { background-color: #141210; color: #e8e0d5; font-family: "Segoe UI", sans-serif; }
            QFrame#card { background-color: #1c1916; border: 1px solid #3c3329; border-radius: 6px; }
            QFrame#tipCard { background-color: #1b2820; border: 1px solid #2e7d53; border-radius: 6px; }
            QPushButton { background-color: #26201b; border: 1px solid #5a4b3c; padding: 5px 10px; border-radius: 4px; color: #f0e6d8; font-weight: 600; }
            QPushButton:hover { background-color: #362d25; }
            QPushButton:disabled { color: #665e55; border-color: #352e27; }
            QSpinBox { background-color: #12100e; border: 1px solid #5a4b3c; border-radius: 3px; padding: 2px 4px; color: #f5e6c8; }
            QCheckBox { font-weight: 700; color: #7ef5b1; spacing: 8px; background: transparent; }
            QCheckBox::indicator { width: 16px; height: 16px; border-radius: 3px; border: 1px solid #8a7355; background: #141210; }
            QCheckBox::indicator:checked { background: #2ecc71; border-color: #2ecc71; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        self._title_lbl = QLabel(tr("paragon_helper_title", self.lang))
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5e6c8;")
        hdr.addWidget(self._title_lbl, 1)

        op_lbl = QLabel("Opacity")
        op_lbl.setStyleSheet("font-size: 11px; color: #a99d8d;")
        hdr.addWidget(op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(94)
        self._opacity.setFixedWidth(72)
        self._opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100.0))
        hdr.addWidget(self._opacity)
        root.addLayout(hdr)

        # Ctrl+Click Pro Tip Banner
        tip_frame = QFrame()
        tip_frame.setObjectName("tipCard")
        tl = QVBoxLayout(tip_frame)
        tl.setContentsMargins(8, 6, 8, 6)
        self._tip_lbl = QLabel(tr("ctrl_click_tip", self.lang))
        self._tip_lbl.setWordWrap(True)
        self._tip_lbl.setStyleSheet("color: #b7f5d0; font-size: 11.5px;")
        tl.addWidget(self._tip_lbl)
        root.addWidget(tip_frame)

        # Board Navigation Stepper
        nav = QHBoxLayout()
        self._btn_prev = QPushButton("< Prev")
        self._btn_prev.clicked.connect(self._prev_board)
        self._board_pos_lbl = QLabel("Board 1 of 1")
        self._board_pos_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._board_pos_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #f5e6c8;")
        self._btn_next = QPushButton("Next >")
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
        il.setSpacing(4)
        self._board_meta_lbl = QLabel("")
        self._board_meta_lbl.setWordWrap(True)
        self._board_meta_lbl.setStyleSheet("font-size: 12px; color: #e8e0d5;")
        il.addWidget(self._board_meta_lbl)

        self._cb_done = QCheckBox(tr("mark_board_done", self.lang))
        self._cb_done.toggled.connect(self._on_board_done_toggled)
        il.addWidget(self._cb_done)
        self._body_layout.addWidget(self._info_card)

        # Visual 21x21 Mini-Map Card
        map_card = QFrame()
        map_card.setObjectName("card")
        ml = QVBoxLayout(map_card)
        ml.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._minimap = ParagonMiniMapWidget()
        ml.addWidget(self._minimap, alignment=Qt.AlignmentFlag.AlignHCenter)

        legend = QLabel(
            "<span style='color:#e8c474;'>&#9679;</span> Path &nbsp; "
            "<span style='color:#e74c3c;'>&#9679;</span> Glyph Socket &nbsp; "
            "<span style='color:#ff9f1a;'>&#9632;</span> Legendary &nbsp; "
            "<span style='color:#5dade2;'>&#9679;</span> Rare &nbsp; "
            "<span style='color:#2ecc71;'>&#9632;</span> Gate"
        )
        legend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        legend.setStyleSheet("font-size: 10.5px; color: #b5a998;")
        ml.addWidget(legend)
        self._body_layout.addWidget(map_card)

        # Pit Glyph Leveling Tracker Card
        self._glyph_card = QFrame()
        self._glyph_card.setObjectName("card")
        self._glyph_layout = QVBoxLayout(self._glyph_card)
        self._glyph_layout.setSpacing(5)
        self._glyph_hdr = QLabel(f"<b>{tr('glyph_tracker', self.lang)}</b>")
        self._glyph_hdr.setStyleSheet("color: #d9b878; font-size: 12px;")
        self._glyph_layout.addWidget(self._glyph_hdr)
        self._glyph_next_lbl = QLabel("")
        self._glyph_next_lbl.setWordWrap(True)
        self._glyph_next_lbl.setStyleSheet("color: #fde3a7; font-size: 11.5px;")
        self._glyph_layout.addWidget(self._glyph_next_lbl)
        self._glyph_rows_container = QVBoxLayout()
        self._glyph_layout.addLayout(self._glyph_rows_container)
        self._body_layout.addWidget(self._glyph_card)

        self._body_layout.addStretch(1)

        self._footer_lbl = QLabel("Dock beside Paragon screen ('P') • [F5] Toggle")
        self._footer_lbl.setStyleSheet("font-size: 10.5px; color: #8c8276;")
        root.addWidget(self._footer_lbl)

    def set_context(self, build: BuildProfile | None, lang: str) -> None:
        self._build = build
        self.lang = lang
        self._board_idx = 0
        self.setWindowTitle(tr("paragon_helper_title", self.lang))
        self._title_lbl.setText(tr("paragon_helper_title", self.lang))
        self._tip_lbl.setText(tr("ctrl_click_tip", self.lang))
        self._cb_done.setText(tr("mark_board_done", self.lang))
        self._glyph_hdr.setText(f"<b>{tr('glyph_tracker', self.lang)}</b>")
        self._footer_lbl.setText(
            "Oyun içinde 'P' (Paragon) açıp yanına koy • [F5] Aç/Kapat"
            if self.lang == "tr"
            else "Dock beside Paragon screen ('P') • [F5] Toggle"
        )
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
                f"{tr('socket_glyph', self.lang)}: <b style='color:#ff8a80;'>{b.glyph}</b> (Target Lv {b.glyph_target_level})"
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
            f"<span style='color:#9c9285; font-size:11px;'>Nodes allocated on this board: {len(b.allocated_indices)}</span>"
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
        _next_g, advice = self.progress.next_glyph_to_level(self._build.id, prio)
        self._glyph_next_lbl.setText(f"Pit: {advice}")

        for idx, gname in enumerate(prio, start=1):
            row = QHBoxLayout()
            lbl = QLabel(f"{idx}. <b>{gname}</b>")
            lbl.setStyleSheet("font-size: 12px;")
            row.addWidget(lbl, 1)

            lv = self.progress.get_glyph_level(self._build.id, gname)
            tier_txt = "Legendary (46+)" if lv >= 46 else ("Radius+ (15+)" if lv >= 15 else "Base (<15)")
            tier_col = "#58d68d" if lv >= 46 else ("#f5b041" if lv >= 15 else "#a99d8d")
            tlbl = QLabel(tier_txt)
            tlbl.setStyleSheet(f"color: {tier_col}; font-size: 11px;")
            row.addWidget(tlbl)

            spin = QSpinBox()
            spin.setRange(1, 100)
            spin.setPrefix("Lv ")
            spin.setValue(lv)
            spin.setFixedWidth(74)
            spin.valueChanged.connect(lambda val, g=gname, t=tlbl: self._on_glyph_level_changed(g, val, t))
            row.addWidget(spin)
            self._glyph_rows_container.addLayout(row)

    def _on_glyph_level_changed(self, glyph_name: str, level: int, tier_lbl: QLabel) -> None:
        if self._build is None or self._build.paragon is None:
            return
        self.progress.set_glyph_level(self._build.id, glyph_name, level)
        tier_txt = "Legendary (46+)" if level >= 46 else ("Radius+ (15+)" if level >= 15 else "Base (<15)")
        tier_col = "#58d68d" if level >= 46 else ("#f5b041" if level >= 15 else "#a99d8d")
        tier_lbl.setText(tier_txt)
        tier_lbl.setStyleSheet(f"color: {tier_col}; font-size: 11px;")
        _next_g, advice = self.progress.next_glyph_to_level(self._build.id, self._build.paragon.glyph_priority)
        self._glyph_next_lbl.setText(f"Pit: {advice}")
