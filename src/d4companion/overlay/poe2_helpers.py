from __future__ import annotations

import html

from PySide6.QtCore import Qt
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
    QVBoxLayout,
    QWidget,
)

from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.poe2 import Poe2BuildProfile, export_to_ggg_build_file
from d4companion.state import ProgressStore


class Poe2GemSpiritHelperWindow(QWidget):
    """Always-on-top dockable PoE 2 Skill Gems, Support Links & Spirit Budget Helper (hotkey F4 in PoE 2 mode)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.progress = progress
        self.lang = lang
        self._build: Poe2BuildProfile | None = None
        self._checkboxes: list[tuple[str, QCheckBox]] = []

        self.resize(460, 720)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        self._title_lbl = QLabel()
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel()
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(94)
        self._opacity.setFixedWidth(70)
        self._opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100.0))
        hdr.addWidget(self._opacity)

        self._reset_btn = QPushButton()
        self._reset_btn.clicked.connect(self._on_reset)
        hdr.addWidget(self._reset_btn)
        root.addLayout(hdr)

        self._sub_lbl = QLabel()
        self._sub_lbl.setStyleSheet("color: #3fb984; font-size: 12px; font-weight: 600;")
        root.addWidget(self._sub_lbl)

        # Spirit Reservation Budget card
        self._spirit_card = QFrame()
        self._spirit_card.setObjectName("accentCard")
        spl = QVBoxLayout(self._spirit_card)
        spl.setContentsMargins(12, 8, 12, 8)
        spl.setSpacing(4)
        self._spirit_lbl = QLabel()
        self._spirit_lbl.setWordWrap(True)
        spl.addWidget(self._spirit_lbl)
        self._spirit_bar = QProgressBar()
        self._spirit_bar.setMaximumHeight(12)
        spl.addWidget(self._spirit_bar)
        root.addWidget(self._spirit_card)

        # Gem setup progress
        self._prog_bar = QProgressBar()
        self._prog_bar.setMaximumHeight(14)
        root.addWidget(self._prog_bar)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._container = QWidget()
        self._content_l = QVBoxLayout(self._container)
        self._content_l.setContentsMargins(0, 0, 6, 0)
        self._content_l.setSpacing(8)
        self._scroll.setWidget(self._container)
        root.addWidget(self._scroll, 1)

        self._footer = QLabel()
        self._footer.setStyleSheet("color: #8f857a; font-size: 10.5px;")
        root.addWidget(self._footer)

        self._apply_chrome()

    def _apply_chrome(self) -> None:
        tr_mode = self.lang == "tr"
        t = "PoE 2 Yetenek Taşları & Spirit Paneli" if tr_mode else "PoE 2 Skill Gems & Spirit Helper"
        self.setWindowTitle(t)
        self._title_lbl.setText(t)
        self._op_lbl.setText("Opaklık" if tr_mode else "Opacity")
        self._reset_btn.setText("Sıfırla" if tr_mode else "Reset")
        self._footer.setText(
            "PoE 2 Yetenek Ekranı ('G') yanına sabitle • [F4] Aç/Kapat"
            if tr_mode
            else "Dock beside PoE 2 Skills Panel ('G') • [F4] Toggle"
        )

    def set_context(self, build: Poe2BuildProfile | None, lang: str = "en") -> None:
        self._build = build
        self.lang = lang
        self._apply_chrome()
        self._rebuild()

    def _clear_content(self) -> None:
        self._checkboxes.clear()
        while self._content_l.count():
            it = self._content_l.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()

    def _rebuild(self) -> None:
        self._clear_content()
        tr_mode = self.lang == "tr"
        if self._build is None:
            self._sub_lbl.setText("Aktif PoE 2 build'i seçilmedi." if tr_mode else "No active PoE 2 build.")
            self._spirit_lbl.setText("")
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

        done = self.progress.get_poe2_checked_gems(b.id)
        if not b.skill_groups:
            lbl = QLabel(
                "Bu build dosyasında Skill Gem listesi yok. PoB2 kodu veya .build aktararak otomatik doldurabilirsin."
                if tr_mode
                else "No Skill Gem groups defined in this build profile yet."
            )
            lbl.setWordWrap(True)
            self._content_l.addWidget(lbl)
        else:
            for grp in b.skill_groups:
                card = QFrame()
                card.setObjectName("okCard" if grp.skill_name in done else "card")
                cl = QVBoxLayout(card)
                cl.setContentsMargins(12, 9, 12, 9)
                cl.setSpacing(4)

                top = QHBoxLayout()
                sp_tag = f"  [{grp.spirit_cost} Spirit]" if grp.spirit_cost > 0 else ""
                cb = QCheckBox(f"{grp.skill_name}{sp_tag}")
                cb.setChecked(grp.skill_name in done)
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

                self._content_l.addWidget(card)

        self._content_l.addStretch(1)
        self._update_progress()

    def _on_toggle(self, gem_name: str, checked: bool) -> None:
        if self._build is not None:
            self.progress.set_poe2_gem_checked(self._build.id, gem_name, checked)
            self._update_progress()

    def _on_reset(self) -> None:
        if self._build is not None:
            self.progress.reset_poe2_gems(self._build.id)
            self._rebuild()

    def _update_progress(self) -> None:
        total = max(1, len(self._checkboxes))
        done = sum(1 for _n, cb in self._checkboxes if cb.isChecked())
        self._prog_bar.setRange(0, total)
        self._prog_bar.setValue(done)
        self._prog_bar.setFormat(
            f"{done} / {len(self._checkboxes)} {'yetenek hazır' if self.lang == 'tr' else 'skill groups ready'}"
        )


class Poe2PassiveAtlasHelperWindow(QWidget):
    """Always-on-top dockable PoE 2 Passives, Ascendancy Order, Anoint & Atlas Helper (hotkey F5 in PoE 2 mode)."""

    def __init__(
        self,
        progress: ProgressStore,
        lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.progress = progress
        self.lang = lang
        self._build: Poe2BuildProfile | None = None

        self.resize(470, 740)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        self._title_lbl = QLabel()
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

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
        self._container = QWidget()
        self._content_l = QVBoxLayout(self._container)
        self._content_l.setContentsMargins(0, 0, 6, 0)
        self._content_l.setSpacing(10)
        self._scroll.setWidget(self._container)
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
        self._export_btn.setText(".build Dışa Aktar" if tr_mode else "Export .build")
        self._reset_btn.setText("Sıfırla" if tr_mode else "Reset")
        self._footer.setText(
            "PoE 2 Pasif ('P') / Atlas ('U') yanına sabitle • [F5] Aç/Kapat"
            if tr_mode
            else "Dock beside PoE 2 Passive ('P') / Atlas ('U') • [F5] Toggle"
        )

    def set_context(self, build: Poe2BuildProfile | None, lang: str = "en") -> None:
        self._build = build
        self.lang = lang
        self._apply_chrome()
        self._rebuild()

    def _clear_content(self) -> None:
        while self._content_l.count():
            it = self._content_l.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()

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
        self._clear_content()
        tr_mode = self.lang == "tr"
        if self._build is None:
            self._sub_lbl.setText("Aktif PoE 2 build'i yok." if tr_mode else "No active PoE 2 build.")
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
            self._content_l.addWidget(ac)

        # 2. Ascendancy Order
        if b.ascendancy_order:
            self._content_l.addWidget(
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
            self._content_l.addWidget(
                self._section_card(
                    "Önemli Keystone & Notable Pasifler" if tr_mode else "Keystones & Priority Notables",
                    nodes,
                    done,
                    "node",
                )
            )

        # 4. Atlas Tree Priorities
        if b.atlas_priorities:
            self._content_l.addWidget(
                self._section_card(
                    "Atlas Endgame Ağacı Öncelikleri" if tr_mode else "Atlas Endgame Tree Priorities",
                    b.atlas_priorities,
                    done,
                    "atlas",
                )
            )

        self._content_l.addStretch(1)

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
