from __future__ import annotations

import gc

import pytest


@pytest.fixture(scope="session", autouse=True)
def _clean_qt_session_shutdown():
    """Ensure PySide6 widgets tear down cleanly before Python exits on Windows."""
    yield
    try:
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            for w in list(app.topLevelWidgets()):
                w.hide()
                w.close()
                w.deleteLater()
            QCoreApplication.sendPostedEvents(None, 0)
            app.processEvents()
            gc.collect()
            app.processEvents()
            app.quit()
    except Exception:
        pass
