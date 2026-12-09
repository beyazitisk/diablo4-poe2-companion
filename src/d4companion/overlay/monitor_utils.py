from __future__ import annotations

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication, QScreen
from PySide6.QtWidgets import QWidget


def get_primary_game_screen() -> QScreen | None:
    """Return Monitor 1 (Primary/Game monitor) where Diablo IV overlays MUST project."""
    return QGuiApplication.primaryScreen()


def find_secondary_screen() -> QScreen | None:
    """Return Monitor 2 (first non-primary monitor) when a multi-monitor setup is active, else None."""
    primary = QGuiApplication.primaryScreen()
    screens = QGuiApplication.screens()
    if len(screens) < 2:
        return None
    for scr in screens:
        if primary is None or scr is not primary:
            return scr
    return None


def compute_secondary_position(
    target_rect: QRect,
    widget_w: int,
    widget_h: int,
    *,
    role: str = "center",
) -> tuple[int, int]:
    """Compute clean `(x, y)` coordinates inside `target_rect` (Monitor 2 available geometry)."""
    w = max(200, min(widget_w, max(200, target_rect.width() - 24)))
    h = max(200, min(widget_h, max(200, target_rect.height() - 24)))
    if role == "left":
        x = target_rect.x() + 18
        y = target_rect.y() + max(16, (target_rect.height() - h) // 2)
    elif role == "right":
        x = target_rect.x() + max(18, target_rect.width() - w - 18)
        y = target_rect.y() + max(16, (target_rect.height() - h) // 2)
    else:
        x = target_rect.x() + max(12, (target_rect.width() - w) // 2)
        y = target_rect.y() + max(12, (target_rect.height() - h) // 2)
    return int(x), int(y)


def place_helper_on_secondary_monitor(
    widget: QWidget,
    *,
    prefer_secondary: bool,
    saved_layout: dict[str, int] | None = None,
    role: str = "center",
) -> bool:
    """Move a non-game helper window (Control Center, F4 Skills, F5 Paragon Panel) to Monitor 2.

    NEVER called for in-game overlays (F2 scan card, Paragon transparent board overlay, Mini HUD),
    which always stay on Monitor 1 (Game Monitor).
    """
    if not prefer_secondary:
        return False
    sec = find_secondary_screen()
    if sec is None:
        return False
    avail = sec.availableGeometry()

    # If the user already positioned this helper on Monitor 2, respect their exact Monitor 2 placement
    if isinstance(saved_layout, dict) and "x" in saved_layout and "y" in saved_layout:
        sx, sy = int(saved_layout["x"]), int(saved_layout["y"])
        if avail.contains(QPoint(sx + 40, sy + 24)):
            return False

    # Already visibly on Monitor 2 -> don't jump it around
    cur_center = widget.frameGeometry().center()
    if widget.isVisible() and avail.contains(cur_center):
        return False

    w = widget.width() or widget.sizeHint().width() or 520
    h = widget.height() or widget.sizeHint().height() or 680
    x, y = compute_secondary_position(avail, w, h, role=role)
    widget.move(x, y)
    return True
