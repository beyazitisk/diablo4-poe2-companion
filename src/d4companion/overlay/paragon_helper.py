from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    BuildProfile,
    ParagonBoardSpec,
    ParagonBoardViewModel,
    build_paragon_board_view,
)
from d4companion.builds.paragon_planner import PARAGON_GRID_SIZE, direction_label, rotate_index_to_xy
from d4companion.i18n import tr
from d4companion.overlay.paragon_game_overlay import (
    ParagonGameOverlayController,
    draw_paragon_board,
)
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.state import ProgressStore

_GRID_SIZE = PARAGON_GRID_SIZE


def rotate_grid_coord(index: int, rotation_deg: int) -> tuple[int, int]:
    """Convert flat 21x21 board index into rotated (x, y) coordinates (clockwise 0/90/180/270)."""
    return rotate_index_to_xy(index, rotation_deg)


class ParagonMiniMapWidget(QWidget):
    """Interactive 21x21 Paragon board map with real board silhouettes, path lines, Ctrl+Click waypoints, and hover tooltips."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._board: ParagonBoardSpec | None = None
        self._vm: ParagonBoardViewModel | None = None
        self._class_name: str = ""
        self._lang: str = "en"
        self._show_waypoints: bool = True
        self._hover_xy: tuple[int, int] | None = None
        self._last_geom: tuple[float, float, float] = (14.0, 14.0, 16.0)
        self.setMouseTracking(True)
        self.setMinimumSize(360, 360)
        self.setMaximumSize(520, 520)

    def set_board(
        self,
        board: ParagonBoardSpec | None,
        *,
        class_name: str = "",
        lang: str = "en",
        vm: ParagonBoardViewModel | None = None,
    ) -> None:
        self._board = board
        self._class_name = class_name
        self._lang = lang
        if board is None:
            self._vm = None
        elif vm is not None:
            self._vm = vm
        else:
            self._vm = build_paragon_board_view(board, class_name=class_name, lang=lang)
        self._hover_xy = None
        self.update()

    def set_show_waypoints(self, enabled: bool) -> None:
        self._show_waypoints = enabled
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        self._last_geom = draw_paragon_board(
            p,
            QRectF(self.rect()),
            self._vm,
            overlay_mode=False,
            locked=True,
            show_waypoints=self._show_waypoints,
            hover_xy=self._hover_xy,
            lang=self._lang,
        )
        p.end()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._vm is None:
            return
        ox, oy, cell = self._last_geom
        if cell <= 0:
            return
        pos = event.position()
        gx = int((pos.x() - ox) // cell)
        gy = int((pos.y() - oy) // cell)
        if 0 <= gx < _GRID_SIZE and 0 <= gy < _GRID_SIZE:
            coord = (gx, gy)
            if coord != self._hover_xy:
                self._hover_xy = coord
                self.update()
            tip = self._vm.describe_tile(gx, gy, lang=self._lang)
            if tip:
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()
        else:
            if self._hover_xy is not None:
                self._hover_xy = None
                self.update()
            QToolTip.hideText()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_xy is not None:
            self._hover_xy = None
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)


class ParagonHelperWindow(QWidget):
    """Always-on-top dockable Paragon Board Stepper, Interactive 21x21 Map, Ctrl+Click Route, Live Game Overlay & Pit Glyph Tracker (hotkey F5)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        on_game_overlay_layout_changed: Callable[[dict[str, int]], None] | None = None,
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

        # Live transparent click-through board overlay projected directly onto Diablo IV
        self.game_overlay = ParagonGameOverlayController(
            progress=progress,
            lang=lang,
            on_layout_changed=on_game_overlay_layout_changed,
            on_board_changed=self._on_game_overlay_board_changed,
            on_closed=self._sync_overlay_toggle_btn,
        )

        self.setWindowTitle(tr("paragon_helper_title", self.lang))
        self.resize(500, 840)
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

        # Hero Action: Project Transparent Click-Through Board Overlay directly onto Diablo IV!
        self._btn_project_overlay = QPushButton(tr("paragon_launch_overlay", self.lang))
        self._btn_project_overlay.setMinimumHeight(36)
        self._btn_project_overlay.clicked.connect(self.toggle_game_overlay)
        root.addWidget(self._btn_project_overlay)

        # Ctrl+Click Pro Tip Banner
        tip_frame = QFrame()
        tip_frame.setObjectName("okCard")
        tl = QVBoxLayout(tip_frame)
        tl.setContentsMargins(10, 6, 10, 6)
        self._tip_lbl = QLabel(tr("ctrl_click_tip", self.lang))
        self._tip_lbl.setWordWrap(True)
        self._tip_lbl.setStyleSheet("color: #b7f5d0; font-size: 11px;")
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

        opts_row = QHBoxLayout()
        self._cb_done = QCheckBox(tr("mark_board_done", self.lang))
        self._cb_done.toggled.connect(self._on_board_done_toggled)
        opts_row.addWidget(self._cb_done)
        opts_row.addStretch(1)
        self._cb_waypoints = QCheckBox(tr("paragon_show_waypoints", self.lang))
        self._cb_waypoints.setChecked(True)
        self._cb_waypoints.toggled.connect(self._on_waypoints_toggled)
        opts_row.addWidget(self._cb_waypoints)
        il.addLayout(opts_row)
        self._body_layout.addWidget(self._info_card)

        # Visual Interactive 21x21 Board Map Card
        map_card = QFrame()
        map_card.setObjectName("card")
        ml = QVBoxLayout(map_card)
        ml.setContentsMargins(10, 10, 10, 10)
        ml.setSpacing(6)
        ml.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._minimap = ParagonMiniMapWidget()
        ml.addWidget(self._minimap, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._legend_lbl = QLabel("")
        self._legend_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._legend_lbl.setStyleSheet("font-size: 10.5px; color: #a89e92;")
        ml.addWidget(self._legend_lbl)

        self._hover_hint_lbl = QLabel(tr("paragon_hover_hint", self.lang))
        self._hover_hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hover_hint_lbl.setStyleSheet("font-size: 10px; color: #7f766b;")
        ml.addWidget(self._hover_hint_lbl)
        self._body_layout.addWidget(map_card)

        # Fast Ctrl+Click Waypoint Route Card
        self._route_card = QFrame()
        self._route_card.setObjectName("card")
        rl = QVBoxLayout(self._route_card)
        rl.setContentsMargins(12, 9, 12, 9)
        rl.setSpacing(4)
        self._route_hdr = QLabel(f"<b>{tr('paragon_route_title', self.lang)}</b>")
        self._route_hdr.setStyleSheet("color: #f5c26b; font-size: 12px;")
        rl.addWidget(self._route_hdr)
        self._route_lbl = QLabel("")
        self._route_lbl.setWordWrap(True)
        self._route_lbl.setStyleSheet("font-size: 11.5px; color: #e8dfd2; line-height: 1.35;")
        rl.addWidget(self._route_lbl)
        self._body_layout.addWidget(self._route_card)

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
        self._sync_overlay_toggle_btn()

    def _sync_overlay_toggle_btn(self) -> None:
        active = self.game_overlay.is_active()
        has_boards = bool(self._boards())
        self._btn_project_overlay.setEnabled(has_boards)
        if active:
            self._btn_project_overlay.setText(tr("paragon_overlay_active", self.lang))
            self._btn_project_overlay.setStyleSheet(
                "QPushButton { background: #1d4a31; color: #b7f5d0; border: 1.5px solid #39b56a; "
                "border-radius: 7px; font-weight: 700; font-size: 12.5px; }"
                "QPushButton:hover { background: #245c3d; }"
            )
        else:
            self._btn_project_overlay.setText(tr("paragon_launch_overlay", self.lang))
            self._btn_project_overlay.setStyleSheet(
                "QPushButton { background: #4a3514; color: #ffe39e; border: 1.5px solid #d9a74a; "
                "border-radius: 7px; font-weight: 700; font-size: 12.5px; }"
                "QPushButton:hover { background: #5e4419; }"
                "QPushButton:disabled { background: #26221e; color: #6e665e; border-color: #3a342e; }"
            )

    def toggle_game_overlay(self) -> None:
        if self.game_overlay.is_active():
            self.game_overlay.hide_overlay()
        else:
            if not self._boards():
                return
            self.game_overlay.set_context(self._build, self.lang, board_idx=self._board_idx)
            self.game_overlay.show_overlay()
        self._sync_overlay_toggle_btn()

    def hide_game_overlay(self) -> None:
        if self.game_overlay.is_active():
            self.game_overlay.hide_overlay()
        self._sync_overlay_toggle_btn()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.game_overlay.close()
        super().closeEvent(event)

    def _on_game_overlay_board_changed(self, new_idx: int) -> None:
        if new_idx != self._board_idx:
            self._board_idx = new_idx
            self._render_current_board(sync_overlay=False)

    def _on_waypoints_toggled(self, checked: bool) -> None:
        self._minimap.set_show_waypoints(checked)

    def _update_legend(self) -> None:
        self._legend_lbl.setText(
            f"<span style='color:#ffe082;'>&#9679;</span> {tr('legend_path', self.lang)} &nbsp; "
            f"<span style='color:#ff5252;'>&#9679;</span> {tr('legend_socket', self.lang)} &nbsp; "
            f"<span style='color:#ff9f1a;'>&#9632;</span> {tr('legend_legendary', self.lang)} &nbsp; "
            f"<span style='color:#4cc9ff;'>&#9679;</span> {tr('legend_rare', self.lang)} &nbsp; "
            f"<span style='color:#2ecc71;'>&#9670;</span> {tr('legend_gate', self.lang)}"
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
        self._cb_waypoints.setText(tr("paragon_show_waypoints", self.lang))
        self._hover_hint_lbl.setText(tr("paragon_hover_hint", self.lang))
        self._route_hdr.setText(f"<b>{tr('paragon_route_title', self.lang)}</b>")
        self._glyph_hdr.setText(f"<b>{tr('glyph_tracker', self.lang)}</b>")
        self._footer_lbl.setText(tr("paragon_footer", self.lang, hotkey="F5"))
        self._update_legend()
        self._render()
        if self.game_overlay.is_active():
            self.game_overlay.set_context(build, lang, board_idx=self._board_idx)
        self._sync_overlay_toggle_btn()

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

    def _render_current_board(self, *, sync_overlay: bool = True) -> None:
        boards = self._boards()
        if not boards or self._build is None:
            self._board_pos_lbl.setText("No Paragon Data" if self.lang == "en" else "Paragon Verisi Yok")
            self._btn_prev.setEnabled(False)
            self._btn_next.setEnabled(False)
            self._cb_done.setVisible(False)
            self._route_card.setVisible(False)
            self._minimap.set_board(None)
            self._board_meta_lbl.setText(tr("no_paragon_msg", self.lang))
            self._sync_overlay_toggle_btn()
            return

        self._board_idx = max(0, min(self._board_idx, len(boards) - 1))
        b = boards[self._board_idx]
        self._btn_prev.setEnabled(self._board_idx > 0)
        self._btn_next.setEnabled(self._board_idx < len(boards) - 1)
        self._cb_done.setVisible(True)

        vm = build_paragon_board_view(b, class_name=self._build.class_name, lang=self.lang)

        self._board_pos_lbl.setText(
            f"{tr('board_of', self.lang, i=self._board_idx + 1, n=len(boards))}: {b.name}"
        )

        rot_txt = tr("rotate_label", self.lang, deg=b.rotation)
        lines = [
            f"<b style='color:#f5e6c8; font-size:13.5px;'>{b.name}</b> &nbsp; "
            f"<span style='background:#332818; color:#fde3a7; padding:2px 6px;'>{rot_txt}</span>"
        ]
        # Entry -> Exit Gate direction callout (immediately tells player where the board enters & exits!)
        flow_bits: list[str] = []
        if vm.entry_xy in vm.gate_dirs:
            dl = direction_label(vm.gate_dirs[vm.entry_xy], self.lang)
            flow_bits.append(f"{'Giriş' if self.lang == 'tr' else 'Entry'}: <b style='color:#8be0ac;'>{dl}</b>")
        elif vm.start_xy is not None:
            flow_bits.append(f"{'Başlangıç' if self.lang == 'tr' else 'Origin'}: <b style='color:#f5e6c8;'>Start</b>")
        if vm.exit_gates:
            ex_str = ", ".join(direction_label(vm.gate_dirs.get(g), self.lang) for g in vm.exit_gates)
            flow_bits.append(f"{'Çıkış' if self.lang == 'tr' else 'Exit'}: <b style='color:#2ecc71;'>{ex_str}</b>")
        if flow_bits:
            lines.append(" &nbsp;→&nbsp; ".join(flow_bits))

        if b.glyph:
            lines.append(
                f"{tr('socket_glyph', self.lang)}: <b style='color:#ff8a80;'>{b.glyph}</b> "
                f"({tr('target_lv', self.lang, lv=b.glyph_target_level)})"
            )
        leg_disp = vm.legendary_name or b.legendary_node
        if leg_disp and (vm.legendary_xy is None or vm.legendary_xy in vm.allocated):
            lines.append(
                f"{tr('legendary_node', self.lang)}: <b style='color:#ffba52;'>{leg_disp}</b>"
            )
        rare_list = b.rare_nodes or [
            rname for rxy, rname in vm.rare_names_xy.items() if rxy in vm.allocated
        ]
        if rare_list:
            lines.append(
                f"{tr('rare_nodes', self.lang)}: <span style='color:#7cc4f5;'>{', '.join(dict.fromkeys(rare_list))}</span>"
            )
        lines.append(
            f"<span style='color:#9c9285; font-size:11px;'>{tr('nodes_allocated', self.lang, n=len(b.allocated_indices))}</span>"
        )
        self._board_meta_lbl.setText("<br>".join(lines))

        completed = self.progress.get_completed_boards(self._build.id)
        self._cb_done.blockSignals(True)
        self._cb_done.setChecked(b.index in completed)
        self._cb_done.blockSignals(False)

        self._minimap.set_board(b, class_name=self._build.class_name, lang=self.lang, vm=vm)

        # Render numbered Ctrl+Click waypoint summary
        if vm.waypoints:
            self._route_card.setVisible(True)
            wp_lines = []
            for wp in vm.waypoints:
                col = (
                    "#ff8a80"
                    if wp.kind == "socket"
                    else (
                        "#ffba52"
                        if wp.kind == "legendary"
                        else ("#5fe39d" if wp.kind == "exit_gate" else ("#7cc4f5" if wp.kind == "rare" else "#e8c474"))
                    )
                )
                wp_lines.append(f"<b style='color:{col};'>#{wp.order}</b> {wp.label}")
            self._route_lbl.setText(" &nbsp;→&nbsp; ".join(wp_lines))
        else:
            self._route_card.setVisible(False)

        if sync_overlay and self.game_overlay.is_active():
            self.game_overlay.set_board_index(self._board_idx)
        self._sync_overlay_toggle_btn()

    def _on_board_done_toggled(self, checked: bool) -> None:
        boards = self._boards()
        if self._build is None or not boards:
            return
        b = boards[self._board_idx]
        self.progress.set_board_completed(self._build.id, b.index, checked)
        if self.game_overlay.is_active():
            self.game_overlay.set_board_index(self._board_idx)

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
            "w": max(420, int(self.width())),
            "h": max(520, int(self.height())),
            "opacity": int(self._opacity.value()),
        }

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict) or not layout:
            return
        self._applying_layout = True
        try:
            w = max(420, min(1200, int(layout.get("w", 500))))
            h = max(520, min(1300, int(layout.get("h", 840))))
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
