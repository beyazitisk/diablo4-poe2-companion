from __future__ import annotations

import html
from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.poe2 import Poe2BuildProfile, Poe2LevelingStep, export_to_ggg_build_file
from d4companion.state import ProgressStore


def _esc_qt(text: str) -> str:
    return text.replace("&", "&&")


class Poe2GemSpiritHelperWindow(QWidget):
    """Always-on-top dockable PoE 2 Step-by-Step Leveling, Skill Gems & Spirit Helper (hotkey F4 in PoE 2 mode)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        hotkey_label: str = "F4",
        next_step_hotkey_label: str = "F6",
        passive_hotkey_label: str = "F5",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.progress = progress
        self.lang = lang
        self._on_layout_changed = on_layout_changed
        self.hotkey_label = hotkey_label
        self.next_step_hotkey_label = next_step_hotkey_label
        self.passive_hotkey_label = passive_hotkey_label
        self._applying_layout = False
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._emit_layout)
        self._build: Poe2BuildProfile | None = None
        self._steps: list[Poe2LevelingStep] = []
        self._step_rows: dict[int, dict[str, Any]] = {}
        self._checkboxes: list[tuple[str, QCheckBox]] = []

        self.resize(476, 760)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._title_lbl = QLabel()
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel()
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(95)
        self._opacity.setFixedWidth(68)
        self._opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100.0))
        hdr.addWidget(self._opacity)

        self._reset_btn = QPushButton()
        self._reset_btn.clicked.connect(self._on_reset)
        hdr.addWidget(self._reset_btn)
        root.addLayout(hdr)

        self._sub_lbl = QLabel()
        self._sub_lbl.setStyleSheet("color: #3fb984; font-size: 12px; font-weight: 600;")
        self._sub_lbl.setWordWrap(True)
        root.addWidget(self._sub_lbl)

        # Spirit Reservation Budget card
        self._spirit_card = QFrame()
        self._spirit_card.setObjectName("card")
        spl = QVBoxLayout(self._spirit_card)
        spl.setContentsMargins(10, 6, 10, 6)
        spl.setSpacing(4)
        self._spirit_lbl = QLabel()
        self._spirit_lbl.setWordWrap(True)
        spl.addWidget(self._spirit_lbl)
        self._spirit_bar = QProgressBar()
        self._spirit_bar.setMaximumHeight(11)
        spl.addWidget(self._spirit_bar)
        root.addWidget(self._spirit_card)

        # Active tab progress bar
        self._prog_bar = QProgressBar()
        root.addWidget(self._prog_bar)

        # 2-Tab Workspace: Step-by-Step Order (Default) + Gems & Supports Summary
        self._tabs = QTabWidget()
        self._tabs.currentChanged.connect(lambda _i: self._update_progress())

        # --- Tab 0: Step-by-Step Leveling Order ---
        self._steps_tab = QWidget()
        stl = QVBoxLayout(self._steps_tab)
        stl.setContentsMargins(8, 8, 8, 8)
        stl.setSpacing(7)

        # Hero "NEXT STEP" Card
        self._hero_card = QFrame()
        self._hero_card.setObjectName("accentCard")
        hl = QVBoxLayout(self._hero_card)
        hl.setContentsMargins(11, 9, 11, 9)
        hl.setSpacing(6)

        hero_meta = QHBoxLayout()
        hero_meta.setSpacing(6)
        self._hero_kicker = QLabel()
        self._hero_kicker.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
        )
        hero_meta.addWidget(self._hero_kicker)
        self._hero_pill = QLabel()
        self._hero_pill.setObjectName("pillGold")
        hero_meta.addWidget(self._hero_pill)
        hero_meta.addStretch(1)
        self._hero_cat_lbl = QLabel()
        self._hero_cat_lbl.setStyleSheet("font-size: 10.5px; color: #b8ad9f; font-weight: 700;")
        hero_meta.addWidget(self._hero_cat_lbl)
        hl.addLayout(hero_meta)

        self._hero_action_lbl = QLabel()
        self._hero_action_lbl.setWordWrap(True)
        self._hero_action_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #fff6e5;")
        hl.addWidget(self._hero_action_lbl)

        self._hero_note_lbl = QLabel()
        self._hero_note_lbl.setWordWrap(True)
        self._hero_note_lbl.setStyleSheet("font-size: 11.5px; color: #c7bdb0;")
        hl.addWidget(self._hero_note_lbl)

        hero_btns = QHBoxLayout()
        hero_btns.setSpacing(6)
        self._btn_done_next = QPushButton()
        self._btn_done_next.setObjectName("primaryBtn")
        self._btn_done_next.clicked.connect(self._on_mark_next_done)
        hero_btns.addWidget(self._btn_done_next)

        self._btn_undo = QPushButton()
        self._btn_undo.clicked.connect(self._on_undo_last_step)
        hero_btns.addWidget(self._btn_undo)

        hero_btns.addStretch(1)

        self._jump_lbl = QLabel()
        self._jump_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hero_btns.addWidget(self._jump_lbl)

        self._jump_spin = QSpinBox()
        self._jump_spin.setRange(1, 90)
        self._jump_spin.setValue(1)
        self._jump_spin.setFixedWidth(56)
        hero_btns.addWidget(self._jump_spin)

        self._btn_jump = QPushButton()
        self._btn_jump.clicked.connect(self._on_jump_to_level)
        hero_btns.addWidget(self._btn_jump)
        hl.addLayout(hero_btns)

        stl.addWidget(self._hero_card)

        self._steps_scroll = QScrollArea()
        self._steps_scroll.setWidgetResizable(True)
        self._steps_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._steps_scroll.setWidget(QWidget())
        stl.addWidget(self._steps_scroll, 1)

        # --- Tab 1: Gems & Supports Summary ---
        self._gems_tab = QWidget()
        gtl = QVBoxLayout(self._gems_tab)
        gtl.setContentsMargins(6, 6, 6, 6)
        gtl.setSpacing(6)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(QWidget())
        gtl.addWidget(self._scroll, 1)

        self._tabs.addTab(self._steps_tab, "")
        self._tabs.addTab(self._gems_tab, "")
        root.addWidget(self._tabs, 1)

        self._footer = QLabel()
        self._footer.setStyleSheet("color: #8f857a; font-size: 10.5px;")
        root.addWidget(self._footer)

        self._apply_chrome()

    def _apply_chrome(self) -> None:
        tr_mode = self.lang == "tr"
        t = "PoE 2 Seviye Atlama, Gem & Spirit Paneli" if tr_mode else "PoE 2 Leveling, Gems & Spirit Helper"
        self.setWindowTitle(t)
        self._title_lbl.setText(t)
        self._op_lbl.setText("Opaklık" if tr_mode else "Opacity")
        self._reset_btn.setText("Sıfırla" if tr_mode else "Reset")
        self._tabs.setTabText(
            0, _esc_qt("Adım Adım Sıra (Sv 1 → Endgame)" if tr_mode else "Step-by-Step (Lv 1 → Endgame)")
        )
        self._tabs.setTabText(
            1, _esc_qt("Gem & Destek Özeti" if tr_mode else "Gems & Supports Summary")
        )
        self._btn_done_next.setText("Verdim ✓ (Sıradaki)" if tr_mode else "Done ✓ (Next)")
        self._btn_undo.setText("← Geri" if tr_mode else "← Undo")
        self._jump_lbl.setText("Seviyem:" if tr_mode else "My Level:")
        self._btn_jump.setText("Uygula" if tr_mode else "Jump")
        self._footer.setText(
            f"PoE 2 Yetenek ('G') / Pasif ('P') yanına sabitle • [{self.hotkey_label}] Aç/Kapat • [{self.next_step_hotkey_label}] +1 Adım"
            if tr_mode
            else f"Dock beside PoE 2 Skills ('G') / Passive ('P') • [{self.hotkey_label}] Toggle • [{self.next_step_hotkey_label}] +1 Step"
        )

    def set_context(self, build: Poe2BuildProfile | None, lang: str = "en") -> None:
        self._build = build
        self.lang = lang
        self._apply_chrome()
        self._rebuild()

    def _rebuild(self) -> None:
        self._checkboxes.clear()
        self._step_rows.clear()
        self._steps = []
        tr_mode = self.lang == "tr"

        if self._build is None:
            self._sub_lbl.setText("Aktif PoE 2 build'i seçilmedi." if tr_mode else "No active PoE 2 build.")
            self._spirit_lbl.setText("")
            self._steps_scroll.setWidget(QWidget())
            self._scroll.setWidget(QWidget())
            self._hero_card.hide()
            return

        b = self._build
        asc_txt = f" ({b.ascendancy})" if b.ascendancy else ""
        self._sub_lbl.setText(f"{b.name} — {b.class_name}{asc_txt}")

        used = b.total_spirit_used
        avail = max(100, b.target_spirit)
        self._spirit_bar.setRange(0, max(avail, used, 1))
        self._spirit_bar.setValue(used)
        over = used > avail
        sp_col = "#f28b82" if over else "#5fe39d"
        self._spirit_lbl.setText(
            f"<b style='color:{sp_col};'>Spirit Bütçesi: {used} / {avail} Spirit</b>"
            f" <span style='color:#a89e92; font-size:11px;'>"
            + ("(Kampanya: 100 Temel + Göğüslük/Kolye)" if tr_mode else "(Campaign: 100 Base + Chest/Amulet)")
            + "</span>"
        )

        # Build Tab 0: Step-by-Step Leveling Order
        self._steps = b.resolve_leveling_order()
        self._rebuild_steps_list()

        # Build Tab 1: Gems & Supports Summary
        done_gems = self.progress.get_poe2_checked_gems(b.id)
        gems_container = QWidget()
        content_l = QVBoxLayout(gems_container)
        content_l.setContentsMargins(0, 2, 6, 8)
        content_l.setSpacing(8)

        if not b.skill_groups:
            lbl = QLabel(
                "Bu build dosyasında Skill Gem listesi yok. PoB2 kodu veya .build aktararak otomatik doldurabilirsin."
                if tr_mode
                else "No Skill Gem groups defined in this build profile yet."
            )
            lbl.setWordWrap(True)
            content_l.addWidget(lbl)
        else:
            for grp in b.skill_groups:
                card = QFrame()
                card.setObjectName("okCard" if grp.skill_name in done_gems else "card")
                cl = QVBoxLayout(card)
                cl.setContentsMargins(12, 9, 12, 9)
                cl.setSpacing(4)

                top = QHBoxLayout()
                sp_tag = f"  [{grp.spirit_cost} Spirit]" if grp.spirit_cost > 0 else ""
                cb = QCheckBox(_esc_qt(f"{grp.skill_name}{sp_tag}"))
                cb.setChecked(grp.skill_name in done_gems)
                cb.setStyleSheet("font-weight: 700; color: #f5ecde; font-size: 13px;")
                cb.toggled.connect(lambda st, n=grp.skill_name: self._on_toggle(n, st))
                self._checkboxes.append((grp.skill_name, cb))
                top.addWidget(cb, 1)

                ws_pill = QLabel(f"Set {grp.weapon_set}")
                ws_pill.setObjectName("pillGold")
                top.addWidget(ws_pill)
                cl.addLayout(top)

                if grp.supports:
                    sup_html = " ".join(
                        f"<span style='background:#1f2836; border:1px solid #355070; color:#8ecae6; "
                        f"padding:2px 6px; font-size:11px;'>&nbsp;{html.escape(s)}&nbsp;</span>"
                        for s in grp.supports
                    )
                    sl = QLabel(
                        f"<span style='color:#a89e92; font-size:11px;'>"
                        f"{'Supportlar:' if tr_mode else 'Supports:'}</span> {sup_html}"
                    )
                    sl.setWordWrap(True)
                    cl.addWidget(sl)

                role = grp.role(self.lang)
                if role:
                    rl = QLabel(role)
                    rl.setWordWrap(True)
                    rl.setStyleSheet("color: #b5ab9e; font-size: 11px;")
                    cl.addWidget(rl)

                content_l.addWidget(card)

        content_l.addStretch(1)
        self._scroll.setWidget(gems_container)
        self._update_progress()

    def _rebuild_steps_list(self) -> None:
        self._step_rows.clear()
        container = QWidget()
        list_l = QVBoxLayout(container)
        list_l.setContentsMargins(0, 2, 4, 6)
        list_l.setSpacing(4)

        if self._build is None or not self._steps:
            self._hero_card.hide()
            self._steps_scroll.setWidget(container)
            return

        self._hero_card.show()
        done_set = self.progress.get_poe2_steps_done(self._build.id)

        for st in self._steps:
            row_frame = QFrame()
            row_frame.setObjectName("stepRow")
            rl = QHBoxLayout(row_frame)
            rl.setContentsMargins(8, 5, 8, 5)
            rl.setSpacing(7)

            cb = QCheckBox("")
            cb.setChecked(st.step in done_set)
            cb.setFixedWidth(22)
            cb.toggled.connect(lambda checked, s_num=st.step: self._on_toggle_step(s_num, checked))
            rl.addWidget(cb)

            lvl_lbl = QLabel(st.level_label(self.lang))
            lvl_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lvl_lbl.setFixedWidth(52)
            rl.addWidget(lvl_lbl)

            title_lbl = QLabel(st.title)
            title_lbl.setWordWrap(True)
            rl.addWidget(title_lbl, 1)

            cat_lbl = QLabel(st.act)
            cat_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rl.addWidget(cat_lbl)

            list_l.addWidget(row_frame)
            self._step_rows[st.step] = {
                "step": st,
                "frame": row_frame,
                "cb": cb,
                "lvl": lvl_lbl,
                "title": title_lbl,
                "cat": cat_lbl,
            }

        list_l.addStretch(1)
        self._steps_scroll.setWidget(container)
        self._steps_scroll.verticalScrollBar().setValue(0)
        self._refresh_step_visuals(scroll_to_next=False)

    def _find_next_step(self, done_set: set[int]) -> Poe2LevelingStep | None:
        for st in self._steps:
            if st.step not in done_set:
                return st
        return None

    def _refresh_step_visuals(self, scroll_to_next: bool = False) -> None:
        if self._build is None or not self._steps:
            return
        tr_mode = self.lang == "tr"
        done_set = self.progress.get_poe2_steps_done(self._build.id)
        nxt = self._find_next_step(done_set)
        nxt_num = nxt.step if nxt is not None else -1

        if nxt is None:
            self._hero_card.setObjectName("okCard")
            self._hero_kicker.setText("TAMAMLANDI!" if tr_mode else "ALL DONE!")
            self._hero_kicker.setStyleSheet(
                "font-size: 10.5px; font-weight: 800; color: #5fe39d; letter-spacing: 0.6px;"
            )
            self._hero_pill.setObjectName("pillGreen")
            self._hero_pill.setText(f"{len(self._steps)}/{len(self._steps)}")
            self._hero_cat_lbl.setText("Endgame")
            self._hero_action_lbl.setText(
                "Tüm Seviye Atlama Adımları Tamamlandı!" if tr_mode else "All Leveling Steps Completed!"
            )
            self._hero_note_lbl.setText(
                f"Artık Atlas Waystone haritalarına ve Pinnacle Boss hedeflerine ({self.passive_hotkey_label}) geçebilirsin."
                if tr_mode
                else f"Ready for Atlas Waystones and Pinnacle Bosses (press {self.passive_hotkey_label})."
            )
            self._btn_done_next.setEnabled(False)
        else:
            self._hero_card.setObjectName("accentCard")
            self._hero_kicker.setText("SIRADAKİ ADIM" if tr_mode else "NEXT STEP")
            self._hero_kicker.setStyleSheet(
                "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
            )
            self._hero_pill.setObjectName("pillGold")
            step_lbl = f"Adım #{nxt.step}" if tr_mode else f"Step #{nxt.step}"
            self._hero_pill.setText(f"{nxt.level_label(self.lang)} • {nxt.act} • {step_lbl}")
            self._hero_cat_lbl.setText(nxt.category_label(self.lang))
            self._hero_action_lbl.setText(nxt.title)
            self._hero_note_lbl.setText(nxt.note(self.lang))
            self._btn_done_next.setEnabled(True)

        for w in (self._hero_card, self._hero_pill):
            w.style().unpolish(w)
            w.style().polish(w)

        self._btn_undo.setEnabled(bool(done_set))
        if nxt is not None:
            self._jump_spin.blockSignals(True)
            self._jump_spin.setValue(max(1, min(90, nxt.level)))
            self._jump_spin.blockSignals(False)

        cat_colors = {
            "skill_gem": "#f0eae1",
            "support_gem": "#7cc4f5",
            "spirit_gem": "#5fe39d",
            "notable": "#e8cf9b",
            "ascendancy": "#ecc77d",
            "keystone": "#f5c26b",
            "anoint": "#c9a0f5",
        }

        for s_num, row in self._step_rows.items():
            st: Poe2LevelingStep = row["step"]
            frame: QFrame = row["frame"]
            cb: QCheckBox = row["cb"]
            lvl: QLabel = row["lvl"]
            title: QLabel = row["title"]
            cat: QLabel = row["cat"]

            is_done = s_num in done_set
            is_next = s_num == nxt_num

            cb.blockSignals(True)
            cb.setChecked(is_done)
            cb.blockSignals(False)

            if is_next:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #271f14; border: 1px solid #cfa254; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #5c3e14; color: #fff6e5; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10.5px; font-weight: 700;"
                )
                title.setStyleSheet("border: none; color: #fff6e5; font-size: 12px; font-weight: 700;")
                cat.setStyleSheet("border: none; color: #ecc77d; font-size: 10px; font-weight: 700;")
            elif is_done:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #131c16; border: 1px solid #1f3d2b; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #162b1f; color: #5fe39d; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                title.setStyleSheet(
                    "border: none; color: #7c8c82; font-size: 11.5px; text-decoration: line-through;"
                )
                cat.setStyleSheet("border: none; color: #5f6e64; font-size: 10px;")
            else:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #181512; border: 1px solid #28221d; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #221d18; color: #c9aa71; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                tcol = cat_colors.get(st.category, "#f0eae1")
                title.setStyleSheet(f"border: none; color: {tcol}; font-size: 11.5px; font-weight: 600;")
                cat.setStyleSheet("border: none; color: #8c8276; font-size: 10px;")

        if scroll_to_next and nxt_num in self._step_rows:
            self._steps_scroll.ensureWidgetVisible(self._step_rows[nxt_num]["frame"], 0, 70)

        self._update_progress()

    def _on_toggle_step(self, step_num: int, checked: bool) -> None:
        if self._build is None:
            return
        self.progress.set_poe2_step_done(self._build.id, step_num, checked)
        self._refresh_step_visuals(scroll_to_next=False)

    def _on_mark_next_done(self) -> None:
        if self._build is None:
            return
        done_set = self.progress.get_poe2_steps_done(self._build.id)
        nxt = self._find_next_step(done_set)
        if nxt is None:
            return
        self.progress.set_poe2_step_done(self._build.id, nxt.step, True)
        self._refresh_step_visuals(scroll_to_next=True)

    def mark_next_step_from_hotkey(
        self,
        build: Poe2BuildProfile | None,
        lang: str = "en",
    ) -> tuple[Poe2LevelingStep | None, Poe2LevelingStep | None]:
        """Advance +1 PoE 2 leveling step via F6 hotkey even if the helper window is closed."""
        if build is None:
            return None, None
        if self._build is None or self._build.id != build.id or self.lang != lang:
            self.set_context(build, lang)
        done_set = self.progress.get_poe2_steps_done(build.id)
        nxt = self._find_next_step(done_set)
        if nxt is None:
            return None, None
        self.progress.set_poe2_step_done(build.id, nxt.step, True)
        done_set.add(nxt.step)
        after = self._find_next_step(done_set)
        if self.isVisible():
            self._refresh_step_visuals(scroll_to_next=True)
        return nxt, after

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict):
            return
        self._applying_layout = True
        try:
            w = int(layout.get("w", 0))
            h = int(layout.get("h", 0))
            if w >= 320 and h >= 320:
                self.resize(w, h)
            if "x" in layout and "y" in layout:
                self.move(int(layout["x"]), int(layout["y"]))
        finally:
            self._applying_layout = False

    def _emit_layout(self) -> None:
        if self._applying_layout or self._on_layout_changed is None or not self.isVisible():
            return
        g = self.geometry()
        self._on_layout_changed({"x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()})

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if not self._applying_layout and self.isVisible():
            self._layout_timer.start(400)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if not self._applying_layout and self.isVisible():
            self._layout_timer.start(400)

    def _on_undo_last_step(self) -> None:
        if self._build is None:
            return
        done_set = self.progress.get_poe2_steps_done(self._build.id)
        if not done_set:
            return
        self.progress.set_poe2_step_done(self._build.id, max(done_set), False)
        self._refresh_step_visuals(scroll_to_next=True)

    def _on_jump_to_level(self) -> None:
        if self._build is None or not self._steps:
            return
        target_lv = int(self._jump_spin.value())
        upto = sum(1 for st in self._steps if st.level < target_lv)
        self.progress.set_poe2_steps_upto(self._build.id, upto)
        self._refresh_step_visuals(scroll_to_next=True)

    def _on_toggle(self, gem_name: str, checked: bool) -> None:
        if self._build is not None:
            self.progress.set_poe2_gem_checked(self._build.id, gem_name, checked)
            self._update_progress()

    def _on_reset(self) -> None:
        if self._build is None:
            return
        if self._tabs.currentIndex() == 0:
            self.progress.reset_poe2_steps(self._build.id)
            self._refresh_step_visuals(scroll_to_next=True)
        else:
            self.progress.reset_poe2_gems(self._build.id)
            self._rebuild()

    def _update_progress(self) -> None:
        tr_mode = self.lang == "tr"
        if self._tabs.currentIndex() == 0 and self._build is not None and self._steps:
            total = len(self._steps)
            done = len(self.progress.get_poe2_steps_done(self._build.id))
            self._prog_bar.setRange(0, max(1, total))
            self._prog_bar.setValue(min(done, total))
            self._prog_bar.setFormat(
                f"{done} / {total} {'adım tamamlandı' if tr_mode else 'leveling steps done'}"
            )
        else:
            total = max(1, len(self._checkboxes))
            done = sum(1 for _n, cb in self._checkboxes if cb.isChecked())
            self._prog_bar.setRange(0, total)
            self._prog_bar.setValue(done)
            self._prog_bar.setFormat(
                f"{done} / {len(self._checkboxes)} {'yetenek hazır' if tr_mode else 'skill groups ready'}"
            )


class Poe2PassiveAtlasHelperWindow(QWidget):
    """Always-on-top dockable PoE 2 Passives, Ascendancy Order, Anoint & Atlas Helper (hotkey F5 in PoE 2 mode)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        hotkey_label: str = "F5",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.progress = progress
        self.lang = lang
        self._on_layout_changed = on_layout_changed
        self.hotkey_label = hotkey_label
        self._applying_layout = False
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._emit_layout)
        self._build: Poe2BuildProfile | None = None

        self.resize(470, 740)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._title_lbl = QLabel()
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel()
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(95)
        self._opacity.setFixedWidth(64)
        self._opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100.0))
        hdr.addWidget(self._opacity)

        self._export_btn = QPushButton()
        self._export_btn.setObjectName("primaryBtn")
        self._export_btn.clicked.connect(self._export_ggg_build)
        hdr.addWidget(self._export_btn)

        self._reset_btn = QPushButton()
        self._reset_btn.clicked.connect(self._on_reset)
        hdr.addWidget(self._reset_btn)
        root.addLayout(hdr)

        self._sub_lbl = QLabel()
        self._sub_lbl.setStyleSheet("color: #ecc77d; font-size: 12px; font-weight: 600;")
        root.addWidget(self._sub_lbl)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(QWidget())
        root.addWidget(self._scroll, 1)

        self._footer = QLabel()
        self._footer.setStyleSheet("color: #8f857a; font-size: 10.5px;")
        root.addWidget(self._footer)

        self._apply_chrome()

    def _apply_chrome(self) -> None:
        tr_mode = self.lang == "tr"
        t = "PoE 2 Pasifler, Ascendancy & Atlas Paneli" if tr_mode else "PoE 2 Passives, Ascendancy & Atlas Helper"
        self.setWindowTitle(t)
        self._title_lbl.setText(t)
        self._op_lbl.setText("Opak" if tr_mode else "Op")
        self._export_btn.setText(".build Dışa Aktar" if tr_mode else "Export .build")
        self._reset_btn.setText("Sıfırla" if tr_mode else "Reset")
        self._footer.setText(
            f"PoE 2 Pasif ('P') / Atlas ('U') yanına sabitle • [{self.hotkey_label}] Aç/Kapat"
            if tr_mode
            else f"Dock beside PoE 2 Passive ('P') / Atlas ('U') • [{self.hotkey_label}] Toggle"
        )

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict):
            return
        self._applying_layout = True
        try:
            w = int(layout.get("w", 0))
            h = int(layout.get("h", 0))
            if w >= 320 and h >= 320:
                self.resize(w, h)
            if "x" in layout and "y" in layout:
                self.move(int(layout["x"]), int(layout["y"]))
        finally:
            self._applying_layout = False

    def _emit_layout(self) -> None:
        if self._applying_layout or self._on_layout_changed is None or not self.isVisible():
            return
        g = self.geometry()
        self._on_layout_changed({"x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()})

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if not self._applying_layout and self.isVisible():
            self._layout_timer.start(400)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if not self._applying_layout and self.isVisible():
            self._layout_timer.start(400)

    def set_context(self, build: Poe2BuildProfile | None, lang: str = "en") -> None:
        self._build = build
        self.lang = lang
        self._apply_chrome()
        self._rebuild()

    def _section_card(self, title: str, items: list[str], done_set: set[str], prefix: str, obj_name: str = "card") -> QFrame:
        card = QFrame()
        card.setObjectName(obj_name)
        vl = QVBoxLayout(card)
        vl.setContentsMargins(12, 10, 12, 10)
        vl.setSpacing(6)
        sh = QLabel(title)
        sh.setObjectName("sectionTitle")
        vl.addWidget(sh)
        for txt in items:
            key = f"{prefix}:{txt}"
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            cb = QCheckBox("")
            cb.setChecked(key in done_set)
            cb.setFixedWidth(22)
            cb.toggled.connect(lambda st, k=key: self._on_toggle(k, st))
            row.addWidget(cb, alignment=Qt.AlignmentFlag.AlignTop)
            lbl = QLabel(txt)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #efe8de; font-size: 12px;")
            row.addWidget(lbl, 1)
            vl.addLayout(row)
        return card

    def _rebuild(self) -> None:
        tr_mode = self.lang == "tr"
        container = QWidget()
        content_l = QVBoxLayout(container)
        content_l.setContentsMargins(0, 2, 6, 8)
        content_l.setSpacing(10)

        if self._build is None:
            self._sub_lbl.setText("Aktif PoE 2 build'i yok." if tr_mode else "No active PoE 2 build.")
            self._scroll.setWidget(container)
            return

        b = self._build
        done = self.progress.get_poe2_checked_nodes(b.id)
        self._sub_lbl.setText(
            f"{b.name} • {b.class_name}" + (f" ({b.ascendancy})" if b.ascendancy else "")
        )

        # 1. Amulet Anoint card
        if b.anoint_notable:
            ac = QFrame()
            ac.setObjectName("accentCard")
            al = QVBoxLayout(ac)
            al.setContentsMargins(12, 9, 12, 9)
            emo = " + ".join(b.anoint_emotions) if b.anoint_emotions else "3x Distilled Emotions"
            al.addWidget(
                QLabel(
                    f"<b style='color:#ecc77d;'>{'Kolye Anoint (Instill):' if tr_mode else 'Amulet Anoint (Instill):'}</b> "
                    f"<b style='color:#5fe39d;'>{html.escape(b.anoint_notable)}</b><br>"
                    f"<span style='color:#b5ab9e; font-size:11px;'>{html.escape(emo)}</span>"
                )
            )
            content_l.addWidget(ac)

        # 2. Ascendancy Order
        if b.ascendancy_order:
            content_l.addWidget(
                self._section_card(
                    "Ascendancy Puan Sırası (2 → 4 → 6 → 8)" if tr_mode else "Ascendancy Order (2 → 4 → 6 → 8 pts)",
                    b.ascendancy_order,
                    done,
                    "asc",
                )
            )

        # 3. Keystones & Priority Notables
        nodes = [f"[Keystone] {k}" for k in b.keystones] + list(b.notables)
        if nodes:
            content_l.addWidget(
                self._section_card(
                    "Önemli Keystone & Notable Pasifler" if tr_mode else "Keystones & Priority Notables",
                    nodes,
                    done,
                    "node",
                )
            )

        # 4. Atlas Tree Priorities
        if b.atlas_priorities:
            content_l.addWidget(
                self._section_card(
                    "Atlas Endgame Ağacı Öncelikleri" if tr_mode else "Atlas Endgame Tree Priorities",
                    b.atlas_priorities,
                    done,
                    "atlas",
                )
            )

        content_l.addStretch(1)
        self._scroll.setWidget(container)

    def _on_toggle(self, key: str, checked: bool) -> None:
        if self._build is not None:
            self.progress.set_poe2_node_checked(self._build.id, key, checked)

    def _on_reset(self) -> None:
        if self._build is not None:
            self.progress.reset_poe2_nodes(self._build.id)
            self._rebuild()

    def _export_ggg_build(self) -> None:
        if self._build is None:
            return
        try:
            path = export_to_ggg_build_file(self._build)
            QMessageBox.information(
                self,
                "PoE 2 BuildPlanner Dışa Aktarıldı" if self.lang == "tr" else "Exported to PoE 2 BuildPlanner",
                f"Kaydedildi: {path}" if self.lang == "tr" else f"Saved to: {path}",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))
