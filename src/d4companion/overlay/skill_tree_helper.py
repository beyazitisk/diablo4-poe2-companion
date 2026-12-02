from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import BuildProfile
from d4companion.data import DlcConfig, lookup_dlc_class, lookup_dlc_skill
from d4companion.i18n import tr
from d4companion.state import ProgressStore

_SKILL_NOTES_PATH = Path(__file__).resolve().parents[1] / "data" / "skill_notes.yaml"
_BAR_KEYS = ["LMB", "RMB", "1", "2", "3", "4"]
_CLUSTER_ORDER = [
    "Basic",
    "Core",
    "Fury",
    "Spirit",
    "Minor Destruction",
    "Major Destruction",
    "Combat",
    "Essence",
    "Defensive",
    "Brawling",
    "Subterfuge",
    "Conjuration",
    "Wrath",
    "Summoning",
    "Macabre",
    "Weapon Mastery",
    "Mastery",
    "Imbuement",
    "Agility",
    "Companion",
    "Corruption",
    "Ultimate",
    "Key Passive",
    "Passive",
    "Active Skill",
]


@lru_cache(maxsize=1)
def _load_skill_notes() -> dict[str, dict[str, str]]:
    if not _SKILL_NOTES_PATH.exists():
        return {}
    raw = yaml.safe_load(_SKILL_NOTES_PATH.read_text(encoding="utf-8")) or {}
    return dict(raw.get("skills") or {})


def lookup_skill_note(skill_name: str, explicit_note: str | None = None, lang: str = "en") -> str | None:
    notes = _load_skill_notes()
    entry = notes.get(skill_name.strip().lower())
    if entry:
        if lang == "tr" and entry.get("tr"):
            return str(entry["tr"])
        if entry.get("en"):
            return str(entry["en"])
    return explicit_note


