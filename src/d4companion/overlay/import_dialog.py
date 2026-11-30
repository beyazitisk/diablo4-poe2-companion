from __future__ import annotations

from pathlib import Path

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


class ImportBuildDialog(QDialog):
    """On-demand dialog to import a Maxroll/Mobalytics/D4Builds URL or pasted gear list into builds/."""

    def __init__(self, builds_dir: Path, parent=None) -> None:
        super().__init__(parent)
        self.builds_dir = builds_dir
        self.result_import: ImportResult | None = None

        self.setWindowTitle("Import Diablo IV Build Profile")
        self.resize(620, 440)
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
            """
        )

        layout = QVBoxLayout(self)

        lbl_info = QLabel(
            "Paste a planner URL (Maxroll / Mobalytics / D4Builds) OR paste a plain-text gear priority list below.\n"
            "Example format:  Helm: Tuskhelm of Joritz the Mighty  |  Affixes: Strength, Max Life, CDR"
        )
        lbl_info.setWordWrap(True)
        lbl_info.setStyleSheet("color: #b8afa2; font-size: 12px;")
        layout.addWidget(lbl_info)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Optional Build Name:"))
        self._name_edit = QLineEdit(self)
        self._name_edit.setPlaceholderText("Leave blank to detect from build text/URL")
        name_row.addWidget(self._name_edit)
        layout.addLayout(name_row)

        self._input = QPlainTextEdit(self)
        self._input.setPlaceholderText(
            "Paste planner URL (https://...) OR pasted build slots:\n\n"
            "Build: Bash Barbarian\n"
            "Class: Barbarian\n"
            "Helm: Harlequin Crest\n"
            "Affixes: Cooldown Reduction, Maximum Life\n"
            "Gloves: Paingorger's Gauntlets\n"
            "Affixes: Attack Speed, Critical Strike Chance, Strength"
        )
        layout.addWidget(self._input)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancel", self)
        btn_cancel.clicked.connect(self.reject)
        btn_import = QPushButton("Import & Activate", self)
        btn_import.clicked.connect(self._do_import)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_import)
        layout.addLayout(btn_row)

    def _do_import(self) -> None:
        raw = self._input.toPlainText().strip()
        if not raw:
            QMessageBox.warning(self, "Empty Input", "Please paste a planner URL or build text.")
            return
        override_name = self._name_edit.text().strip() or None
        res = import_build(raw, builds_dir=self.builds_dir, override_name=override_name)
        if not res.success or res.profile is None:
            QMessageBox.warning(self, "Import Failed", res.error or "Could not parse build input.")
            return
        self.result_import = res
        self.accept()
