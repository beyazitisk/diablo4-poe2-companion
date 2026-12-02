from __future__ import annotations

import html
import os
import sys
import webbrowser
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    BuildProfile,
    ImportResult,
    export_d4lf_yaml,
    export_filter_checklist,
    import_build,
    load_build_profile,
)
from d4companion.data import DlcConfig, lookup_aspect_source, lookup_unique_source
from d4companion.paths import get_builds_dir


class _FetchImportWorker(QThread):
    completed = Signal(object)

    def __init__(self, raw: str, builds_dir: Path, override_name: str | None) -> None:
        super().__init__()
        self._raw = raw
        self._builds_dir = builds_dir
        self._override_name = override_name

    def run(self) -> None:
        try:
            res = import_build(self._raw, builds_dir=self._builds_dir, override_name=self._override_name)
        except Exception as exc:
            res = ImportResult(success=False, error=f"Unexpected error: {exc}")
        self.completed.emit(res)


def _render_build_preview_html(profile: BuildProfile, warnings: list[str] | None = None) -> str:
    esc = html.escape
    extras: list[str] = []
    if profile.skills and (profile.skills.skill_bar or profile.skills.allocations):
        extras.append(f"Skills ({len(profile.skills.allocations)})")
    if profile.paragon and profile.paragon.boards:
        extras.append(f"Paragon ({len(profile.paragon.boards)} boards)")
    if profile.mercenary and profile.mercenary.primary:
        extras.append(f"Merc: {profile.mercenary.primary}")
    if profile.talisman and (profile.talisman.seal or profile.talisman.charms):
        extras.append(f"Talisman/Charms ({len(profile.talisman.charms)})")
    extra_str = (" &bull; " + " &bull; ".join(extras)) if extras else ""

    parts: list[str] = [
        f"<h2 style='color:#f5e6c8; margin-bottom:2px;'>{esc(profile.name)}</h2>",
        f"<div style='color:#a99d8d; font-size:12px; margin-bottom:6px;'>"
        f"{esc(profile.class_name)} &bull; {len(profile.slots)} slots &bull; Min Item Power {profile.min_item_power}{extra_str}</div>",
    ]
    if profile.description:
        parts.append(f"<div style='color:#c7bfb2; font-size:11.5px; margin-bottom:8px;'>{esc(profile.description)}</div>")

    if warnings:
        w_items = "".join(f"<li>{esc(w)}</li>" for w in warnings)
        parts.append(
            f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-bottom:8px;'><tr>"
            f"<td style='background-color:#3a2810; color:#fde3a7; font-size:11.5px;'>"
            f"<b>Import Notes ({len(warnings)}):</b><ul style='margin:3px 0 0 16px;'>{w_items}</ul>"
            f"</td></tr></table>"
        )

    parts.append("<table width='100%' cellspacing='3' cellpadding='6' style='background-color:#1c1917;'>")
    parts.append(
        "<tr style='color:#a99d8d; font-size:11px;'>"
        "<th align='left'>Slot</th>"
        "<th align='left'>Target Unique / Aspect &amp; Drop Source</th>"
        "<th align='left'>Priority Affixes &amp; Tempers</th></tr>"
    )
    for slot_name, rules in profile.slots.items():
        slot_lbl = slot_name.replace("_", " ").title()
        targets: list[str] = []
        for u in rules.preferred_uniques:
            src = lookup_unique_source(u.name, u.source)
            targets.append(
                f"<div style='color:#e8c474;'><b>&#9733; {esc(u.name)}</b>"
                f"<br><span style='color:#9c9184; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        for a in rules.preferred_aspects:
            src = lookup_aspect_source(a.name, a.source)
            targets.append(
                f"<div style='color:#f0a868;'><b>&#9733; {esc(a.name)}</b>"
                f"<br><span style='color:#9c9184; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        if not targets:
            targets.append("<span style='color:#7d7469;'>Any Legendary</span>")

        aff_bits: list[str] = []
        for ap in rules.affixes[:5]:
            disp = ap.display_name or ap.key.replace("_", " ").title()
            color = "#58d68d" if ap.priority == "core" else ("#b5e3c7" if ap.priority == "high" else "#c7bfb2")
            aff_bits.append(f"<span style='color:{color};'>{esc(disp)}</span>")
        aff_html = ", ".join(aff_bits) if aff_bits else "<span style='color:#7d7469;'>—</span>"
        if rules.recommended_tempers:
            aff_html += (
                f"<br><span style='color:#9ec5e0; font-size:10.5px;'>"
                f"Tempers: {esc(', '.join(rules.recommended_tempers))}</span>"
            )
        if rules.recommended_gems:
            aff_html += (
                f"<br><span style='color:#b8b0a4; font-size:10.5px;'>"
                f"Gems/Runes: {esc(', '.join(rules.recommended_gems))}</span>"
            )

        parts.append(
            f"<tr style='font-size:11.5px; border-top:1px solid #2b2622;'>"
            f"<td valign='top' style='color:#f5e6c8; font-weight:700;'>{esc(slot_lbl)}</td>"
            f"<td valign='top'>{''.join(targets)}</td>"
            f"<td valign='top'>{aff_html}</td>"
            f"</tr>"
        )
    parts.append("</table>")
    return "".join(parts)


class BuildManagerDialog(QDialog):
    """Simple GUI to copy/import builds from Maxroll, D4Builds, or Mobalytics and manage builds/."""

    def __init__(
        self,
        builds_dir: Path | None = None,
        active_build_id: str | None = None,
        on_activate_build: Callable[[BuildProfile], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.builds_dir = builds_dir or get_builds_dir()
        self.active_build_id = active_build_id
        self.on_activate_build = on_activate_build
        self._worker: _FetchImportWorker | None = None
        self._entries: list[tuple[Path, BuildProfile]] = []
        self._last_warnings: dict[str, list[str]] = {}
        self.selected_profile: BuildProfile | None = None

        self.setWindowTitle("Diablo IV Build Companion — Build Importer & Manager")
        self.resize(960, 650)
        self.setStyleSheet(
            """
            QDialog, QWidget {
                background-color: #141210;
                color: #e6dfd5;
                font-family: "Segoe UI", sans-serif;
            }
            QFrame#importBox {
                background-color: #1b1815;
                border: 1px solid #4a3d2f;
                border-radius: 6px;
            }
            QLineEdit, QPlainTextEdit, QListWidget, QTextBrowser {
                background-color: #1c1917;
                color: #f0ebe3;
                border: 1px solid #3c342d;
                border-radius: 4px;
                padding: 5px;
                font-size: 12px;
            }
            QListWidget::item {
                padding: 6px 8px;
                border-bottom: 1px solid #26221e;
            }
            QListWidget::item:selected {
                background-color: #362b1f;
                color: #f5e6c8;
            }
            QPushButton {
                background-color: #2a241e;
                color: #f5e6c8;
                border: 1px solid #8a6d3b;
                border-radius: 4px;
                padding: 6px 12px;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #3a3128;
            }
            QPushButton#primaryBtn {
                background-color: #5c3a10;
                border: 1px solid #d4a44c;
                color: #fff5de;
            }
            QPushButton#primaryBtn:hover {
                background-color: #754b16;
            }
            QPushButton:disabled {
                color: #7d7469;
                border-color: #3a332b;
            }
            """
        )

        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(10)

        # --- Top Panel: Copy / Import from Website ---
        import_box = QFrame(self)
        import_box.setObjectName("importBox")
        ib_layout = QVBoxLayout(import_box)
        ib_layout.setContentsMargins(12, 10, 12, 10)
        ib_layout.setSpacing(8)

        # Quick browser links + 1-click clipboard button
        top_bar = QHBoxLayout()
        lbl_hdr = QLabel("<b>Import Build from Website</b>")
        lbl_hdr.setStyleSheet("color: #e8c474; font-size: 13px; background: transparent;")
        top_bar.addWidget(lbl_hdr)
        top_bar.addStretch(1)

        for site_label, site_url in (
            ("Open Maxroll", "https://maxroll.gg/d4/build-guides"),
            ("Open D4Builds", "https://d4builds.gg/builds/"),
            ("Open Mobalytics", "https://mobalytics.gg/diablo-4/builds"),
        ):
            btn_site = QPushButton(site_label, import_box)
            btn_site.setToolTip(f"Open {site_url} in your browser")
            btn_site.clicked.connect(lambda _=False, u=site_url: webbrowser.open(u))
            top_bar.addWidget(btn_site)

        self._btn_clip = QPushButton("Paste from Clipboard && Import", import_box)
        self._btn_clip.setObjectName("primaryBtn")
        self._btn_clip.setToolTip(
            "Copy a Maxroll/D4Builds URL OR highlight & Ctrl+C a Mobalytics gear section, then click here!"
        )
        self._btn_clip.clicked.connect(self._import_from_clipboard)
        top_bar.addWidget(self._btn_clip)
        ib_layout.addLayout(top_bar)

        lbl_help = QLabel(
            "Copy a <b>Maxroll</b> or <b>D4Builds</b> URL, or highlight &amp; <b>Ctrl+C</b> any gear/affix list "
            "(works great for <b>Mobalytics</b>), then click <b>Paste from Clipboard &amp; Import</b> — or paste manually below:"
        )
        lbl_help.setWordWrap(True)
        lbl_help.setStyleSheet("color: #b8afa2; font-size: 11.5px; background: transparent;")
        ib_layout.addWidget(lbl_help)

        input_row = QHBoxLayout()
        self._paste_box = QPlainTextEdit(import_box)
        self._paste_box.setMaximumHeight(82)
        self._paste_box.setPlaceholderText(
            "Paste Maxroll / D4Builds URL here  —  OR paste copied gear/affix text from Mobalytics / any guide..."
        )
        input_row.addWidget(self._paste_box, stretch=4)

        right_controls = QVBoxLayout()
        self._name_edit = QLineEdit(import_box)
        self._name_edit.setPlaceholderText("Optional custom build name")
        right_controls.addWidget(self._name_edit)

        self._btn_import = QPushButton("Import Build", import_box)
        self._btn_import.setObjectName("primaryBtn")
        self._btn_import.clicked.connect(self._import_from_box)
        right_controls.addWidget(self._btn_import)
        input_row.addLayout(right_controls, stretch=1)
        ib_layout.addLayout(input_row)

        self._status_lbl = QLabel("")
        self._status_lbl.setStyleSheet("color: #e8c474; font-size: 11.5px; background: transparent;")
        ib_layout.addWidget(self._status_lbl)

        root_layout.addWidget(import_box)

        # --- Bottom Splitter: Saved Builds List + Visual Slot Preview ---
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        left_pane = QWidget(splitter)
        lp_layout = QVBoxLayout(left_pane)
        lp_layout.setContentsMargins(0, 0, 4, 0)
        lp_layout.addWidget(QLabel("<b>Saved Builds (builds/)</b>"))

        self._list = QListWidget(left_pane)
        self._list.currentRowChanged.connect(self._on_select_row)
        lp_layout.addWidget(self._list)

        list_btns = QHBoxLayout()
        self._btn_activate = QPushButton("Use This Build", left_pane)
        self._btn_activate.clicked.connect(self._activate_selected)
        list_btns.addWidget(self._btn_activate)

        btn_open_yaml = QPushButton("Edit YAML", left_pane)
        btn_open_yaml.clicked.connect(self._open_selected_yaml)
        list_btns.addWidget(btn_open_yaml)

        btn_del = QPushButton("Delete", left_pane)
        btn_del.clicked.connect(self._delete_selected)
        list_btns.addWidget(btn_del)
        lp_layout.addLayout(list_btns)

        right_pane = QWidget(splitter)
        rp_layout = QVBoxLayout(right_pane)
        rp_layout.setContentsMargins(4, 0, 0, 0)
        rp_layout.addWidget(QLabel("<b>Build Slots, Drop Sources &amp; Affix Preview</b>"))

        self._preview = QTextBrowser(right_pane)
        self._preview.setOpenExternalLinks(False)
        rp_layout.addWidget(self._preview)

        splitter.addWidget(left_pane)
        splitter.addWidget(right_pane)
        splitter.setSizes([280, 660])
        root_layout.addWidget(splitter, stretch=1)

        # Footer buttons
        foot = QHBoxLayout()
        btn_export_chk = QPushButton("Export Loot Checklist (.txt)", self)
        btn_export_chk.clicked.connect(lambda: self._export_selected("checklist"))
        foot.addWidget(btn_export_chk)

        btn_export_d4lf = QPushButton("Export d4lf Filter (.yaml)", self)
        btn_export_d4lf.clicked.connect(lambda: self._export_selected("d4lf"))
        foot.addWidget(btn_export_d4lf)

        foot.addStretch(1)
        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)
        foot.addWidget(btn_close)
        root_layout.addLayout(foot)

        self.refresh_builds()

    def refresh_builds(self, select_id: str | None = None) -> None:
        self._list.clear()
        self._entries = []
        self.builds_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(
            list(self.builds_dir.glob("*.yaml"))
            + list(self.builds_dir.glob("*.yml"))
            + list(self.builds_dir.glob("*.json"))
        ):
            try:
                prof = load_build_profile(path)
                self._entries.append((path, prof))
            except Exception:
                continue

        select_idx = 0
        target_id = select_id or self.active_build_id
        for idx, (_path, prof) in enumerate(self._entries):
            badge = " [ACTIVE]" if (self.active_build_id and prof.id == self.active_build_id) else ""
            item = QListWidgetItem(f"{prof.name}{badge}\n{prof.class_name} • {len(prof.slots)} slots")
            self._list.addItem(item)
            if target_id and prof.id == target_id:
                select_idx = idx

        if self._entries:
            self._list.setCurrentRow(select_idx)
        else:
            self._preview.setHtml("<div style='color:#8f8579;'>No builds saved yet. Import one above!</div>")

    def _on_select_row(self, row: int) -> None:
        if row < 0 or row >= len(self._entries):
            return
        _path, prof = self._entries[row]
        self.selected_profile = prof
        warns = self._last_warnings.get(prof.id)
        self._preview.setHtml(_render_build_preview_html(prof, warnings=warns))

    def _start_import(self, raw: str) -> None:
        raw = raw.strip()
        if not raw:
            QMessageBox.warning(self, "Empty Input", "Clipboard / input box is empty. Copy a URL or build text first.")
            return
        override = self._name_edit.text().strip() or None
        self._btn_import.setEnabled(False)
        self._btn_clip.setEnabled(False)
        self._status_lbl.setText(
            "Importing from website (rendering page & normalizing affixes)..."
            if raw.startswith("http")
            else "Parsing copied build text..."
        )
        self._worker = _FetchImportWorker(raw, self.builds_dir, override)
        self._worker.completed.connect(self._on_import_finished)
        self._worker.start()

    def _import_from_clipboard(self) -> None:
        cb = QGuiApplication.clipboard()
        text = (cb.text() or "").strip() if cb is not None else ""
        if not text:
            QMessageBox.information(
                self,
                "Clipboard Empty",
                "Copy a Maxroll/D4Builds URL or highlight & Ctrl+C a build gear section in your browser first.",
            )
            return
        self._paste_box.setPlainText(text)
        self._start_import(text)

    def _import_from_box(self) -> None:
        self._start_import(self._paste_box.toPlainText())

    def _on_import_finished(self, res: ImportResult) -> None:
        self._btn_import.setEnabled(True)
        self._btn_clip.setEnabled(True)

        if not res.success or res.profile is None:
            self._status_lbl.setText("Import failed.")
            QMessageBox.warning(self, "Import Failed", res.error or "Could not import build.")
            return

        prof = res.profile
        self._last_warnings[prof.id] = list(res.warnings)
        self.active_build_id = prof.id
        self.selected_profile = prof
        if self.on_activate_build is not None:
            self.on_activate_build(prof)
        self._paste_box.clear()
        self._name_edit.clear()
        warn_note = f" ({len(res.warnings)} note(s) shown below)" if res.warnings else " (0 warnings!)"
        self._status_lbl.setText(f"Imported & activated '{prof.name}' ({len(prof.slots)} slots){warn_note}")
        self.refresh_builds(select_id=prof.id)

    def _activate_selected(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        _path, prof = self._entries[row]
        self.active_build_id = prof.id
        self.selected_profile = prof
        if self.on_activate_build is not None:
            self.on_activate_build(prof)
        self._status_lbl.setText(f"Active build set to: {prof.name}")
        self.refresh_builds(select_id=prof.id)

    def _open_selected_yaml(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, _prof = self._entries[row]
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(path.as_uri())

    def _export_selected(self, fmt: str) -> None:
        if self.selected_profile is None:
            return
        prof = self.selected_profile
        ext = "yaml" if fmt == "d4lf" else "txt"
        default_name = str(self.builds_dir / f"{prof.id}_{fmt}.{ext}")
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Loot Filter / Checklist",
            default_name,
            "YAML Files (*.yaml)" if fmt == "d4lf" else "Text Files (*.txt)",
        )
        if not out_path:
            return
        content = (
            export_d4lf_yaml(prof, DlcConfig())
            if fmt == "d4lf"
            else export_filter_checklist(prof, DlcConfig())
        )
        Path(out_path).write_text(content, encoding="utf-8")
        self._status_lbl.setText(f"Exported {fmt} filter to {Path(out_path).name}")

    def _delete_selected(self) -> None:
        row = self._list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, prof = self._entries[row]
        ans = QMessageBox.question(
            self,
            "Delete Build Profile",
            f"Delete '{prof.name}' ({path.name})?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            path.unlink(missing_ok=True)
            self._status_lbl.setText(f"Deleted {path.name}")
            self.refresh_builds()


def main(argv: list[str] | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    dlg = BuildManagerDialog()
    dlg.exec()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
