from __future__ import annotations

import html
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from d4companion.builds import CharacterAuditReport

_HEALTH_COLOR = {
    "STRONG": "#58d68d",
    "NEEDS_WORK": "#f39c12",
    "WEAK": "#e74c3c",
    "NOT_SCANNED": "#8f8579",
}


def render_audit_html(report: CharacterAuditReport) -> str:
    esc = html.escape
    stage_txt = f" &bull; <span style='color:#e8c474;'>{esc(report.stage)}</span>" if report.stage else ""
    parts: list[str] = [
        f"<h2 style='color:#f5e6c8; margin-bottom:2px;'>{esc(report.build_name)}</h2>",
        f"<div style='color:#a99d8d; font-size:12px; margin-bottom:10px;'>"
        f"Scanned Equipped Gear: <b>{report.scanned_slots}/{report.total_slots}</b> slots{stage_txt}</div>",
    ]

    # Best Obol gambling box
    obol_title = (
        f"Best Obol Gambling Slot Right Now: {esc(report.best_obol_slot.replace('_', ' ').title())}"
        if report.best_obol_slot
        else "Scan Equipped Gear to Unlock Obol Recommendations"
    )
    parts.append(
        f"<table width='100%' cellspacing='0' cellpadding='8' style='margin-bottom:10px;'><tr>"
        f"<td style='background-color:#262118; border:1px solid #c89b3c; color:#f5e6c8;'>"
        f"<div style='color:#e8c474; font-weight:700; font-size:13px;'>&#9733; {obol_title}</div>"
        f"<div style='color:#e0d7cb; font-size:12px; margin-top:3px;'>{esc(report.best_obol_reason)}</div>"
        f"</td></tr></table>"
    )

    # Missing Uniques & Aspects -> Where to farm!
    if report.farm_targets:
        parts.append("<h3 style='color:#e8c474; margin-bottom:4px;'>Where to Farm Missing Uniques &amp; Aspects</h3>")
        parts.append("<table width='100%' cellspacing='2' cellpadding='5' style='background-color:#1c1917; margin-bottom:10px;'>")
        parts.append(
            "<tr style='color:#a99d8d; font-size:11px;'>"
            "<th align='left'>Slot</th><th align='left'>Target</th><th align='left'>Boss / Dungeon / Event Source</th></tr>"
        )
        for ft in report.farm_targets:
            kind_color = "#e8c474" if ft.kind == "unique" else "#f0a868"
            parts.append(
                f"<tr style='font-size:12px;'>"
                f"<td style='color:#c7bfb2;'>{esc(ft.slot.replace('_', ' ').title())}</td>"
                f"<td style='color:{kind_color}; font-weight:700;'>{esc(ft.name)}</td>"
                f"<td style='color:#e6dfd5;'>{esc(ft.source)}</td>"
                f"</tr>"
            )
        parts.append("</table>")

    # Unfinished Crafting Alerts
    if report.crafting_alerts:
        parts.append("<h3 style='color:#f39c12; margin-bottom:4px;'>Next Safe Crafting Steps</h3>")
        parts.append("<ul style='margin-top:2px; margin-bottom:10px; color:#e6dfd5; font-size:12px;'>")
        for alert in report.crafting_alerts:
            parts.append(f"<li style='margin-bottom:3px;'>{esc(alert)}</li>")
        parts.append("</ul>")

    # Slot-by-Slot Table
    parts.append("<h3 style='color:#f5e6c8; margin-bottom:4px;'>Equipped Gear Breakdown</h3>")
    parts.append("<table width='100%' cellspacing='2' cellpadding='5' style='background-color:#1c1917;'>")
    parts.append(
        "<tr style='color:#a99d8d; font-size:11px;'>"
        "<th align='left'>Slot</th><th align='left'>Status</th><th align='left'>Equipped Item</th><th align='left'>Details</th></tr>"
    )
    for entry in report.slot_entries:
        color = _HEALTH_COLOR.get(entry.health, "#e6dfd5")
        item_lbl = esc(entry.equipped_name) if entry.equipped_name else "<i>Not scanned</i>"
        age = f" <span style='color:#7d7469; font-size:10px;'>({esc(entry.scanned_age)})</span>" if entry.scanned_age else ""
        parts.append(
            f"<tr style='font-size:12px;'>"
            f"<td style='color:#c7bfb2;'>{esc(entry.slot.replace('_', ' ').title())}</td>"
            f"<td style='color:{color}; font-weight:700;'>{esc(entry.health.replace('_', ' '))}</td>"
            f"<td style='color:#f5e6c8;'>{item_lbl}{age}</td>"
            f"<td style='color:#d4ccc0;'>{esc(entry.summary)}</td>"
            f"</tr>"
        )
    parts.append("</table>")
    return "".join(parts)


class AuditDialog(QDialog):
    """On-demand popup showing whole-character audit, Boss/Dungeon farm list, and Obol priority."""

    def __init__(
        self,
        report: CharacterAuditReport,
        on_reset_ledger: Callable[[], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Diablo IV Build Audit — {report.build_name}")
        self.resize(760, 560)
        self.setStyleSheet(
            """
            QDialog {
                background-color: #141210;
                color: #e6dfd5;
                font-family: "Segoe UI", sans-serif;
            }
            QTextBrowser {
                background-color: #141210;
                color: #e6dfd5;
                border: 1px solid #352e27;
                border-radius: 4px;
                padding: 8px;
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
        tip = QLabel(
            "Tip: Hover any equipped piece in Diablo IV and press your scan hotkey to auto-update its slot here."
        )
        tip.setStyleSheet("color: #a99d8d; font-size: 11.5px;")
        layout.addWidget(tip)

        self._browser = QTextBrowser(self)
        self._browser.setOpenExternalLinks(False)
        self._browser.setHtml(render_audit_html(report))
        layout.addWidget(self._browser)

        btn_row = QHBoxLayout()
        if on_reset_ledger is not None:
            btn_reset = QPushButton("Reset Saved Equipped Gear", self)
            btn_reset.clicked.connect(lambda: (on_reset_ledger(), self.accept()))
            btn_row.addWidget(btn_reset)
        btn_row.addStretch(1)
        btn_close = QPushButton("Close", self)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)