class SkillTreeHelperWindow(QWidget):
    """Always-on-top dockable Skill Tree Distribution Assistant (hotkey F4)."""

    def __init__(
        self,
        progress: ProgressStore,
        dlc_config: DlcConfig | None = None,
        lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        self.progress = progress
        self.dlc_config = dlc_config or DlcConfig()
        self.lang = lang
        self._build: BuildProfile | None = None
        self._checkboxes: list[tuple[str, QCheckBox]] = []

        self.setWindowTitle(tr("skill_helper_title", self.lang))
        self.resize(450, 720)
        self.setStyleSheet(
            """
            QWidget { background-color: #141210; color: #e8e0d5; font-family: "Segoe UI", sans-serif; }
            QFrame#card { background-color: #1c1916; border: 1px solid #3c3329; border-radius: 6px; }
            QFrame#dlcWarn { background-color: #2f2014; border: 1px solid #c97a2b; border-radius: 6px; }
            QPushButton { background-color: #26201b; border: 1px solid #5a4b3c; padding: 4px 10px; border-radius: 4px; color: #f0e6d8; }
            QPushButton:hover { background-color: #362d25; }
            QCheckBox { font-weight: 700; font-size: 12.5px; color: #f5e6c8; spacing: 8px; }
            QCheckBox::indicator { width: 16px; height: 16px; border-radius: 3px; border: 1px solid #8a7355; background: #141210; }
            QCheckBox::indicator:checked { background: #2ecc71; border-color: #2ecc71; }
            QProgressBar { background: #221d18; border: 1px solid #4a3f34; border-radius: 4px; text-align: center; height: 18px; color: #f5e6c8; font-size: 11px; }
            QProgressBar::chunk { background: #c89b3c; border-radius: 3px; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        self._title_lbl = QLabel(tr("skill_helper_title", self.lang))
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

        self._btn_reset = QPushButton("Reset")
        self._btn_reset.clicked.connect(self._reset_progress)
        hdr.addWidget(self._btn_reset)
        root.addLayout(hdr)

        self._sub_lbl = QLabel("")
        self._sub_lbl.setStyleSheet("font-size: 11.5px; color: #b5a998;")
        self._sub_lbl.setWordWrap(True)
        root.addWidget(self._sub_lbl)

        self._prog = QProgressBar()
        root.addWidget(self._prog)

        # Scrollable body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(2, 2, 6, 8)
        self._content_layout.setSpacing(8)
        scroll.setWidget(self._content)
        root.addWidget(scroll, 1)

        footer = QLabel(
            "Oyun içinde 'A' (Skill Tree) açıp yanına koy • [F4] Aç/Kapat"
            if self.lang == "tr"
            else "Dock beside Diablo IV Skill Tree ('A') — no Alt-Tab needed • [F4] Toggle"
        )
        footer.setStyleSheet("font-size: 10.5px; color: #8c8276;")
        self._footer_lbl = footer
        root.addWidget(footer)

    def _clear_content(self) -> None:
        self._checkboxes.clear()
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def set_context(self, build: BuildProfile | None, dlc_config: DlcConfig, lang: str) -> None:
        self._build = build
        self.dlc_config = dlc_config
        self.lang = lang
        self.setWindowTitle(tr("skill_helper_title", self.lang))
        self._title_lbl.setText(tr("skill_helper_title", self.lang))
        self._footer_lbl.setText(
            "Oyun içinde 'A' (Skill Tree) açıp yanına koy • [F4] Aç/Kapat"
            if self.lang == "tr"
            else "Dock beside Diablo IV Skill Tree ('A') — no Alt-Tab needed • [F4] Toggle"
        )
        self._rebuild()

    def _rebuild(self) -> None:
        self._clear_content()
        if self._build is None:
            self._sub_lbl.setText("No build selected." if self.lang == "en" else "Aktif build seçilmedi.")
            self._prog.setRange(0, 1)
            self._prog.setValue(0)
            return

        self._sub_lbl.setText(
            f"{self._build.name} ({self._build.class_name}) • {self.dlc_config.label(self.lang)}"
        )

        # DLC Class alert (e.g. Spiritborn / Warlock when No-DLC)
        cls_adv = lookup_dlc_class(self._build.class_name, self.dlc_config, lang=self.lang)
        if cls_adv is not None and not cls_adv.is_owned:
            warn_card = QFrame()
            warn_card.setObjectName("dlcWarn")
            wl = QVBoxLayout(warn_card)
            lbl = QLabel(
                f"<b>{tr('no_dlc_alert', self.lang)}: {cls_adv.title}</b><br>{cls_adv.alternative}"
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #fde3a7; font-size: 11.5px;")
            wl.addWidget(lbl)
            self._content_layout.addWidget(warn_card)

        skills = self._build.skills
        if skills is None or (not skills.skill_bar and not skills.allocations):
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            msg = (
                "Bu build dosyasında Skill Tree verisi bulunmuyor.\n"
                "Build Manager'dan bir Maxroll rehberi aktarırsan tüm yetenek puanları, Action Bar ve sınıf mekaniği otomatik çıkar!"
                if self.lang == "tr"
                else "This build profile does not include Skill Tree data yet.\n"
                "Import any Maxroll build URL in Build Manager to auto-extract full Skill Tree points, Action Bar, and Class Mechanics!"
            )
            l = QLabel(msg)
            l.setWordWrap(True)
            l.setStyleSheet("color: #c4b9aa; font-size: 12px;")
            el.addWidget(l)
            self._content_layout.addWidget(empty)
            self._content_layout.addStretch(1)
            self._prog.setRange(0, 1)
            self._prog.setValue(0)
            return

        # 1. Action Bar card
        if skills.skill_bar:
            bar_card = QFrame()
            bar_card.setObjectName("card")
            bl = QVBoxLayout(bar_card)
            bl.setSpacing(6)
            hdr = QLabel(f"<b>{tr('action_bar', self.lang)}</b>")
            hdr.setStyleSheet("color: #d9b878; font-size: 12px;")
            bl.addWidget(hdr)

            row = QHBoxLayout()
            row.setSpacing(4)
            for idx, sk_name in enumerate(skills.skill_bar[:6]):
                key_lbl = _BAR_KEYS[idx] if idx < len(_BAR_KEYS) else str(idx + 1)
                slot_box = QLabel(f"<div style='text-align:center;'><span style='color:#9e9283;font-size:9.5px;'>{key_lbl}</span><br><b style='color:#f5e6c8;font-size:10.5px;'>{sk_name}</b></div>")
                slot_box.setWordWrap(True)
                slot_box.setStyleSheet(
                    "background-color: #25201b; border: 1px solid #4e4235; border-radius: 4px; padding: 4px;"
                )
                row.addWidget(slot_box, 1)
            bl.addLayout(row)
            self._content_layout.addWidget(bar_card)

        # 2. Class Mechanic card
        if skills.class_mechanic:
            cm_card = QFrame()
            cm_card.setObjectName("card")
            cl = QVBoxLayout(cm_card)
            lines = [f"<b style='color:#d9b878;'>{tr('class_mechanic', self.lang)}</b>"]
            if skills.class_mechanic.get("technique"):
                lines.append(f"Technique Slot: <b>{skills.class_mechanic['technique']}</b>")
            if isinstance(skills.class_mechanic.get("weapon_assignments"), dict):
                assigns = ", ".join(f"{k} -> {v}" for k, v in skills.class_mechanic["weapon_assignments"].items())
                lines.append(f"Arsenal: {assigns}")
            for k, v in skills.class_mechanic.items():
                if k not in ("technique", "weapon_assignments"):
                    lines.append(f"{k.replace('_', ' ').title()}: <b>{v}</b>")
            lbl = QLabel("<br>".join(lines))
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 11.5px; color: #e2d9cb;")
            cl.addWidget(lbl)
            self._content_layout.addWidget(cm_card)

        # 3. Cluster-grouped Skill Allocations checklist
        checked_set = self.progress.get_checked_skills(self._build.id)
        by_cluster: dict[str, list[Any]] = {}
        for alloc in skills.allocations:
            by_cluster.setdefault(alloc.cluster or "Core", []).append(alloc)

        def _cluster_sort_key(c: str) -> tuple[int, str]:
            try:
                return (_CLUSTER_ORDER.index(c), c)
            except ValueError:
                return (99, c)

        for cluster in sorted(by_cluster.keys(), key=_cluster_sort_key):
            cl_hdr = QLabel(f"  {cluster.upper()}")
            cl_hdr.setStyleSheet("color: #c89b3c; font-weight: 700; font-size: 11px; margin-top: 4px;")
            self._content_layout.addWidget(cl_hdr)

            for alloc in by_cluster[cluster]:
                card = QFrame()
                card.setObjectName("card")
                vl = QVBoxLayout(card)
                vl.setContentsMargins(8, 6, 8, 6)
                vl.setSpacing(3)

                pts_str = f"{alloc.points}/{alloc.max_points}" if alloc.max_points else f"{alloc.points} pts"
                kind_tag = f" [{alloc.kind.replace('_', ' ').upper()}]" if alloc.kind != "active" else ""
                cb = QCheckBox(f"{alloc.name}  ({pts_str}){kind_tag}")
                cb.setChecked(alloc.name in checked_set)
                cb.toggled.connect(lambda state, n=alloc.name: self._on_toggle_skill(n, state))
                vl.addWidget(cb)
                self._checkboxes.append((alloc.name, cb))

                if alloc.upgrades:
                    up_lbl = QLabel("  + " + " • ".join(alloc.upgrades))
                    up_lbl.setWordWrap(True)
                    up_lbl.setStyleSheet("color: #7cc4f5; font-size: 11px;")
                    vl.addWidget(up_lbl)

                note = lookup_skill_note(alloc.name, alloc.note, lang=self.lang)
                if note:
                    nl = QLabel(f"  {note}")
                    nl.setWordWrap(True)
                    nl.setStyleSheet("color: #b4a99b; font-size: 11px;")
                    vl.addWidget(nl)

                # DLC Skill check -> No-DLC swap recommendation!
                sk_adv = lookup_dlc_skill(alloc.name, self.dlc_config, lang=self.lang)
                if sk_adv is not None and not sk_adv.is_owned:
                    swap_lbl = QLabel(
                        f"  <b>[{tr('no_dlc_alert', self.lang)}]:</b> {sk_adv.alternative}"
                    )
                    swap_lbl.setWordWrap(True)
                    swap_lbl.setStyleSheet(
                        "background-color: #3a2612; color: #fde3a7; font-size: 11px; padding: 4px; border-radius: 3px;"
                    )
                    vl.addWidget(swap_lbl)

                self._content_layout.addWidget(card)

        self._content_layout.addStretch(1)
        self._update_progress_bar()

    def _on_toggle_skill(self, skill_name: str, checked: bool) -> None:
        if self._build is not None:
            self.progress.set_skill_checked(self._build.id, skill_name, checked)
            self._update_progress_bar()

    def _reset_progress(self) -> None:
        if self._build is None:
            return
        self.progress.reset_skills(self._build.id)
        for _name, cb in self._checkboxes:
            cb.setChecked(False)
        self._update_progress_bar()

    def _update_progress_bar(self) -> None:
        total = len(self._checkboxes)
        done = sum(1 for _n, cb in self._checkboxes if cb.isChecked())
        self._prog.setRange(0, max(1, total))
        self._prog.setValue(done)
        self._prog.setFormat(
            f"{done}/{total} yetenek tamamlandı" if self.lang == "tr" else f"{done}/{total} skills allocated"
        )
