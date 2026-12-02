from __future__ import annotations

import html

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from d4companion.builds import EvaluationResult, UpgradeComparison
from d4companion.i18n import (
    action_label,
    priority_label,
    rarity_label,
    slot_label,
    tr,
    upgrade_label,
    verdict_label,
)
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

_UPGRADE_THEME: dict[str, tuple[str, str, str]] = {
    # status: (bg_hex, fg_hex, border_hex)
    "UPGRADE": ("#153d27", "#7ef5b1", "#2ecc71"),
    "SIDEGRADE": ("#2c2b28", "#e2dcd0", "#95a5a6"),
    "DOWNGRADE": ("#421a16", "#f5a59d", "#c0392b"),
}


def _fmt_affix_val(value: float | None, is_percent: bool, is_mult: bool) -> str:
    if value is None:
        return ""
    num = f"{value:g}"
    prefix = "x" if is_mult else ("+" if value >= 0 else "")
    suffix = "%" if is_percent else ""
    return f"{prefix}{num}{suffix} "


class OverlayCard(QWidget):
    """Dark Diablo-themed, always-on-top, click-through, non-activating overlay card.

    Supports:
    - Single item evaluation card (with Crafting Coach + Build Slot Target + Drop Sources + Gear Ledger delta)
    - Compare View dual-column head-to-head card (Equipped vs Candidate)
    - Ultra-compact Town Triage floating pill
    """

    def __init__(self, hotkey_label: str = "F2", lang: str = "en") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.hotkey_label = hotkey_label
        self.lang = lang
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
        self._body.setMaximumWidth(410)
        self._body.setMinimumWidth(310)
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
                background-color: rgba(16, 14, 13, 240);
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
                pos_x = (geo.x() if geo else 0) + 24
            pos_y = max((geo.y() if geo else 0) + 20, abs_y1)
        else:
            pos_x = (geo.x() if geo else mon_x) + 24
            pos_y = (geo.y() if geo else mon_y) + 24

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
        lang = self.lang
        v_text = verdict_label(ev.verdict, lang)

        parts: list[str] = []
        # Header: Verdict badge + Item Name + scan time
        parts.append(
            f"<table width='100%' cellspacing='0' cellpadding='0'><tr>"
            f"<td valign='middle'>"
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; "
            f"font-size:12px;'>&nbsp;&nbsp;{esc(v_text)}&nbsp;&nbsp;</span>"
            f"&nbsp;&nbsp;<span style='color:#f5e6c8; font-weight:700; font-size:14px;'>{esc(ev.item_name)}</span>"
            f"</td>"
            f"<td align='right' valign='middle' style='color:#8f8579; font-size:11px;'>{elapsed_ms:.0f} ms</td>"
            f"</tr></table>"
        )

        # Sub-header (Rarity • Slot • Build • Stage)
        stage_txt = f" &bull; {esc(ev.stage)}" if ev.stage else ""
        parts.append(
            f"<div style='color:#a99d8d; font-size:11px; margin-top:2px;'>"
            f"{esc(rarity_label(ev.rarity, lang))} &bull; {esc(slot_label(ev.slot, lang))} &bull; {esc(ev.build_name)}{stage_txt}"
            f"</div>"
        )

        # Upgrade vs Equipped Ledger banner
        if ev.upgrade_comparison is not None:
            uc = ev.upgrade_comparison
            ubg, ufg, _ = _UPGRADE_THEME.get(uc.status, _UPGRADE_THEME["SIDEGRADE"])
            when_txt = f" ({esc(uc.equipped_scanned_at)})" if uc.equipped_scanned_at else ""
            deltas_txt = " &bull; ".join(esc(d) for d in uc.deltas[:3])
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='5' style='margin-top:6px;'><tr>"
                f"<td style='background-color:{ubg}; color:{ufg}; font-size:11.5px;'>"
                f"<b>{esc(upgrade_label(uc.status, lang))}</b> {esc(tr('vs_equipped', lang))} <i>{esc(uc.equipped_name)}</i>{when_txt}"
                f"{('<br>' + deltas_txt) if deltas_txt else ''}"
                f"</td></tr></table>"
            )

        # Headline
        parts.append(
            f"<div style='color:#f0ebe3; font-size:12.5px; margin-top:6px; margin-bottom:4px;'>"
            f"{esc(ev.headline)}"
            f"</div>"
        )

        # Target Unique / Aspect match
        if ev.unique_match:
            parts.append(
                f"<div style='color:#e8c474; font-size:12px; margin-top:2px;'>"
                f"&#9733; {esc(tr('unique', lang))}: <b>{esc(ev.unique_match)}</b></div>"
            )
        if ev.aspect_match:
            parts.append(
                f"<div style='color:#f39c4b; font-size:12px; margin-top:2px;'>"
                f"&#9733; {esc(tr('aspect', lang))}: <b>{esc(ev.aspect_match)}</b></div>"
            )

        # Cross-Build High Trade Value Banner (protects beginners from salvaging multi-GA meta drops!)
        if ev.trade_alert is not None:
            ta = ev.trade_alert
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#2a1738; border:1px solid #8e44ad; color:#e9c7ff; font-size:11.5px;'>"
                f"<b>&#9830; {esc(ta.headline)}</b><br>"
                f"<span style='color:#d4b3eb; font-size:11px;'>{esc(ta.reason)}</span>"
                f"</td></tr></table>"
            )

        # Live Codex of Power Roll Upgrade Banner
        if ev.codex_upgrade is not None and ev.codex_upgrade.is_upgrade:
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='5' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#132838; border:1px solid #2e86c1; color:#9bd4ff; font-size:11px;'>"
                f"<b>&#8679; {esc(ev.codex_upgrade.format_message(lang))}</b>"
                f"</td></tr></table>"
            )

        # Affixes list
        if ev.matched_affixes or ev.unwanted_affixes:
            parts.append("<div style='margin-top:5px; border-top:1px solid #302a26; padding-top:5px;'>")
            for m in ev.matched_affixes:
                val = _fmt_affix_val(m.value, m.is_percent, m.is_multiplicative)
                ga = " <span style='color:#ff6b6b; font-weight:700;'>[GA]</span>" if m.is_greater_affix else ""
                p_lbl = priority_label(m.priority, lang)
                parts.append(
                    f"<div style='color:#58d68d; font-size:12px; margin-bottom:2px;'>"
                    f"&#10003; {esc(val)}{esc(m.display_name)}{ga} "
                    f"<span style='color:#8f8579; font-size:11px;'>({esc(p_lbl)})</span></div>"
                )
            for u in ev.unwanted_affixes:
                val = _fmt_affix_val(u.value, u.is_percent, u.is_multiplicative)
                parts.append(
                    f"<div style='color:#b97a74; font-size:12px; margin-bottom:2px;'>"
                    f"&#10007; {esc(val)}{esc(u.display_name)}</div>"
                )
            parts.append("</div>")

        # Crafting Coach (safe step-by-step order) OR standalone Enchant Reroll callout
        if ev.crafting_plan:
            first = ev.crafting_plan[0]
            next_steps = " &rarr; ".join(esc(action_label(s.action, lang)) for s in ev.crafting_plan[1:4])
            next_line = (
                f"<div style='color:#b9c7c4; font-size:10.5px; margin-top:2px;'>"
                f"{esc(tr('then_steps', lang))}: {next_steps}</div>"
                if next_steps
                else ""
            )
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#262319; color:#fde3a7; font-size:11.5px;'>"
                f"<b>{esc(tr('next_craft_step', lang))} [{esc(action_label(first.action, lang))}]:</b> {esc(first.detail)}"
                f"{next_line}"
                f"</td></tr></table>"
            )
        elif ev.reroll_suggestion:
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#3a2810; color:#fde3a7; font-size:12px;'>"
                f"&#8635;&nbsp;{esc(ev.reroll_suggestion)}</td></tr></table>"
            )

        # Build Target Suggestion for this Slot (Target Unique/Aspect + Boss/Dungeon Drop Source + Top Affixes + Tempers/Gems)
        if ev.slot_recommendation is not None:
            rec = ev.slot_recommendation
            slot_lbl = slot_label(rec.slot, lang)
            rec_rows: list[str] = [
                f"<div style='color:#d9b878; font-weight:700; font-size:11.5px;'>"
                f"{esc(tr('build_target_for', lang))}: {esc(slot_lbl)}</div>"
            ]
            if rec.top_affixes:
                rec_rows.append(
                    f"<div style='color:#d4ccc0; font-size:11px;'>{esc(tr('affixes', lang))}: {esc(', '.join(rec.top_affixes))}</div>"
                )
            if rec.target_uniques:
                u0 = rec.target_uniques[0]
                rec_rows.append(
                    f"<div style='color:#e8c474; font-size:11px;'>{esc(tr('unique', lang))}: <b>{esc(u0['name'])}</b>"
                    f"<br><span style='color:#a99d8d;'>&nbsp;&nbsp;{esc(tr('drops', lang))}: {esc(u0['source'])}</span></div>"
                )
            elif rec.target_aspects:
                a0 = rec.target_aspects[0]
                rec_rows.append(
                    f"<div style='color:#f0a868; font-size:11px;'>{esc(tr('aspect', lang))}: <b>{esc(a0['name'])}</b>"
                    f"<br><span style='color:#a99d8d;'>&nbsp;&nbsp;{esc(tr('source', lang))}: {esc(a0['source'])}</span></div>"
                )
            if rec.recommended_tempers:
                rec_rows.append(
                    f"<div style='color:#b5c7d3; font-size:11px;'>{esc(tr('tempers', lang))}: {esc(', '.join(rec.recommended_tempers))}</div>"
                )
            if rec.recommended_gems:
                gem_lbl = tr("gems_base", lang) if rec.dlc_note and "Runeword:" not in rec.dlc_note else tr("gems_runes", lang)
                rec_rows.append(
                    f"<div style='color:#b8b0a4; font-size:10.5px;'>{esc(gem_lbl)}: {esc(', '.join(rec.recommended_gems))}</div>"
                )
            if rec.dlc_note:
                rec_rows.append(
                    f"<div style='color:#9fb6c9; font-size:10px;'>&#9432; {esc(rec.dlc_note)}</div>"
                )
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#1c1917; border-top:1px solid #352e27;'>"
                f"{''.join(rec_rows)}</td></tr></table>"
            )

        # Extra warnings/reasons (e.g. duplicate resistance warning)
        for r in ev.reasons[:2]:
            parts.append(f"<div style='color:#a69b8e; font-size:11px; margin-top:3px;'>&bull; {esc(r)}</div>")

        parts.append(
            f"<div style='color:#6b6259; font-size:10px; margin-top:6px; text-align:right;'>"
            f"[{esc(self.hotkey_label)}] {esc(tr('overlay_footer', lang))}</div>"
        )
        return "".join(parts)

    def render_compare_html(
        self,
        left_ev: EvaluationResult,
        right_ev: EvaluationResult,
        comparison: UpgradeComparison | None,
        elapsed_ms: float,
        left_tag: str = "Left Tooltip",
        right_tag: str = "Right Tooltip",
    ) -> str:
        """Render a head-to-head dual-column comparison card for Shift-Compare view."""
        esc = html.escape
        lang = self.lang
        parts: list[str] = []

        if comparison is not None:
            ubg, ufg, _ = _UPGRADE_THEME.get(comparison.status, _UPGRADE_THEME["SIDEGRADE"])
            deltas = " &bull; ".join(esc(d) for d in comparison.deltas[:4])
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6'><tr>"
                f"<td style='background-color:{ubg}; color:{ufg}; font-size:13px;'>"
                f"<b>{esc(tr('compare_view', lang).upper())}: {esc(upgrade_label(comparison.status, lang))}</b> &mdash; {esc(comparison.summary)}"
                f"{('<div style=\"font-size:11px; margin-top:3px;\">' + deltas + '</div>') if deltas else ''}"
                f"</td>"
                f"<td align='right' valign='top' style='background-color:{ubg}; color:#a99d8d; font-size:11px;'>"
                f"{elapsed_ms:.0f} ms</td></tr></table>"
            )
        else:
            parts.append(
                f"<div style='color:#f5e6c8; font-weight:700; font-size:13px; margin-bottom:4px;'>"
                f"{esc(tr('compare_view', lang).upper())} &mdash; <span style='color:#8f8579; font-size:11px;'>{elapsed_ms:.0f} ms</span></div>"
            )

        def _col_html(ev: EvaluationResult, tag: str) -> str:
            _, bbg, bfg = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
            rows = [
                f"<div style='color:#8f8579; font-size:10px; text-transform:uppercase;'>{esc(tag)}</div>",
                f"<div style='margin-top:2px;'>"
                f"<span style='background-color:{bbg}; color:{bfg}; font-weight:700; font-size:11px;'>&nbsp;{esc(verdict_label(ev.verdict, lang))}&nbsp;</span> "
                f"<b style='color:#f5e6c8; font-size:12px;'>{esc(ev.item_name)}</b></div>",
                f"<div style='color:#a99d8d; font-size:10.5px; margin-top:2px;'>{esc(rarity_label(ev.rarity, lang))} &bull; {esc(slot_label(ev.slot, lang))}</div>",
                "<div style='margin-top:4px;'>",
            ]
            for m in ev.matched_affixes:
                val = _fmt_affix_val(m.value, m.is_percent, m.is_multiplicative)
                rows.append(f"<div style='color:#58d68d; font-size:11px;'>&#10003; {esc(val)}{esc(m.display_name)}</div>")
            for u in ev.unwanted_affixes:
                val = _fmt_affix_val(u.value, u.is_percent, u.is_multiplicative)
                rows.append(f"<div style='color:#b97a74; font-size:11px;'>&#10007; {esc(val)}{esc(u.display_name)}</div>")
            if ev.reroll_suggestion:
                rows.append(f"<div style='color:#fde3a7; font-size:10.5px; margin-top:4px;'>&#8635; {esc(ev.reroll_suggestion)}</div>")
            rows.append("</div>")
            return "".join(rows)

        parts.append(
            f"<table width='100%' cellspacing='6' cellpadding='6' style='margin-top:6px;'><tr>"
            f"<td width='50%' valign='top' style='background-color:#1c1917;'>{_col_html(left_ev, left_tag)}</td>"
            f"<td width='50%' valign='top' style='background-color:#1c1917;'>{_col_html(right_ev, right_tag)}</td>"
            f"</tr></table>"
        )
        parts.append(
            f"<div style='color:#6b6259; font-size:10px; margin-top:5px; text-align:right;'>"
            f"[{esc(self.hotkey_label)}] {esc(tr('compare_footer', lang))}</div>"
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
        self._body.setMinimumWidth(320)
        self._body.setMaximumWidth(420)
        border_hex, _, _ = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        self._apply_border(border_hex)
        self._body.setText(self.render_evaluation_html(ev, elapsed_ms))
        self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)

    def show_compare_evaluation(
        self,
        left_ev: EvaluationResult,
        right_ev: EvaluationResult,
        comparison: UpgradeComparison | None,
        elapsed_ms: float,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 8000,
        left_tag: str = "Left Tooltip",
        right_tag: str = "Right Tooltip",
    ) -> None:
        self._body.setMinimumWidth(520)
        self._body.setMaximumWidth(640)
        border_hex = _UPGRADE_THEME[comparison.status][2] if comparison else "#c89b3c"
        self._apply_border(border_hex)
        self._body.setText(
            self.render_compare_html(
                left_ev, right_ev, comparison, elapsed_ms, left_tag=left_tag, right_tag=right_tag
            )
        )
        self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)

    def show_triage_pill(
        self,
        ev: EvaluationResult,
        elapsed_ms: float,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 3500,
    ) -> None:
        """Ultra-compact 1-2 line verdict badge for Fast Town Triage bag sweeps."""
        self._body.setMinimumWidth(210)
        self._body.setMaximumWidth(310)
        border_hex, badge_bg, badge_fg = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        self._apply_border(border_hex)
        esc = html.escape
        lang = self.lang
        sub = ev.reroll_suggestion if ev.verdict == "ENCHANT" and ev.reroll_suggestion else ev.headline
        up_tag = f" &bull; <b>{esc(upgrade_label(ev.upgrade_comparison.status, lang))}</b>" if ev.upgrade_comparison else ""
        self._body.setText(
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; font-size:12px;'>"
            f"&nbsp;&nbsp;{esc(verdict_label(ev.verdict, lang))}&nbsp;&nbsp;</span>"
            f"&nbsp;<b style='color:#f5e6c8; font-size:12px;'>{esc(ev.item_name)}</b>"
            f"<div style='color:#c7bfb2; font-size:11px; margin-top:3px;'>{esc(sub)}{up_tag} "
            f"<span style='color:#7d7469;'>({elapsed_ms:.0f} ms)</span></div>"
        )
        self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)

    def show_notice(self, title: str, detail: str, duration_ms: int = 2400) -> None:
        self._body.setMinimumWidth(260)
        self._body.setMaximumWidth(380)
        self._apply_border("#7f8c8d")
        esc = html.escape
        self._body.setText(
            f"<div style='color:#f5e6c8; font-weight:700; font-size:13px;'>{esc(title)}</div>"
            f"<div style='color:#a99d8d; font-size:12px; margin-top:3px;'>{esc(detail)}</div>"
        )
        self._present(anchor_rect=None, monitor_origin=(0, 0), duration_ms=duration_ms)
