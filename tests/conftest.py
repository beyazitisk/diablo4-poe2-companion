from __future__ import annotations

import os
from pathlib import Path

import pytest

# Force Qt offscreen platform during all pytest runs so UI tests NEVER pop up windows
# on the developer's / player's desktop monitors while testing.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session", autouse=True)
def _load_windows_ttf_for_offscreen_qt():
    """Register real Windows TrueType fonts once in offscreen mode so Qt widget & card snapshots render crisp text."""
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        yield
        return
    app = None
    try:
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        for ttf in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf"):
            if Path(ttf).is_file():
                QFontDatabase.addApplicationFont(ttf)
    except Exception:
        pass
    yield
    if app is not None:
        try:
            app.closeAllWindows()
            app.processEvents()
        except Exception:
            pass
