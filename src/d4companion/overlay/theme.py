from __future__ import annotations

# Unified Sanctuary Obsidian Design System for Diablo IV Build Companion.
# Single source of truth for palette tokens, typography, custom scrollbars, and Qt styling.

PALETTE = {
    "bg_canvas": "#0e0d0c",
    "bg_sidebar": "#12100f",
    "bg_surface": "#171412",
    "bg_card": "#1e1a17",
    "bg_card_hover": "#25201c",
    "bg_input": "#110f0e",
    "border_subtle": "#29231e",
    "border_default": "#383029",
    "border_strong": "#57493c",
    "gold": "#cfa254",
    "gold_bright": "#ecc77d",
    "gold_dim": "#8d6d36",
    "text_primary": "#f0eae1",
    "text_secondary": "#a89e92",
    "text_muted": "#72685e",
    "ok_fg": "#5fe39d",
    "ok_bg": "#13291d",
    "ok_border": "#265c3f",
    "warn_fg": "#f5c26b",
    "warn_bg": "#2b1e10",
    "warn_border": "#7a4f1b",
    "danger_fg": "#f28b82",
    "danger_bg": "#2d1514",
    "danger_border": "#6e2a28",
    "info_fg": "#7cc4f5",
    "info_bg": "#132330",
    "info_border": "#275173",
}

DESKTOP_THEME_QSS = """
QWidget {
    background-color: #0e0d0c;
    color: #f0eae1;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12.5px;
}

QDialog, QMainWindow {
    background-color: #0e0d0c;
}

/* Sidebar Navigation */
QFrame#sidebar {
    background-color: #12100f;
    border-right: 1px solid #26211d;
}

QPushButton#navBtn {
    background-color: transparent;
    color: #a89e92;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0px;
    text-align: left;
    padding: 11px 16px;
    font-size: 12.5px;
    font-weight: 600;
}
QPushButton#navBtn:hover {
    background-color: #1a1714;
    color: #f0eae1;
}
QPushButton#navBtn:checked {
    background-color: #1e1a16;
    color: #ecc77d;
    border-left: 3px solid #cfa254;
}

/* Cards & Surfaces */
QFrame#card {
    background-color: #191613;
    border: 1px solid #2c2621;
    border-radius: 8px;
}
QFrame#kpiCard {
    background-color: #191613;
    border: 1px solid #2f2822;
    border-radius: 8px;
}
QFrame#accentCard {
    background-color: #1e1913;
    border: 1px solid #57452b;
    border-radius: 8px;
}
QFrame#okCard {
    background-color: #12241a;
    border: 1px solid #24573b;
    border-radius: 8px;
}
QFrame#warnCard {
    background-color: #261b10;
    border: 1px solid #6e481a;
    border-radius: 8px;
}
QFrame#infoCard {
    background-color: #13202b;
    border: 1px solid #264d6b;
    border-radius: 8px;
}
QFrame#topBar {
    background-color: #13110f;
    border-bottom: 1px solid #26211d;
}

QLabel {
    background: transparent;
}
QLabel#pageTitle {
    font-size: 18px;
    font-weight: 700;
    color: #f5ecde;
}
QLabel#sectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #cfa254;
}
QLabel#muted {
    font-size: 11.5px;
    color: #9e9488;
}
QLabel#pillGold {
    background-color: #261f14;
    border: 1px solid #755b30;
    color: #ecc77d;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#pillGreen {
    background-color: #13291d;
    border: 1px solid #296344;
    color: #5fe39d;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}

/* Buttons */
QPushButton {
    background-color: #211d19;
    color: #efe8de;
    border: 1px solid #3c342c;
    border-radius: 6px;
    padding: 6px 13px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #2c2620;
    border-color: #5c4e40;
}
QPushButton:pressed {
    background-color: #181512;
}
QPushButton:disabled {
    background-color: #171412;
    color: #635b53;
    border-color: #29231e;
}
QPushButton#primaryBtn {
    background-color: #5c3e14;
    border: 1px solid #cfa254;
    color: #fff6e5;
}
QPushButton#primaryBtn:hover {
    background-color: #734e1a;
    border-color: #ecc77d;
}
QPushButton#dangerBtn {
    background-color: #2b1514;
    border: 1px solid #6b2b29;
    color: #f5aca6;
}
QPushButton#dangerBtn:hover {
    background-color: #3d1c1a;
    border-color: #a13c38;
}

/* Inputs & Views */
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTableWidget {
    background-color: #12100e;
    color: #f0eae1;
    border: 1px solid #332c25;
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: #5c3e14;
    selection-color: #fff6e5;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #cfa254;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #191613;
    color: #f0eae1;
    border: 1px solid #4a3f34;
    selection-background-color: #3b2d1b;
}

QListWidget::item {
    padding: 8px 10px;
    border-bottom: 1px solid #221e1a;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #2e2418;
    color: #f5ecde;
    border-left: 2px solid #cfa254;
}

QHeaderView::section {
    background-color: #191613;
    color: #a89e92;
    border: none;
    border-bottom: 1px solid #332c25;
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 700;
}
QTableWidget {
    gridline-color: #241f1b;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #2c2621;
    background-color: #141210;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #191613;
    color: #9e9488;
    padding: 8px 15px;
    border: 1px solid #2c2621;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 3px;
    font-weight: 600;
}
QTabBar::tab:hover {
    color: #f0eae1;
}
QTabBar::tab:selected {
    background-color: #241e18;
    color: #ecc77d;
    border-color: #755b30;
}

/* Checkboxes & Progress */
QCheckBox {
    background: transparent;
    color: #f0eae1;
    spacing: 8px;
    font-weight: 600;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #5e5042;
    background-color: #12100e;
}
QCheckBox::indicator:hover {
    border-color: #cfa254;
}
QCheckBox::indicator:checked {
    background-color: #2ecc71;
    border-color: #2ecc71;
}

QProgressBar {
    background-color: #161310;
    border: 1px solid #332c25;
    border-radius: 5px;
    text-align: center;
    height: 18px;
    color: #f5ecde;
    font-size: 11px;
    font-weight: 600;
}
QProgressBar::chunk {
    background-color: #b88a3b;
    border-radius: 4px;
}

/* Sliders */
QSlider::groove:horizontal {
    height: 4px;
    background: #2e2822;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #cfa254;
    width: 13px;
    height: 13px;
    margin: -5px 0;
    border-radius: 6px;
}

/* Sleek Dark Thin Scrollbars */
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: #12100f;
    width: 8px;
    margin: 2px 0;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #38312b;
    min-height: 28px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #5c5045;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0px;
}
QScrollBar:horizontal {
    background: #12100f;
    height: 8px;
    margin: 0 2px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal {
    background: #38312b;
    min-width: 28px;
    border-radius: 4px;
}
QScrollBar::handle:horizontal:hover {
    background: #5c5045;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0px;
}

/* Context Menu (System Tray Polish!) */
QMenu {
    background-color: #161311;
    color: #efe8de;
    border: 1px solid #3c332a;
    border-radius: 6px;
    padding: 5px 4px;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12.5px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 4px;
    margin: 1px 3px;
}
QMenu::item:selected {
    background-color: #2e2418;
    color: #ecc77d;
}
QMenu::item:disabled {
    color: #8f8477;
    background-color: transparent;
}
QMenu::separator {
    height: 1px;
    background-color: #2b241e;
    margin: 5px 8px;
}
"""
