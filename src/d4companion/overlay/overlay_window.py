from __future__ import annotations

import html

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from d4companion.builds import EvaluationResult
from d4companion.live.win32_window import apply_clickthrough_overlay_flags

_VERDICT_THEME: dict[str, tuple[str, str, str]] = {
    # verdict: (border_hex, badge_bg_hex, badge_fg_hex)
    "KEEP": ("#2ecc71", "#1e6f43", "#eafff2"),
    "ENCHANT": ("#f39c12", "#8a5607", "#fff7e6"),
    "ASPECT": ("#3498db", "#1b5882", "#eaf6ff"),
    "SALVAGE": ("#c0392b", "#6e1f17", "#ffecea"),
    "IGNORE": ("#7f8c8d", "#3d4647", "#eef2f2"),
    "UNKNOWN": ("#95a5a6", "#464f50", "#f4f6f6"),
}


def _fmt_affix_val(value: float | None, is_percent: bool, is_mult: bool) -> str:
    if value is None:
        return ""
    num = f"{value:g}"
    prefix = "x" if is_mult else ("+" if value >= 0 else "")
    suffix = "%" if is_percent else ""
    return f"{prefix}{num}{suffix} "


class OverlayCard(QWidget):
    """Dark Diablo-themed, always-on-top, click-through, non-activating overlay card."""

    def __init__(self, hotkey_label: str = "F2") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.hotkey_label = hotkey_label
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._frame = QFrame(self)
        self._frame.setObjectName("cardFrame")
        frame_layout = QVBoxLayout(self._frame)
        frame_layout.setContentsMargins(14, 12, 14, 12)
        frame_layout.setSpacing(6)

        self._body = QLabel(self._frame)
        self._body.setWordWrap(True)
        self._body.setTextFormat(Qt.TextFormat.RichText)
        self._body.setMaximumWidth(370)
        self._body.setMinimumWidth(300)
        frame_layout.addWidget(self._body)

        outer.addWidget(self._frame)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        self._apply_border("#b88a44")

    def _apply_border(self, border_hex: str) -> None:
        self._frame.setStyleSheet(
            f"""
            QFrame#cardFrame {{
                background-color: rgba(16, 14, 13, 236);
                border: 2px solid {border_hex};
                border-radius: 6px;
            }}
            QLabel {{
                color: #e6dfd5;
                font-family: "Segoe UI", "Trebuchet MS", sans-serif;
                font-size: 13px;
                background: transparent;
            }}
            """
        )

    def _present(
        self,
        anchor_rect: tuple[int, int, int, int] | None,
        monitor_origin: tuple[int, int],
        duration_ms: int,
    ) -> None:
        self.adjustSize()
        card_w = self.sizeHint().width()
        card_h = self.sizeHint().height()

        # Determine screen bounds for clamping
        screen = QGuiApplication.primaryScreen()
        geo = screen.geometry() if screen is not None else None
        mon_x, mon_y = monitor_origin
        if geo is not None:
            for scr in QGuiApplication.screens():
                g = scr.geometry()
                if g.x() <= mon_x + 10 < g.x() + g.width() and g.y() <= mon_y + 10 < g.y() + g.height():
                    geo = g
                    break

        if anchor_rect is not None:
            ax1, ay1, ax2, _ay2 = anchor_rect
            abs_x1 = mon_x + ax1
            abs_y1 = mon_y + ay1
            abs_x2 = mon_x + ax2
            margin = 16
            if geo is not None and (abs_x1 - card_w - margin) >= geo.x() + 12:
                pos_x = abs_x1 - card_w - margin
            elif geo is not None and (abs_x2 + margin + card_w) <= geo.x() + geo.width() - 12:
                pos_x = abs_x2 + margin
            else:
                pos_x = (geo.x() if geo else 0) + 28
            pos_y = max((geo.y() if geo else 0) + 24, abs_y1)
        else:
            pos_x = (geo.x() if geo else mon_x) + 28
            pos_y = (geo.y() if geo else mon_y) + 28

        if geo is not None:
            pos_x = max(geo.x() + 10, min(pos_x, geo.x() + geo.width() - card_w - 10))
            pos_y = max(geo.y() + 10, min(pos_y, geo.y() + geo.height() - card_h - 10))

        self.move(int(pos_x), int(pos_y))
        self.show()
        apply_clickthrough_overlay_flags(int(self.winId()))

        self._hide_timer.stop()
        if duration_ms > 0:
            self._hide_timer.start(duration_ms)

    def render_evaluation_html(self, ev: EvaluationResult, elapsed_ms: float) -> str:
        _, badge_bg, badge_fg = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        esc = html.escape

        parts: list[str] = []
        # Header table: Verdict pill + Item Name + timing
        parts.append(
            f"<table width='100%' cellspacing='0' cellpadding='0'><tr>"
            f"<td valign='middle'>"
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; "
            f"font-size:12px;'>&nbsp;&nbsp;{esc(ev.verdict)}&nbsp;&nbsp;</span>"
            f"&nbsp;&nbsp;<span style='color:#f5e6c8; font-weight:700; font-size:14px;'>{esc(ev.item_name)}</span>"
            f"</td>"
            f"<td align='right' valign='middle' style='color:#8f8579; font-size:11px;'>{elapsed_ms:.0f} ms</td>"
            f"</tr></table>"
        )

        # Sub-header
        parts.append(
            f"<div style='color:#a99d8d; font-size:11px; margin-top:2px;'>"
            f"{esc(ev.rarity.title())} &bull; {esc(ev.slot.replace('_', ' ').title())} &bull; {esc(ev.build_name)}"
            f"</div>"
        )

        # Headline
        parts.append(
            f"<div style='color:#f0ebe3; font-size:12.5px; margin-top:6px; margin-bottom:4px;'>"
            f"{esc(ev.headline)}"
            f"</div>"
        )

        # Unique / Aspect badge
        if ev.unique_match:
            parts.append(
                f"<div style='color:#e8c474; font-size:12px; margin-top:3px;'>"
                f"&#9733; Target Unique: <b>{esc(ev.unique_match)}</b></div>"
            )
        if ev.aspect_match:
            parts.append(
                f"<div style='color:#f39c4b; font-size:12px; margin-top:3px;'>"
                f"&#9733; Target Aspect: <b>{esc(ev.aspect_match)}</b></div>"
            )

        # Affixes list
        if ev.matched_affixes or ev.unwanted_affixes:
            parts.append("<div style='margin-top:6px; border-top:1px solid #302a26; padding-top:6px;'>")
            for m in ev.matched_affixes:
                val = _fmt_affix_val(m.value, m.is_percent, m.is_multiplicative)
                ga = " <span style='color:#ff6b6b; font-weight:700;'>[GA]</span>" if m.is_greater_affix else ""
                parts.append(
                    f"<div style='color:#58d68d; font-size:12px; margin-bottom:2px;'>"
                    f"&#10003; {esc(val)}{esc(m.display_name)}{ga} "
                    f"<span style='color:#8f8579; font-size:11px;'>({esc(m.priority or '')})</span></div>"
                )
            for u in ev.unwanted_affixes:
                val = _fmt_affix_val(u.value, u.is_percent, u.is_multiplicative)
                parts.append(
                    f"<div style='color:#b97a74; font-size:12px; margin-bottom:2px;'>"
                    f"&#10007; {esc(val)}{esc(u.display_name)}</div>"
                )
            parts.append("</div>")

        # Reroll hint callout (table cell gives clean solid rectangle in Qt RichText)
        if ev.reroll_suggestion:
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#3a2810; color:#fde3a7; font-size:12px;'>"
                f"&#8635;&nbsp;{esc(ev.reroll_suggestion)}</td></tr></table>"
            )

        # Missing desired affixes
        if ev.missing_affixes and ev.verdict in ("KEEP", "ENCHANT", "SALVAGE"):
            top_missing = ", ".join(ev.missing_affixes[:3])
            parts.append(
                f"<div style='color:#9c9184; font-size:11px; margin-top:5px;'>"
                f"Missing: {esc(top_missing)}</div>"
            )

        # Extra notes (skip redundant aspect note if already shown above)
        for r in ev.reasons[:2]:
            parts.append(f"<div style='color:#a69b8e; font-size:11px; margin-top:3px;'>&bull; {esc(r)}</div>")

        # Subtle footer
        parts.append(
            f"<div style='color:#6b6259; font-size:10px; margin-top:8px; text-align:right;'>"
            f"[{esc(self.hotkey_label)}] Scan &bull; Click-through overlay</div>"
        )
        return "".join(parts)

    def show_evaluation(
        self,
        ev: EvaluationResult,
        elapsed_ms: float,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 6500,
    ) -> None:
        border_hex, _, _ = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        self._apply_border(border_hex)
        self._body.setText(self.render_evaluation_html(ev, elapsed_ms))
        self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)

    def show_notice(self, title: str, detail: str, duration_ms: int = 2400) -> None:
        self._apply_border("#7f8c8d")
        esc = html.escape
        self._body.setText(
            f"<div style='color:#f5e6c8; font-weight:700; font-size:13px;'>{esc(title)}</div>"
            f"<div style='color:#a99d8d; font-size:12px; margin-top:3px;'>{esc(detail)}</div>"
        )
        self._present(anchor_rect=None, monitor_origin=(0, 0), duration_ms=duration_ms)
