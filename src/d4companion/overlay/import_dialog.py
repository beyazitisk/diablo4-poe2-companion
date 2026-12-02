from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from d4companion.builds import ImportResult, import_build


class _ImportWorker(QThread):
    finished_import = Signal(object)

    def __init__(self, raw: str, builds_dir: Path, override_name: str | None) -> None:
        super().__init__()
        self._raw = raw
        self._builds_dir = builds_dir
        self._override_name = override_name

    def run(self) -> None:
        try:
            res = import_build(
                self._raw,
                builds_dir=self._builds_dir,
                override_name=self._override_name,
            )
        except Exception as exc:
            res = ImportResult(success=False, error=f"Unexpected import error: {exc}")
        self.finished_import.emit(res)


class ImportBuildDialog(QDialog):
    """On-demand dialog to import Maxroll/D4Builds URLs or pasted browser build text into builds/."""

    def __init__(self, builds_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self.builds_dir = builds_dir
        self.result_import: ImportResult | None = None
        self._worker: _ImportWorker | None = None

        self.setWindowTitle("Import Diablo IV Build Profile")
        self.resize(640, 470)
        self.setStyleSheet(
            """
            QDialog {
                background-color: #141210;
                color: #e6dfd5;
                font-family: "Segoe UI", sans-serif;
            }
            QLineEdit, QPlainTextEdit {
                background-color: #1c1917;
                color: #f0ebe3;
                border: 1px solid #4a3f35;
                border-radius: 4px;
                padding: 6px;
                font-size: 12px;
            }
            QPushButton {
                background-color: #2a241e;
                color: #f5e6c8;
                border: 1px solid #8a6d3b;
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #3a3128;
            }
            QPushButton:disabled {
                color: #7d7469;
                border-color: #3d352d;
            }
            """
        )

        layout = QVBoxLayout(self)

        lbl_info = QLabel(
            "<b>Direct URL Import:</b> Paste any <b>Maxroll</b> (guide or planner) or <b>D4Builds.gg</b> URL.<br>"
            "<b>Mobalytics / Any Other Site:</b> Open the guide in your browser, highlight the Gear &amp; Stat "
            "Priorities section, press <b>Ctrl+C</b>, and paste it directly below."
        )
        lbl_info.setWordWrap(True)
        lbl_info.setStyleSheet("color: #c7bfb2; font-size: 12px;")
        layout.addWidget(lbl_info)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Optional Build Name:"))
        self._name_edit = QLineEdit(self)
        self._name_edit.setPlaceholderText("Leave blank to detect automatically from URL / pasted guide")
        name_row.addWidget(self._name_edit)
        layout.addLayout(name_row)

        self._input = QPlainTextEdit(self)
        self._input.setPlaceholderText(
            "Examples:\n"
            "  https://maxroll.gg/d4/build-guides/whirlwind-barbarian-guide\n"
            "  https://maxroll.gg/d4/planner/n42m2s0u\n"
            "  https://d4builds.gg/builds/ball-lightning-sorcerer-endgame/\n\n"
            "Or paste copied text from Mobalytics / any build guide:\n"
            "  Helm\n"
            "  Tuskhelm of Joritz the Mighty\n"
            "  Strength\n"
            "  Maximum Life\n"
            "  Cooldown Reduction"
        )
        layout.addWidget(self._input)

        self._status = QLabel("")
        self._status.setStyleSheet("color: #e8c474; font-size: 11.5px;")
        layout.addWidget(self._status)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self._btn_cancel = QPushButton("Cancel", self)
        self._btn_cancel.clicked.connect(self.reject)
        self._btn_import = QPushButton("Import & Activate", self)
        self._btn_import.clicked.connect(self._do_import)
        btn_row.addWidget(self._btn_cancel)
        btn_row.addWidget(self._btn_import)
        layout.addLayout(btn_row)

    def _do_import(self) -> None:
        raw = self._input.toPlainText().strip()
        if not raw:
            QMessageBox.warning(self, "Empty Input", "Please paste a Maxroll/D4Builds URL or build text.")
            return
        override_name = self._name_edit.text().strip() or None

        self._btn_import.setEnabled(False)
        self._btn_cancel.setEnabled(False)
        if raw.startswith("http"):
            self._status.setText("Fetching and parsing build from URL (first Maxroll import downloads game data)...")
        else:
            self._status.setText("Parsing pasted build text...")

        self._worker = _ImportWorker(raw, self.builds_dir, override_name)
        self._worker.finished_import.connect(self._on_finished)
        self._worker.start()

    def _on_finished(self, res: ImportResult) -> None:
        self._btn_import.setEnabled(True)
        self._btn_cancel.setEnabled(True)
        self._status.setText("")

        if not res.success or res.profile is None:
            QMessageBox.warning(self, "Import Failed", res.error or "Could not parse build input.")
            return
        self.result_import = res
        self.accept()
