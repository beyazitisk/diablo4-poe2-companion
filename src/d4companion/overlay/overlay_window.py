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
from d4companion.poe2.evaluator import Poe2EvaluationResult, poe2_slot_label

_POE2_VERDICT_THEME: dict[str, tuple[str, str, str, str, str]] = {
    # verdict: (border, bg, fg, en_label, tr_label)
    "KEEP": ("#3fb984", "#1b5e40", "#eafff5", "KEEP", "SAKLA"),
    "CRAFT": ("#e6a23c", "#7c520d", "#fff6e5", "CRAFT", "CRAFT YAP"),
    "TRADE": ("#a663cc", "#4b1f66", "#f4e6ff", "TRADE", "TİCARET"),
    "SALVAGE_BENCH": ("#38a3f1", "#164e78", "#e8f6ff", "SALVAGE BENCH", "SALVAGE BENCH"),
    "DISENCHANT": ("#c94a4a", "#691c1c", "#ffecec", "DISENCHANT", "DISENCHANT"),
    "VENDOR": ("#7f8c8d", "#3d4647", "#eef2f2", "VENDOR", "SAT / BIRAK"),
    "WAYSTONE_OK": ("#3fb984", "#1b5e40", "#eafff5", "WAYSTONE SAFE", "GÜVENLİ WAYSTONE"),
    "WAYSTONE_DANGER": ("#e04848", "#751717", "#ffecec", "WAYSTONE DANGER", "TEHLİKELİ WAYSTONE"),
    "INFO": ("#cfa254", "#4a3816", "#fff8e6", "INFO", "BİLGİ"),
}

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

    def __init__(
        self,
        hotkey_label: str = "F2",
        lang: str = "en",
        trade_hotkey_label: str = "F7",
        triage_hotkey_label: str = "F3",
        compact_mode: bool = True,
        manual_dismiss: bool = True,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.hotkey_label = hotkey_label
        self.trade_hotkey_label = trade_hotkey_label
        self.triage_hotkey_label = triage_hotkey_label
        self.lang = lang
        self.compact_mode = compact_mode
        self.manual_dismiss = manual_dismiss
        self._showing_kind: str = ""  # "" | "eval_compact" | "eval_detailed" | "compare" | "triage" | "notice"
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

    def render_evaluation_html(
        self,
        ev: EvaluationResult,
        elapsed_ms: float,
        compact: bool | None = None,
    ) -> str:
        use_compact = self.compact_mode if compact is None else compact
        if use_compact:
            return self._render_compact_evaluation_html(ev, elapsed_ms)
        return self._render_detailed_evaluation_html(ev, elapsed_ms)

    def _render_compact_evaluation_html(self, ev: EvaluationResult, elapsed_ms: float) -> str:
        """Clean 3-block in-game card: Header -> Affix List (✓ / ~ / ✗) -> Single Action Line."""
        _, badge_bg, badge_fg = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        esc = html.escape
        lang = self.lang
        v_text = verdict_label(ev.verdict, lang)

        # Inline Upgrade / Downgrade chip right next to item name
        upg_chip = ""
        if ev.upgrade_comparison is not None:
            uc = ev.upgrade_comparison
            ubg, ufg, _ = _UPGRADE_THEME.get(uc.status, _UPGRADE_THEME["SIDEGRADE"])
            arrow = "&#8593; " if uc.status == "UPGRADE" else ("&#8595; " if uc.status == "DOWNGRADE" else "")
            upg_chip = (
                f"&nbsp;<span style='background-color:{ubg}; color:{ufg}; font-weight:700; "
                f"font-size:10.5px;'>&nbsp;{arrow}{esc(upgrade_label(uc.status, lang))}&nbsp;</span>"
            )

        parts: list[str] = []
        # BLOCK 1: Header (Verdict Badge + Item Name + Inline Upgrade Chip + ms)
        parts.append(
            f"<table width='100%' cellspacing='0' cellpadding='0'><tr>"
            f"<td valign='middle'>"
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; "
            f"font-size:12px;'>&nbsp;&nbsp;{esc(v_text)}&nbsp;&nbsp;</span>"
            f"&nbsp;&nbsp;<span style='color:#f5e6c8; font-weight:700; font-size:13.5px;'>{esc(ev.item_name)}</span>"
            f"{upg_chip}"
            f"</td>"
            f"<td align='right' valign='middle' style='color:#8f8579; font-size:10.5px;'>{elapsed_ms:.0f} ms</td>"
            f"</tr></table>"
        )
        stage_txt = f" &bull; {esc(ev.stage)}" if ev.stage else ""
        parts.append(
            f"<div style='color:#a99d8d; font-size:10.5px; margin-top:2px;'>"
            f"{esc(rarity_label(ev.rarity, lang))} &bull; {esc(slot_label(ev.slot, lang))} &bull; {esc(ev.build_name)}{stage_txt}"
            f"</div>"
        )

        # Critical compact 1-line pills ONLY when triggered (Trade Value / Codex Upgrade / Alt Build)
        if ev.trade_alert is not None:
            parts.append(
                f"<div style='background-color:#2a1738; border:1px solid #8e44ad; color:#e9c7ff; "
                f"font-size:11px; padding:3px 6px; margin-top:5px;'>"
                f"<b>&#9830; {esc(ev.trade_alert.headline)}</b></div>"
            )
        if ev.codex_upgrade is not None and ev.codex_upgrade.is_upgrade:
            parts.append(
                f"<div style='background-color:#132838; border:1px solid #2e86c1; color:#9bd4ff; "
                f"font-size:11px; padding:3px 6px; margin-top:4px;'>"
                f"<b>&#8679; {esc(ev.codex_upgrade.format_message(lang))}</b></div>"
            )
        if ev.alt_build_matches:
            am0 = ev.alt_build_matches[0]
            cls_bit = f" ({esc(am0.class_name)})" if am0.class_name else ""
            parts.append(
                f"<div style='background-color:#231633; border:1px solid #a663cc; color:#f2d9ff; "
                f"font-size:10.5px; padding:3px 6px; margin-top:4px;'>"
                f"<b style='color:#ecc77d;'>&#9733; {esc(tr('alt_match_hdr', lang))}:</b> "
                f"{esc(am0.build_name)}{cls_bit} &mdash; {esc(am0.reason)}</div>"
            )

        # BLOCK 2: Clean Scannable Affix List (✓ matched, ~ synergy, ✗ unwanted)
        if ev.matched_affixes or ev.synergy_affixes or ev.unwanted_affixes:
            syn_lbl = "Yararlı" if lang == "tr" else "Useful"
            parts.append("<div style='margin-top:6px; border-top:1px solid #302a26; padding-top:5px;'>")
            for m in ev.matched_affixes:
                val = _fmt_affix_val(m.value, m.is_percent, m.is_multiplicative)
                ga = " <span style='color:#ff6b6b; font-weight:700;'>[GA]</span>" if m.is_greater_affix else ""
                parts.append(
                    f"<div style='color:#58d68d; font-size:12px; margin-bottom:1.5px;'>"
                    f"&#10003; {esc(val)}{esc(m.display_name)}{ga}</div>"
                )
            for s in ev.synergy_affixes:
                val = _fmt_affix_val(s.value, s.is_percent, s.is_multiplicative)
                ga = " <span style='color:#ff6b6b; font-weight:700;'>[GA]</span>" if s.is_greater_affix else ""
                parts.append(
                    f"<div style='color:#f0c068; font-size:12px; margin-bottom:1.5px;'>"
                    f"~ {esc(val)}{esc(s.display_name)}{ga} "
                    f"<span style='color:#a99d8d; font-size:10.5px;'>({esc(syn_lbl)})</span></div>"
                )
            for u in ev.unwanted_affixes:
                val = _fmt_affix_val(u.value, u.is_percent, u.is_multiplicative)
                parts.append(
                    f"<div style='color:#a87670; font-size:11.5px; margin-bottom:1.5px;'>"
                    f"&#10007; {esc(val)}{esc(u.display_name)}</div>"
                )
            parts.append("</div>")

        # BLOCK 3: Single Clear Actionable Line
        if ev.reroll_suggestion:
            parts.append(
                f"<div style='background-color:#322410; color:#fde3a7; font-size:11.5px; "
                f"padding:5px 7px; margin-top:6px;'>&#8635;&nbsp;{esc(ev.reroll_suggestion)}</div>"
            )
        elif ev.unique_match:
            parts.append(
                f"<div style='color:#e8c474; font-size:11.5px; margin-top:6px;'>"
                f"&#9733; <b>{esc(ev.headline)}</b></div>"
            )
        elif ev.aspect_match:
            parts.append(
                f"<div style='color:#f39c4b; font-size:11.5px; margin-top:6px;'>"
                f"&#9733; <b>{esc(ev.aspect_match)}</b> &mdash; {esc(ev.headline)}</div>"
            )
        else:
            parts.append(
                f"<div style='color:#e6dfd5; font-size:11.5px; margin-top:6px;'>{esc(ev.headline)}</div>"
            )

        # Compact 1-line slot target hint (top affixes only — never a wall of text!)
        if ev.slot_recommendation is not None and ev.slot_recommendation.top_affixes:
            top_str = ", ".join(ev.slot_recommendation.top_affixes[:3])
            parts.append(
                f"<div style='color:#9c9082; font-size:10.5px; margin-top:4px;'>"
                f"<span style='color:#cfa254;'>{esc(tr('build_target_for', lang))}:</span> {esc(top_str)}</div>"
            )

        # Nightmare Sigil mod bullets (only for sigils)
        if ev.slot == "nightmare_sigil" and ev.reasons:
            for r in ev.reasons[:2]:
                r_col = "#f5c26b" if r.startswith(("⚠", "✦")) else "#7ef5b1"
                parts.append(f"<div style='color:{r_col}; font-size:11px; margin-top:2px;'>&bull; {esc(r)}</div>")

        trade_hint = (
            f" &bull; {esc(tr('trade_hotkey_hint', lang, hotkey=self.trade_hotkey_label))}"
            if ev.slot not in ("gem", "unknown", "nightmare_sigil")
            else ""
        )
        if self.manual_dismiss:
            hk_action = "Detay / Kapat" if lang == "tr" else "Details / Close"
        else:
            hk_action = tr("overlay_footer", lang)
        parts.append(
            f"<div style='color:#6b6259; font-size:10px; margin-top:5px; text-align:right;'>"
            f"[{esc(self.hotkey_label)}] {esc(hk_action)}{trade_hint}</div>"
        )
        return "".join(parts)

    def _render_detailed_evaluation_html(self, ev: EvaluationResult, elapsed_ms: float) -> str:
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

        # Multi-Build & Season 16 Meta Alt Drop Matcher Banner ("Which Build Uses This?")
        if ev.alt_build_matches:
            alt_rows = []
            for am in ev.alt_build_matches[:2]:
                cls_bit = f" ({esc(am.class_name)})" if am.class_name else ""
                v_tag = f"[{esc(verdict_label(am.verdict, lang))}]" if am.verdict in ("KEEP", "ENCHANT", "ASPECT") else "[META]"
                alt_rows.append(
                    f"<div style='color:#f5e6ff; font-size:11px; margin-top:2px;'>"
                    f"<b>{esc(am.build_name)}</b>{cls_bit} "
                    f"<span style='color:#ecc77d; font-weight:700;'>{v_tag}</span>"
                    f" &mdash; <span style='color:#d9c8e8;'>{esc(am.reason)}</span></div>"
                )
            parts.append(
                f"<table width='100%' cellspacing='0' cellpadding='6' style='margin-top:6px;'><tr>"
                f"<td style='background-color:#231633; border:1px solid #a663cc; color:#f2d9ff; font-size:11.5px;'>"
                f"<b style='color:#ecc77d;'>&#9733; {esc(tr('alt_match_hdr', lang))}</b>"
                f"{''.join(alt_rows)}"
                f"</td></tr></table>"
            )

        # Affixes list
        if ev.matched_affixes or ev.synergy_affixes or ev.unwanted_affixes:
            syn_lbl = "Yararlı" if lang == "tr" else "Useful"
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
            for s in ev.synergy_affixes:
                val = _fmt_affix_val(s.value, s.is_percent, s.is_multiplicative)
                ga = " <span style='color:#ff6b6b; font-weight:700;'>[GA]</span>" if s.is_greater_affix else ""
                parts.append(
                    f"<div style='color:#f0c068; font-size:12px; margin-bottom:2px;'>"
                    f"~ {esc(val)}{esc(s.display_name)}{ga} "
                    f"<span style='color:#a99d8d; font-size:11px;'>({esc(syn_lbl)})</span></div>"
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

        # Extra warnings/reasons (e.g. Nightmare Sigil mods, Horadric Cube guard, duplicate resistance)
        for r in ev.reasons[:3]:
            r_col = "#f5c26b" if r.startswith(("⚠", "✦")) else ("#7ef5b1" if r.startswith(("✓", "★")) else "#a69b8e")
            parts.append(f"<div style='color:{r_col}; font-size:11px; margin-top:3px;'>&bull; {esc(r)}</div>")

        trade_hint = (
            f" &bull; {esc(tr('trade_hotkey_hint', lang, hotkey=self.trade_hotkey_label))}"
            if ev.slot not in ("gem", "unknown", "nightmare_sigil")
            else ""
        )
        det_action = ("Kapat" if lang == "tr" else "Close") if self.manual_dismiss else tr("overlay_footer", lang)
        parts.append(
            f"<div style='color:#6b6259; font-size:10px; margin-top:6px; text-align:right;'>"
            f"[{esc(self.hotkey_label)}] {esc(det_action)}{trade_hint}</div>"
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
            for s in ev.synergy_affixes:
                val = _fmt_affix_val(s.value, s.is_percent, s.is_multiplicative)
                rows.append(f"<div style='color:#f0c068; font-size:11px;'>~ {esc(val)}{esc(s.display_name)}</div>")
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

    @property
    def showing_kind(self) -> str:
        return self._showing_kind if self.isVisible() else ""

    def hide(self) -> None:  # noqa: A003
        self._hide_timer.stop()
        self._showing_kind = ""
        super().hide()

    def show_evaluation(
        self,
        ev: EvaluationResult,
        elapsed_ms: float,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 6500,
        compact: bool | None = None,
    ) -> None:
        use_compact = self.compact_mode if compact is None else compact
        self._showing_kind = "eval_compact" if use_compact else "eval_detailed"
        self._body.setMinimumWidth(310 if use_compact else 330)
        self._body.setMaximumWidth(400 if use_compact else 430)
        border_hex, _, _ = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        self._apply_border(border_hex)
        self._body.setText(self.render_evaluation_html(ev, elapsed_ms, compact=use_compact))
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
        self._showing_kind = "compare"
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

    def render_triage_badge_html(self, ev: EvaluationResult) -> str:
        """Ultra-minimal 1-line cursor badge for rapid Town Triage (F3) bag sweeps."""
        esc = html.escape
        lang = self.lang
        _, badge_bg, badge_fg = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        icon_map = {"KEEP": "&#10003;", "ENCHANT": "&#8635;", "ASPECT": "&#9733;", "SALVAGE": "&#10007;"}
        icon = icon_map.get(ev.verdict, "&bull;")
        v_short = verdict_label(ev.verdict, lang)
        # Keep item name crisp and compact so badge stays 1 clean line
        raw_name = (ev.item_name or "").strip()
        short_name = raw_name if len(raw_name) <= 22 else (raw_name[:21] + "…")

        extras: list[str] = []
        if ev.upgrade_comparison is not None and ev.upgrade_comparison.status == "UPGRADE":
            extras.append(
                "<span style='background-color:#153d27; color:#7ef5b1; font-weight:700; font-size:10px;'>"
                "&nbsp;&#8593; UP&nbsp;</span>"
            )
        if ev.trade_alert is not None:
            t_lbl = "TİCARET" if lang == "tr" else "TRADE"
            extras.append(
                f"<span style='background-color:#4b1f66; color:#f2d9ff; font-weight:700; font-size:10px;'>"
                f"&nbsp;&#9830; {t_lbl}&nbsp;</span>"
            )
        elif ev.codex_upgrade is not None and ev.codex_upgrade.is_upgrade:
            extras.append(
                "<span style='background-color:#132838; color:#9bd4ff; font-weight:700; font-size:10px;'>"
                "&nbsp;&#8679; CODEX&nbsp;</span>"
            )
        elif ev.verdict == "SALVAGE" and ev.alt_build_matches:
            extras.append(
                "<span style='background-color:#3a2054; color:#ecc77d; font-weight:700; font-size:10px;'>"
                "&nbsp;&#9733; ALT&nbsp;</span>"
            )

        extra_html = (" " + " ".join(extras)) if extras else ""
        name_col = "#9c9085" if (ev.verdict == "SALVAGE" and not extras) else "#f5e6c8"
        return (
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; font-size:11.5px;'>"
            f"&nbsp;{icon} {esc(v_short)}&nbsp;</span>"
            f"&nbsp;<span style='color:{name_col}; font-weight:600; font-size:11.5px;'>{esc(short_name)}</span>"
            f"{extra_html}"
        )

    def show_triage_pill(
        self,
        ev: EvaluationResult,
        elapsed_ms: float,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 2600,
        cursor_pos: tuple[int, int] | None = None,
    ) -> None:
        """Ultra-minimal 1-line color badge anchored right beside the cursor for Fast Town Triage (F3)."""
        self._showing_kind = "triage"
        self._body.setMinimumWidth(140)
        self._body.setMaximumWidth(340)
        border_hex, _, _ = _VERDICT_THEME.get(ev.verdict, _VERDICT_THEME["UNKNOWN"])
        if ev.trade_alert is not None or (ev.verdict == "SALVAGE" and ev.alt_build_matches):
            border_hex = "#a663cc"
        elif ev.verdict == "SALVAGE":
            border_hex = "#6e2c26"  # Subtle low-noise border for salvage drops
        self._apply_border(border_hex)
        self._body.setText(self.render_triage_badge_html(ev))

        if cursor_pos is not None:
            # Anchor right beside cursor (cursor_pos is in capture-monitor relative coordinates)
            cx, cy = cursor_pos
            cursor_anchor = (cx - 12, cy - 18, cx + 22, cy + 22)
            self._present(anchor_rect=cursor_anchor, monitor_origin=monitor_origin, duration_ms=duration_ms)
        else:
            self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)

    def show_notice(self, title: str, detail: str, duration_ms: int = 2400) -> None:
        self._showing_kind = "notice"
        self._body.setMinimumWidth(260)
        self._body.setMaximumWidth(380)
        self._apply_border("#7f8c8d")
        esc = html.escape
        self._body.setText(
            f"<div style='color:#f5e6c8; font-weight:700; font-size:13px;'>{esc(title)}</div>"
            f"<div style='color:#a99d8d; font-size:12px; margin-top:3px;'>{esc(detail)}</div>"
        )
        self._present(anchor_rect=None, monitor_origin=(0, 0), duration_ms=duration_ms)

    def render_poe2_evaluation_html(self, ev: Poe2EvaluationResult, elapsed_ms: float) -> str:
        """Render a crisp bilingual Sanctuary Obsidian overlay card for Path of Exile 2 items & Waystones."""
        esc = html.escape
        lang = self.lang
        _border, badge_bg, badge_fg, v_en, v_tr = _POE2_VERDICT_THEME.get(
            ev.verdict, _POE2_VERDICT_THEME["INFO"]
        )
        v_text = v_tr if lang == "tr" else v_en
        it = ev.item

        # Optional inline Upgrade / Downgrade chip vs equipped PoE 2 gear
        upg_chip = ""
        if ev.upgrade_comparison is not None:
            uc = ev.upgrade_comparison
            ubg, ufg, _ = _UPGRADE_THEME.get(uc.status, _UPGRADE_THEME["SIDEGRADE"])
            arrow = "&#8593; " if uc.status == "UPGRADE" else ("&#8595; " if uc.status == "DOWNGRADE" else "")
            upg_chip = (
                f"&nbsp;<span style='background-color:{ubg}; color:{ufg}; font-weight:700; font-size:10.5px;'>"
                f"&nbsp;{arrow}{esc(upgrade_label(uc.status, lang))}&nbsp;</span>"
            )

        parts: list[str] = []
        # Header
        parts.append(
            f"<table width='100%' cellspacing='0' cellpadding='0'><tr>"
            f"<td valign='middle'>"
            f"<span style='background-color:{badge_bg}; color:{badge_fg}; font-weight:700; font-size:11.5px;'>"
            f"&nbsp;&nbsp;{esc(v_text)}&nbsp;&nbsp;</span>"
            f"&nbsp;&nbsp;<span style='color:#f5e6c8; font-weight:700; font-size:13.5px;'>{esc(it.name)}</span>"
            f"{upg_chip}"
            f"</td>"
            f"<td align='right' valign='middle' style='color:#8f8579; font-size:10.5px;'>{elapsed_ms:.1f} ms</td>"
            f"</tr></table>"
        )

        # Sub-line: Rarity • Slot • iLvl • DPS/Defences • Prefix/Suffix count
        meta_bits: list[str] = [it.rarity.title(), poe2_slot_label(it.slot, lang)]
        if it.item_level:
            meta_bits.append(f"iLvl {it.item_level}")
        if it.quality > 0:
            meta_bits.append(f"+{it.quality}% Q")
        if it.sockets_total > 0:
            meta_bits.append(f"{it.sockets_filled}/{it.sockets_total}S")
        if it.total_dps:
            meta_bits.append(f"{it.total_dps:.0f} DPS")
        elif it.energy_shield or it.evasion or it.armour:
            defs = []
            if it.armour:
                defs.append(f"AR {it.armour}")
            if it.evasion:
                defs.append(f"EV {it.evasion}")
            if it.energy_shield:
                defs.append(f"ES {it.energy_shield}")
            meta_bits.append(" / ".join(defs))
        if it.is_corrupted:
            meta_bits.append("Corrupted")
        meta_bits.append(ev.build_name)

        parts.append(
            f"<div style='color:#9c9286; font-size:11px; margin-top:2px;'>{esc(' • '.join(meta_bits))}</div>"
        )
        parts.append(
            f"<div style='color:#efe8de; font-size:12.5px; margin-top:5px;'><b>{esc(ev.headline)}</b></div>"
        )
        if ev.upgrade_comparison is not None:
            uc = ev.upgrade_comparison
            c_col = "#5fe39d" if uc.status == "UPGRADE" else ("#f28b82" if uc.status == "DOWNGRADE" else "#ecc77d")
            parts.append(
                f"<div style='color:{c_col}; font-size:11px; margin-top:3px;'>{esc(uc.summary)}</div>"
            )

        # Waystone Report Panel
        if ev.waystone_report is not None:
            wr = ev.waystone_report
            parts.append(
                f"<div style='color:#c7bfb2; font-size:11.5px; margin-top:4px;'>{esc(wr.summary)}</div>"
            )
            if wr.dangerous_mods:
                bg = "#3b1414" if wr.danger_level == "DEADLY" else "#2e220f"
                bd = "#e04848" if wr.danger_level == "DEADLY" else "#e6a23c"
                col = "#ffaaaa" if wr.danger_level == "DEADLY" else "#f5d08a"
                items_html = "".join(f"<div>&#9888; {esc(dm)}</div>" for dm in wr.dangerous_mods[:6])
                parts.append(
                    f"<div style='background-color:{bg}; border:1px solid {bd}; padding:7px 9px; margin-top:7px; color:{col}; font-size:11.5px;'>"
                    f"{items_html}</div>"
                )
            parts.append(
                f"<div style='color:#b5ab9e; font-size:11.5px; margin-top:6px;'>{esc(wr.recommendation)}</div>"
            )
            footer = "PoE 2 • Ctrl+C / Ctrl+Alt+C • Tıklama geçirgen" if lang == "tr" else "PoE 2 • Ctrl+C / Ctrl+Alt+C • Click-through"
            parts.append(f"<div style='color:#6e675e; font-size:10px; margin-top:7px;' align='right'>{esc(footer)}</div>")
            return "".join(parts)

        # Purple Cross-Build Trade Alert Banner
        if ev.trade_alert is not None:
            parts.append(
                f"<div style='background-color:#2c153d; border:1px solid #a663cc; padding:6px 8px; margin-top:7px;'>"
                f"<div style='color:#e3b3ff; font-size:11.5px; font-weight:700;'>&#9830; {esc(ev.trade_alert.headline)}</div>"
                f"<div style='color:#ebd8f7; font-size:11px; margin-top:2px;'>{esc(ev.trade_alert.reason)}</div>"
                f"</div>"
            )

        # Gold Alt-Build Match Banner (saved PoE 2 alts)
        if ev.alt_match_label:
            parts.append(
                f"<div style='background-color:#261f12; border:1px solid #b58d3d; padding:5px 8px; margin-top:6px;'>"
                f"<div style='color:#f5d27a; font-size:11.5px; font-weight:700;'>&#9733; {esc(ev.alt_match_label)}</div>"
                f"</div>"
            )

        # Prefix / Suffix pill line (when available)
        if it.prefixes_count is not None and it.suffixes_count is not None and it.max_affixes_per_side > 0:
            p_tag = f"Prefix: {it.prefixes_count}/{it.max_affixes_per_side}"
            s_tag = f"Suffix: {it.suffixes_count}/{it.max_affixes_per_side}"
            exact_hint = "" if it.has_advanced_info else (" (Ctrl+Alt+C = tam tier)" if lang == "tr" else " (Ctrl+Alt+C = exact tiers)")
            parts.append(
                f"<div style='color:#7cc4f5; font-size:11px; margin-top:5px;'>"
                f"<b>{esc(p_tag)}</b> &nbsp;&bull;&nbsp; <b>{esc(s_tag)}</b>"
                f"<span style='color:#7f756a;'>{esc(exact_hint)}</span></div>"
            )

        # Matched / Unmatched Mods list
        if ev.matched_mods:
            rows = []
            for mm in ev.matched_mods[:8]:
                t_badge = f" <span style='color:#ecc77d;'>[T{mm.mod.tier}]</span>" if mm.mod.tier is not None else ""
                if mm.matched:
                    col = "#5fe39d" if mm.priority == "core" else "#a7e6be"
                    rows.append(f"<div style='color:{col}; font-size:11.5px;'>&#10003; {esc(mm.mod.raw_text)}{t_badge}</div>")
                else:
                    rows.append(f"<div style='color:#9c9286; font-size:11px;'>&bull; {esc(mm.mod.raw_text)}{t_badge}</div>")
            parts.append("<div style='margin-top:5px;'>" + "".join(rows) + "</div>")

        # Next Safe Permanent Craft Step (No Scouring!)
        if ev.market_price_text:
            mp_lbl = "Canlı Piyasa Fiyatı" if lang == "tr" else "Live Market Price"
            parts.append(
                f"<div style='background-color:#261b33; border:1px solid #8a4cd4; padding:6px 9px; margin-top:6px;'>"
                f"<span style='color:#d8b4fe; font-size:11.5px; font-weight:700;'>&#128176; {esc(mp_lbl)}:</span> "
                f"<b style='color:#ffffff; font-size:12px;'>{esc(ev.market_price_text)}</b></div>"
            )

        if ev.omen_recipe is not None:
            om = ev.omen_recipe
            cost_bit = (
                f" (~{om.est_cost_exalted:,.1f} Ex / {om.est_cost_divine:.2f} Div)"
                if om.est_cost_exalted > 0
                else ""
            )
            warn_html = (
                f"<div style='color:#f5c26b; font-size:10.5px; margin-top:3px;'>&#9888; {esc(om.warning)}</div>"
                if om.warning
                else ""
            )
            parts.append(
                f"<div style='background-color:#22182b; border:1px solid #7548a8; padding:7px 9px; margin-top:6px;'>"
                f"<div style='color:#d8b4fe; font-size:11.5px; font-weight:700;'>&#10022; {esc(om.title)}{esc(cost_bit)}</div>"
                f"<div style='color:#e8dff0; font-size:11px; margin-top:2px;'>{esc(om.reason)}</div>"
                f"{warn_html}</div>"
            )

        if ev.next_craft_step is not None:
            st = ev.next_craft_step
            lbl = "Sıradaki Craft Adımı" if lang == "tr" else "Next Safe Craft Step"
            parts.append(
                f"<div style='background-color:#241e12; border:1px solid #6e5523; padding:7px 9px; margin-top:7px;'>"
                f"<div style='color:#ecc77d; font-size:11.5px; font-weight:700;'>{esc(lbl)} [{esc(st.action)} • {esc(st.currency)}]</div>"
                f"<div style='color:#efe8de; font-size:11.5px; margin-top:2px;'>{esc(st.instruction)}</div>"
            )
            if len(ev.craft_steps) > 1:
                after = " → ".join(s.action for s in ev.craft_steps[1:])
                after_lbl = "Sonrası:" if lang == "tr" else "Then:"
                parts.append(f"<div style='color:#a89e92; font-size:10.5px; margin-top:3px;'>{after_lbl} {esc(after)}</div>")
            parts.append("</div>")

        # Salvage Bench vs Disenchant tip (for off-build drops)
        if ev.verdict in ("SALVAGE_BENCH", "DISENCHANT", "VENDOR") and ev.salvage_tip:
            parts.append(
                f"<div style='background-color:#152533; border:1px solid #35678f; padding:6px 8px; margin-top:7px; color:#bce0ff; font-size:11.5px;'>"
                f"{esc(ev.salvage_tip)}</div>"
            )

        # Build Slot Target footer box
        if ev.slot_target_summary:
            tgt_lbl = "Build Hedefi" if lang == "tr" else "Build Target"
            parts.append(
                f"<div style='background-color:#1c1917; border:1px solid #332c26; padding:6px 8px; margin-top:6px;'>"
                f"<div style='color:#cfa254; font-size:11px; font-weight:700;'>{esc(tgt_lbl)}: {esc(poe2_slot_label(it.slot, lang))}</div>"
                f"<div style='color:#bfb6a8; font-size:11px; margin-top:2px;'>{esc(ev.slot_target_summary)}</div>"
                f"</div>"
            )

        footer = (
            f"PoE 2 • Ctrl+C / Ctrl+Alt+C • [{self.triage_hotkey_label}] Takılı Kaydet • [{self.trade_hotkey_label}] Trade • Tıklama geçirgen"
            if lang == "tr"
            else f"PoE 2 • Ctrl+C / Ctrl+Alt+C • [{self.triage_hotkey_label}] Mark Equipped • [{self.trade_hotkey_label}] Smart Trade • Click-through"
        )
        parts.append(f"<div style='color:#6e675e; font-size:10px; margin-top:7px;' align='right'>{esc(footer)}</div>")
        return "".join(parts)

    def show_poe2_evaluation(
        self,
        ev: Poe2EvaluationResult,
        elapsed_ms: float = 3.0,
        anchor_rect: tuple[int, int, int, int] | None = None,
        monitor_origin: tuple[int, int] = (0, 0),
        duration_ms: int = 7500,
    ) -> None:
        self._showing_kind = "poe2_eval"
        self._body.setMinimumWidth(330)
        self._body.setMaximumWidth(430)
        border_hex = _POE2_VERDICT_THEME.get(ev.verdict, _POE2_VERDICT_THEME["INFO"])[0]
        self._apply_border(border_hex)
        self._body.setText(self.render_poe2_evaluation_html(ev, elapsed_ms))
        self._present(anchor_rect=anchor_rect, monitor_origin=monitor_origin, duration_ms=duration_ms)


class MiniHudStrip(QWidget):
    """Optional ultra-thin click-through 1-line status & hotkey strip docked cleanly on Monitor 1 (Game Monitor)."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._frame = QFrame(self)
        self._frame.setObjectName("miniHud")
        self._frame.setStyleSheet(
            """
            QFrame#miniHud {
                background-color: rgba(15, 13, 11, 200);
                border: 1px solid rgba(207, 162, 84, 155);
                border-radius: 6px;
            }
            QLabel {
                color: #dfd6c8;
                font-family: "Segoe UI", sans-serif;
                font-size: 11px;
                background: transparent;
            }
            """
        )
        fl = QVBoxLayout(self._frame)
        fl.setContentsMargins(10, 4, 10, 4)
        self._lbl = QLabel(self._frame)
        self._lbl.setTextFormat(Qt.TextFormat.RichText)
        fl.addWidget(self._lbl)
        outer.addWidget(self._frame)

    def format_status_html(
        self,
        *,
        hotkey_scan: str,
        hotkey_triage: str,
        hotkey_skills: str,
        hotkey_paragon: str,
        triage_enabled: bool,
        strictness: str,
        build_name: str,
        lang: str = "tr",
        game: str = "d4",
        hotkey_trade: str = "F7",
        poe2_spirit_text: str = "",
        poe2_league: str = "",
        poe2_zone_text: str = "",
    ) -> str:
        esc = html.escape
        tr_mode = lang == "tr"
        short_build = build_name if len(build_name) <= 24 else (build_name[:23] + "…")
        if game == "poe2":
            ev_w = "Değerlendir" if tr_mode else "Eval"
            eq_w = "Takılı" if tr_mode else "Equip"
            g_w = "Gem" if tr_mode else "Gems"
            p_w = "Pasif/Atlas" if tr_mode else "Passives"
            tr_w = "Trade"
            sp_part = f" &nbsp;&bull;&nbsp; <span style='color:#ecc77d;'>Spirit {esc(poe2_spirit_text)}</span>" if poe2_spirit_text else ""
            lg_part = f" &nbsp;&bull;&nbsp; <span style='color:#7cc4f5;'>{esc(poe2_league)}</span>" if poe2_league else ""
            zn_part = f" &nbsp;&bull;&nbsp; <span style='color:#5fe39d;'>{esc(poe2_zone_text)}</span>" if poe2_zone_text else ""
            return (
                f"<span style='color:#3fb984; font-weight:700;'>PoE 2</span> &nbsp;&bull;&nbsp; "
                f"<b style='color:#ecc77d;'>[Ctrl+C]</b> {ev_w} &nbsp;&bull;&nbsp; "
                f"<b style='color:#ecc77d;'>[{esc(hotkey_triage)}]</b> {eq_w} &nbsp;&bull;&nbsp; "
                f"<b style='color:#ecc77d;'>[{esc(hotkey_skills)}]</b> {g_w} &nbsp;&bull;&nbsp; "
                f"<b style='color:#ecc77d;'>[{esc(hotkey_paragon)}]</b> {p_w} &nbsp;&bull;&nbsp; "
                f"<b style='color:#ecc77d;'>[{esc(hotkey_trade)}]</b> {tr_w}"
                f"{sp_part}{lg_part}{zn_part} &nbsp;&bull;&nbsp; "
                f"<span style='color:#f5ecde;'>{esc(short_build or '—')}</span>"
            )
        str_map = (
            {"relaxed": "Rahat", "balanced": "Dengeli", "strict": "Sıkı"}
            if tr_mode
            else {"relaxed": "Relaxed", "balanced": "Balanced", "strict": "Strict"}
        )
        str_lbl = str_map.get(strictness, strictness.title())
        triage_txt = (
            ("<span style='color:#58d68d; font-weight:700;'>AÇIK</span>" if tr_mode else "<span style='color:#58d68d; font-weight:700;'>ON</span>")
            if triage_enabled
            else ("<span style='color:#8f8579;'>Kapalı</span>" if tr_mode else "<span style='color:#8f8579;'>Off</span>")
        )
        scan_w = "Tara" if tr_mode else "Scan"
        auto_w = "Oto" if tr_mode else "Auto"
        sk_w = "Skill"
        pg_w = "Paragon"
        return (
            f"<b style='color:#ecc77d;'>[{esc(hotkey_scan)}]</b> {scan_w} &nbsp;&bull;&nbsp; "
            f"<b style='color:#ecc77d;'>[{esc(hotkey_triage)}]</b> {auto_w}: {triage_txt} &nbsp;&bull;&nbsp; "
            f"<b style='color:#ecc77d;'>[{esc(hotkey_skills)}]</b> {sk_w} &nbsp;&bull;&nbsp; "
            f"<b style='color:#ecc77d;'>[{esc(hotkey_paragon)}]</b> {pg_w} &nbsp;&bull;&nbsp; "
            f"<span style='color:#7cc4f5;'>{esc(str_lbl)}</span> &nbsp;&bull;&nbsp; "
            f"<span style='color:#f5ecde;'>{esc(short_build or '—')}</span>"
        )

    def update_status(
        self,
        *,
        hotkey_scan: str,
        hotkey_triage: str,
        hotkey_skills: str,
        hotkey_paragon: str,
        triage_enabled: bool,
        strictness: str,
        build_name: str,
        lang: str = "tr",
        visible: bool = True,
        game: str = "d4",
        hotkey_trade: str = "F7",
        poe2_spirit_text: str = "",
        poe2_league: str = "",
        poe2_zone_text: str = "",
    ) -> None:
        self._lbl.setText(
            self.format_status_html(
                hotkey_scan=hotkey_scan,
                hotkey_triage=hotkey_triage,
                hotkey_skills=hotkey_skills,
                hotkey_paragon=hotkey_paragon,
                triage_enabled=triage_enabled,
                strictness=strictness,
                build_name=build_name,
                lang=lang,
                game=game,
                hotkey_trade=hotkey_trade,
                poe2_spirit_text=poe2_spirit_text,
                poe2_league=poe2_league,
                poe2_zone_text=poe2_zone_text,
            )
        )
        self.adjustSize()
        primary = QGuiApplication.primaryScreen()
        if primary is not None:
            geo = primary.geometry()
            px = geo.x() + max(12, (geo.width() - self.width()) // 2)
            py = geo.y() + 8
            self.move(int(px), int(py))
        if visible:
            self.show()
            apply_clickthrough_overlay_flags(int(self.winId()))
        else:
            self.hide()
