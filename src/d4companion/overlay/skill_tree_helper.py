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
from d4companion.i18n import cluster_label, tr
from d4companion.overlay.theme import DESKTOP_THEME_QSS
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
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        self._title_lbl = QLabel(tr("skill_helper_title", self.lang))
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel(tr("opacity_label", self.lang))
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(94)
        self._opacity.setFixedWidth(70)
        self._opacity.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100.0))
        hdr.addWidget(self._opacity)

        self._btn_reset = QPushButton(tr("reset_btn", self.lang))
        self._btn_reset.clicked.connect(self._reset_progress)
        hdr.addWidget(self._btn_reset)
        root.addLayout(hdr)

        self._sub_lbl = QLabel("")
        self._sub_lbl.setStyleSheet("font-size: 11.5px; color: #a89e92;")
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

        self._footer_lbl = QLabel(tr("skill_footer", self.lang, hotkey="F4"))
        self._footer_lbl.setStyleSheet("font-size: 10.5px; color: #7c7267;")
        root.addWidget(self._footer_lbl)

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
        self._op_lbl.setText(tr("opacity_label", self.lang))
        self._btn_reset.setText(tr("reset_btn", self.lang))
        self._footer_lbl.setText(tr("skill_footer", self.lang, hotkey="F4"))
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
            warn_card.setObjectName("warnCard")
            wl = QVBoxLayout(warn_card)
            lbl = QLabel(
                f"<b>{tr('no_dlc_alert', self.lang)}: {cls_adv.title}</b><br>{cls_adv.alternative}"
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #f5c26b; font-size: 11.5px;")
            wl.addWidget(lbl)
            self._content_layout.addWidget(warn_card)

        skills = self._build.skills
        if skills is None or (not skills.skill_bar and not skills.allocations):
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            l = QLabel(tr("no_skills_msg", self.lang))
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
            hdr.setStyleSheet("color: #cfa254; font-size: 12px;")
            bl.addWidget(hdr)

            bar_keys = ["Sol", "Sağ", "1", "2", "3", "4"] if self.lang == "tr" else _BAR_KEYS
            row = QHBoxLayout()
            row.setSpacing(4)
            for idx, sk_name in enumerate(skills.skill_bar[:6]):
                key_lbl = bar_keys[idx] if idx < len(bar_keys) else str(idx + 1)
                slot_box = QLabel(
                    f"<div style='text-align:center;'><span style='color:#9e9283;font-size:9.5px;'>{key_lbl}</span>"
                    f"<br><b style='color:#f5ecde;font-size:10.5px;'>{sk_name}</b></div>"
                )
                slot_box.setWordWrap(True)
                slot_box.setStyleSheet(
                    "background-color: #211d19; border: 1px solid #3c342c; border-radius: 5px; padding: 4px;"
                )
                row.addWidget(slot_box, 1)
            bl.addLayout(row)
            self._content_layout.addWidget(bar_card)

        # 2. Class Mechanic card
        if skills.class_mechanic:
            cm_card = QFrame()
            cm_card.setObjectName("card")
            cl = QVBoxLayout(cm_card)
            lines = [f"<b style='color:#cfa254;'>{tr('class_mechanic', self.lang)}</b>"]
            if skills.class_mechanic.get("technique"):
                lines.append(f"{tr('technique_slot', self.lang)}: <b>{skills.class_mechanic['technique']}</b>")
            if isinstance(skills.class_mechanic.get("weapon_assignments"), dict):
                assigns = ", ".join(f"{k} → {v}" for k, v in skills.class_mechanic["weapon_assignments"].items())
                lines.append(f"{tr('weapon_assignments', self.lang)}: {assigns}")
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

        kind_tr = {"passive": "PASİF", "key_passive": "ANA PASİF", "upgrade": "GELİŞTİRME"}
        kind_en = {"passive": "PASSIVE", "key_passive": "KEY PASSIVE", "upgrade": "UPGRADE"}
        kmap = kind_tr if self.lang == "tr" else kind_en

        for cluster in sorted(by_cluster.keys(), key=_cluster_sort_key):
            cl_hdr = QLabel(f"  {cluster_label(cluster, self.lang).upper()}")
            cl_hdr.setStyleSheet("color: #cfa254; font-weight: 700; font-size: 11px; margin-top: 4px;")
            self._content_layout.addWidget(cl_hdr)

            for alloc in by_cluster[cluster]:
                card = QFrame()
                card.setObjectName("card")
                vl = QVBoxLayout(card)
                vl.setContentsMargins(10, 7, 10, 7)
                vl.setSpacing(3)

                pts_str = f"{alloc.points}/{alloc.max_points}" if alloc.max_points else f"{alloc.points}"
                kind_tag = f" [{kmap[alloc.kind]}]" if alloc.kind in kmap else ""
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
        self._prog.setFormat(tr("skills_progress", self.lang, done=done, total=total))
