from __future__ import annotations

import html
import os
import sys
import webbrowser
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    BuildProfile,
    ImportResult,
    audit_character,
    check_torment_caps,
    estimate_stats_from_ledger,
    evaluate_combat_breakpoints,
    export_d4lf_yaml,
    export_filter_checklist,
    extract_build_source_url,
    import_build,
    load_build_profile,
    recommend_skill_combo,
)
from d4companion.builds.cap_checker import RESIST_ELEMENTS
from d4companion.data import (
    BOSS_MAT_SPECS,
    DlcBuildAdaptation,
    DlcConfig,
    adapt_build_for_dlc,
    adapt_drop_source_for_dlc,
    analyze_build_dlc_gaps,
    calculate_boss_runs,
    get_season_blessings_profiles,
    get_system_dlc_guides,
    lookup_aspect_source,
    lookup_unique_source,
    resolve_blessing_profile_for_build,
    resolve_socket_recommendations,
)
from d4companion.data.beginner_guides import BOSS_LADDER, GLOSSARY_ENTRIES, SETUP_CHECKLIST
from d4companion.data.milestones import PROGRESSION_MILESTONES
from d4companion.i18n import slot_label, tr
from d4companion.live import (
    DEFAULT_BRIDGE_PORT,
    clear_debug_dir,
    count_debug_bundles,
    fetch_world_event_status,
    generate_bookmarklet_js,
    is_autostart_enabled,
    set_autostart_enabled,
)
from d4companion.paths import get_poe2_builds_dir, get_runtime_root
from d4companion.overlay.poe2_pages import (
    build_poe2_builds_page,
    build_poe2_crafting_page,
    build_poe2_guides_page,
    build_poe2_overview_page,
    build_poe2_settings_page,
    build_poe2_survival_page,
)
from d4companion.overlay.poe2_power_tools import build_poe2_power_tools_page
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.parsing import CharacterStatsSnapshot, scan_character_stats_image
from d4companion.poe2 import (
    Poe2BuildProfile,
    Poe2ClientLogWatcher,
    Poe2EconomyStore,
    Poe2GearLedger,
    discover_poe2_builds,
)
from d4companion.state import GearLedger, ProgressStore, SessionTracker, TownChecklist


class _ImportWorker(QThread):
    completed = Signal(object)

    def __init__(self, raw: str, builds_dir: Path, override_name: str | None) -> None:
        super().__init__()
        self._raw = raw
        self._builds_dir = builds_dir
        self._override_name = override_name

    def run(self) -> None:
        try:
            res = import_build(self._raw, builds_dir=self._builds_dir, override_name=self._override_name)
        except Exception as exc:
            res = ImportResult(success=False, error=str(exc))
        self.completed.emit(res)


def _scroll_page(widget: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


def _kpi_card(label: str, value: str, sub: str = "", value_color: str = "#f5ecde") -> QFrame:
    card = QFrame()
    card.setObjectName("kpiCard")
    vl = QVBoxLayout(card)
    vl.setContentsMargins(14, 12, 14, 12)
    vl.setSpacing(3)
    lbl = QLabel(label.upper())
    lbl.setStyleSheet("color: #8f857a; font-size: 10.5px; font-weight: 700; letter-spacing: 0.5px;")
    vl.addWidget(lbl)
    val = QLabel(value)
    val.setStyleSheet(f"color: {value_color}; font-size: 18px; font-weight: 700;")
    vl.addWidget(val)
    if sub:
        sl = QLabel(sub)
        sl.setWordWrap(True)
        sl.setStyleSheet("color: #9e9488; font-size: 11px;")
        vl.addWidget(sl)
    return card


def _render_build_preview(
    profile: BuildProfile,
    lang: str,
    dlc_config: DlcConfig | None = None,
    warnings: list[str] | None = None,
) -> str:
    eff_dlc = dlc_config or DlcConfig()
    esc = html.escape
    extras: list[str] = []
    if profile.skills and (profile.skills.skill_bar or profile.skills.allocations):
        extras.append(
            f"{len(profile.skills.allocations)} yetenek"
            if lang == "tr"
            else f"{len(profile.skills.allocations)} skills"
        )
    if profile.paragon and profile.paragon.boards:
        extras.append(
            f"{len(profile.paragon.boards)} Paragon tahtası"
            if lang == "tr"
            else f"{len(profile.paragon.boards)} Paragon boards"
        )
    if profile.mercenary and profile.mercenary.primary:
        extras.append(f"Mercenary: {profile.mercenary.primary}")
    if profile.talisman and (profile.talisman.seal or profile.talisman.charms):
        extras.append(f"Talisman ({len(profile.talisman.charms)})")
    if profile.specialization and profile.specialization.choices:
        spec_names = ", ".join(c.name for c in profile.specialization.choices[:2])
        extras.append(spec_names)
    if profile.activity_trees:
        extras.append(
            f"{len(profile.activity_trees)} aktivite ağacı"
            if lang == "tr"
            else f"{len(profile.activity_trees)} activity trees"
        )
    extra_str = (" &bull; " + " &bull; ".join(extras)) if extras else ""

    slots_word = "slot" if lang == "tr" else "slots"
    parts: list[str] = [
        f"<div style='font-size:16px; font-weight:700; color:#f5ecde; margin-bottom:2px;'>{esc(profile.name)}</div>",
        f"<div style='color:#a89e92; font-size:11.5px; margin-bottom:8px;'>"
        f"{esc(profile.class_name)} &bull; {len(profile.slots)} {slots_word} &bull; Min IP {profile.min_item_power}{extra_str}</div>",
    ]
    if warnings:
        w_items = "".join(f"<li>{esc(w)}</li>" for w in warnings)
        hdr = f"Aktarım Notları ({len(warnings)}):" if lang == "tr" else f"Import Notes ({len(warnings)}):"
        parts.append(
            f"<div style='background:#2b1e10; border:1px solid #6e481a; padding:8px; color:#f5c26b; font-size:11px; margin-bottom:8px;'>"
            f"<b>{hdr}</b><ul style='margin:4px 0 0 16px;'>{w_items}</ul></div>"
        )

    # Character Specialization card in Build Preview
    if profile.specialization and (profile.specialization.choices or profile.specialization.weapon_assignments):
        spec = profile.specialization
        spec_hdr = f"{tr('spec_header', lang)} — {spec.system_name}"
        spec_rows: list[str] = []
        bond_lbl = tr("spec_bond_tag", lang)
        for ch in spec.choices:
            btag = f" <span style='color:#ecc77d;'>★ ({esc(bond_lbl)})</span>" if ch.is_bonded else ""
            det = f" <span style='color:#9e9488;'>— {esc(ch.detail)}</span>" if ch.detail else ""
            spec_rows.append(
                f"<li><span style='color:#a89e92;'>{esc(ch.slot)}:</span> <b style='color:#f5ecde;'>{esc(ch.name)}</b>{btag}{det}</li>"
            )
        if spec.weapon_assignments:
            wa = ", ".join(f"{esc(k)} → {esc(v)}" for k, v in spec.weapon_assignments.items())
            spec_rows.append(f"<li><span style='color:#a89e92;'>{esc(tr('weapon_assignments', lang))}:</span> {wa}</li>")
        parts.append(
            f"<div style='background:#1e1913; border:1px solid #57452b; padding:8px 10px; margin-bottom:8px; font-size:11.5px;'>"
            f"<b style='color:#ecc77d;'>{esc(spec_hdr)}</b>"
            f"<ul style='margin:4px 0 0 16px; padding:0;'>{''.join(spec_rows)}</ul></div>"
        )

    # Best Skill Combo & Combat Rotation card in Build Preview
    combo_rec = recommend_skill_combo(profile, lang=lang)
    if combo_rec is not None and combo_rec.combo_steps:
        chain_html = " <span style='color:#cfa254; font-weight:800;'>➜</span> ".join(
            (
                (f"<span style='color:#cfa254;'>[{esc(st.keybind)}]</span> " if st.keybind else "")
                + f"<b style='color:#fff6e5;'>{esc(st.skill)}</b>"
                + (f" <span style='color:#7bdcb5;'>({esc(st.tag)})</span>" if st.tag else "")
            )
            for st in combo_rec.combo_steps
        )
        c_lines = [f"<div style='margin-top:4px;'>{chain_html}</div>"]
        if combo_rec.synergy_tip:
            c_lines.append(
                f"<div style='color:#c7d9ce; margin-top:3px;'>{esc(combo_rec.synergy_tip)}</div>"
            )
        extra_bits: list[str] = []
        if combo_rec.boss_burst:
            bs = ", ".join(
                f"[{esc(s.keybind)}] {esc(s.skill)}" if s.keybind else esc(s.skill)
                for s in combo_rec.boss_burst
            )
            extra_bits.append(f"<b style='color:#ecc77d;'>{esc(tr('combo_boss_lbl', lang))}</b> {bs}")
        if combo_rec.reactive_skills:
            rs = ", ".join(
                f"[{esc(s.keybind)}] {esc(s.skill)}" if s.keybind else esc(s.skill)
                for s in combo_rec.reactive_skills
            )
            extra_bits.append(f"<b style='color:#8ec5e8;'>{esc(tr('combo_reactive_lbl', lang))}</b> {rs}")
        if extra_bits:
            c_lines.append(
                f"<div style='color:#9db2a5; font-size:10.5px; margin-top:3px;'>{' &nbsp;&bull;&nbsp; '.join(extra_bits)}</div>"
            )
        if combo_rec.guide_tips:
            g_lis = "".join(f"<li>{esc(gt)}</li>" for gt in combo_rec.guide_tips[:3])
            c_lines.append(f"<ul style='margin:4px 0 0 16px; color:#b8c7be; font-size:10.5px;'>{g_lis}</ul>")
        parts.append(
            f"<div style='background:#131c18; border:1px solid #2b5944; padding:8px 10px; margin-bottom:8px; font-size:11.5px;'>"
            f"<b style='color:#5fe39d;'>{esc(tr('combo_preview_hdr', lang))}</b>"
            f"{''.join(c_lines)}</div>"
        )

    # Seasonal & Activity Trees summary card in Build Preview
    if profile.activity_trees:
        act_hdr = (
            "Sezonluk & Aktivite Ağacı Sırası (F4 → Sezon & Aktivite)"
            if lang == "tr"
            else "Seasonal & Activity Tree Progression (F4 → Seasonal & Activity)"
        )
        pts_w = "puan" if lang == "tr" else "pts"
        act_rows: list[str] = []
        for at in profile.activity_trees:
            icon = "★ " if at.category == "seasonal" else ("◆ " if at.category == "tactics" else "• ")
            seq = " → ".join(
                f"{esc(n.name)} ({n.points}/{n.max_points})" if n.max_points > 1 else esc(n.name)
                for n in at.nodes[:8]
            )
            if len(at.nodes) > 8:
                seq += f" (+{len(at.nodes) - 8})"
            act_rows.append(
                f"<tr><td valign='top' style='color:#ecc77d; font-weight:700; white-space:nowrap; padding:3px 8px 3px 0;'>"
                f"{icon}{esc(at.name)} ({at.total_points} {pts_w})</td>"
                f"<td valign='top' style='color:#d4cabd; padding:3px 0;'>{seq}</td></tr>"
            )
        parts.append(
            f"<div style='background:#171412; border:1px solid #383029; padding:8px 10px; margin-bottom:8px; font-size:11px;'>"
            f"<b style='color:#5fe39d;'>{esc(act_hdr)}</b>"
            f"<table width='100%' cellspacing='0' cellpadding='0' style='margin-top:4px;'>{''.join(act_rows)}</table></div>"
        )

    # Season Blessings Priority (Smoldering Ashes) matched to Leveling vs Endgame build
    bl_prof = resolve_blessing_profile_for_build(profile, lang=lang)
    if bl_prof.entries:
        bl_seq = " <span style='color:#cfa254; font-weight:700;'>➜</span> ".join(
            f"<b style='color:#f5ecde;'>#{e.order} {esc(e.name)}</b> <span style='color:#9e9488;'>({e.max_ranks}/{e.max_ranks})</span>"
            for e in bl_prof.entries
        )
        parts.append(
            f"<div style='background:#1d1712; border:1px solid #594127; padding:8px 10px; margin-bottom:8px; font-size:11px;'>"
            f"<b style='color:#ecc77d;'>✦ {esc(tr('blessings_preview_hdr', lang))} — {esc(bl_prof.label)}</b>"
            f"<div style='margin-top:4px; color:#dfd6c8;'>{bl_seq}</div>"
            f"<div style='margin-top:3px; color:#9e9488; font-size:10.5px;'>{esc(bl_prof.respec_tip)}</div></div>"
        )

    th_slot = "Slot"
    th_target = "Hedef Unique / Aspect ve Kaynak" if lang == "tr" else "Target Unique / Aspect & Drop Source"
    th_aff = "Öncelikli Statlar ve Temper" if lang == "tr" else "Priority Affixes & Tempers"

    parts.append("<table width='100%' cellspacing='0' cellpadding='7' style='background:#161311;'>")
    parts.append(
        f"<tr style='background:#1d1916; color:#a89e92; font-size:11px;'>"
        f"<th align='left'>{th_slot}</th><th align='left'>{th_target}</th><th align='left'>{th_aff}</th></tr>"
    )
    for sname, rules in profile.slots.items():
        slbl = slot_label(sname, lang)
        targets: list[str] = []
        for u in rules.preferred_uniques:
            src = adapt_drop_source_for_dlc(lookup_unique_source(u.name, u.source), eff_dlc, lang=lang)
            targets.append(
                f"<div style='color:#ecc77d;'><b>&#9733; {esc(u.name)}</b>"
                f"<br><span style='color:#968c80; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        for a in rules.preferred_aspects:
            src = adapt_drop_source_for_dlc(lookup_aspect_source(a.name, a.source), eff_dlc, lang=lang)
            targets.append(
                f"<div style='color:#f0a868;'><b>&#9733; {esc(a.name)}</b>"
                f"<br><span style='color:#968c80; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        if not targets:
            targets.append(
                "<span style='color:#72685e;'>Herhangi bir Legendary</span>"
                if lang == "tr"
                else "<span style='color:#72685e;'>Any Legendary</span>"
            )

        aff_bits = []
        for ap in rules.affixes[:5]:
            disp = ap.display_name or ap.key.replace("_", " ").title()
            col = "#5fe39d" if ap.priority == "core" else ("#b5e3c7" if ap.priority == "high" else "#c7bfb2")
            aff_bits.append(f"<span style='color:{col};'>{esc(disp)}</span>")
        aff_html = ", ".join(aff_bits) if aff_bits else "—"
        if rules.recommended_tempers:
            aff_html += f"<br><span style='color:#7cc4f5; font-size:10.5px;'>Temper: {esc(', '.join(rules.recommended_tempers))}</span>"
        if rules.recommended_gems:
            res_gems, _ = resolve_socket_recommendations(
                rules.recommended_gems, slot=sname, class_name=profile.class_name, owns_dlc=eff_dlc.vessel_of_hatred
            )
            aff_html += f"<br><span style='color:#a89e92; font-size:10.5px;'>Soket: {esc(', '.join(res_gems))}</span>"

        parts.append(
            f"<tr style='font-size:11.5px;'>"
            f"<td valign='top' style='color:#f5ecde; font-weight:700; border-top:1px solid #26211d;'>{esc(slbl)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{''.join(targets)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{aff_html}</td>"
            f"</tr>"
        )
    parts.append("</table>")
    return "".join(parts)


class ControlCenterDialog(QDialog):
    """Unified Sanctuary Obsidian Desktop Control Center (Left-Sidebar Workspace)."""

    def __init__(
        self,
        builds_dir: Path,
        active_build: BuildProfile | None,
        dlc_config: DlcConfig,
        progress: ProgressStore,
        ledger: GearLedger,
        town_checklist: TownChecklist,
        lang: str = "en",
        torment_tier: int = 1,
        engine_name: str = "winrt",
        game_ocr_language: str = "en",
        loot_strictness: str = "balanced",
        overlay_compact_mode: bool = True,
        overlay_manual_dismiss: bool = True,
        prefer_secondary_monitor: bool = True,
        show_mini_hud: bool = False,
        dlc_adaptation: DlcBuildAdaptation | None = None,
        diablo_only: bool = True,
        triage_enabled: bool = False,
        triage_sound: bool = True,
        debug_captures: bool = False,
        auto_save_failed_scans: bool = True,
        debug_dir: Path | None = None,
        active_character: str = "Default",
        triage_full_card: bool = False,
        event_alerts: bool = True,
        bridge_enabled: bool = True,
        bridge_port: int = DEFAULT_BRIDGE_PORT,
        bridge_running: bool = False,
        scan_hotkey: str = "F2",
        triage_hotkey: str = "F3",
        skill_hotkey: str = "F4",
        paragon_hotkey: str = "F5",
        next_skill_hotkey: str = "F6",
        trade_hotkey: str = "F7",
        session: SessionTracker | None = None,
        game_mode: str = "auto",
        effective_game: str = "d4",
        poe2_builds_dir: Path | None = None,
        active_poe2_build: Poe2BuildProfile | None = None,
        poe2_clipboard_watch: bool = True,
        poe2_league: str = "Standard",
        poe2_ledger: Poe2GearLedger | None = None,
        poe2_character: str = "Default",
        poe2_oauth_client_id: str = "",
        poe2_economy: Poe2EconomyStore | None = None,
        poe2_log_watcher: Poe2ClientLogWatcher | None = None,
        poe2_client_log_path: str = "",
        poe2_client_log_watch: bool = True,
        initial_page: int = 0,
        on_activate_build: Callable[[BuildProfile], None] | None = None,
        on_set_stage: Callable[[str | None], None] | None = None,
        on_activate_poe2_build: Callable[[Poe2BuildProfile], None] | None = None,
        on_delete_build: Callable[[str], BuildProfile | None] | None = None,
        on_delete_poe2_build: Callable[[str], Poe2BuildProfile | None] | None = None,
        on_set_game_mode: Callable[[str], None] | None = None,
        on_switch_effective_game: Callable[[str], None] | None = None,
        on_toggle_poe2_watch: Callable[[bool], None] | None = None,
        on_set_poe2_league: Callable[[str], None] | None = None,
        on_set_poe2_character: Callable[[str], None] | None = None,
        on_set_poe2_oauth_client_id: Callable[[str], None] | None = None,
        on_register_poe2_oauth_callback: Callable[[Callable[[dict[str, str]], tuple[bool, str]] | None], bool] | None = None,
        on_toggle_poe2_log_watch: Callable[[bool], None] | None = None,
        on_set_poe2_client_log_path: Callable[[str], None] | None = None,
        on_open_poe2_gems: Callable[[], None] | None = None,
        on_open_poe2_passives: Callable[[], None] | None = None,
        on_set_character: Callable[[str], None] | None = None,
        on_toggle_voh: Callable[[bool], None] | None = None,
        on_toggle_loh: Callable[[bool], None] | None = None,
        on_set_language: Callable[[str], None] | None = None,
        on_set_game_ocr_language: Callable[[str], None] | None = None,
        on_open_onboarding: Callable[[], None] | None = None,
        on_set_engine: Callable[[str], None] | None = None,
        on_set_strictness: Callable[[str], None] | None = None,
        on_toggle_overlay_compact: Callable[[bool], None] | None = None,
        on_toggle_overlay_manual_dismiss: Callable[[bool], None] | None = None,
        on_toggle_prefer_secondary_monitor: Callable[[bool], None] | None = None,
        on_toggle_show_mini_hud: Callable[[bool], None] | None = None,
        on_update_hotkeys: Callable[[dict[str, str]], tuple[bool, str]] | None = None,
        on_toggle_diablo_only: Callable[[bool], None] | None = None,
        on_toggle_triage: Callable[[bool], None] | None = None,
        on_toggle_triage_full_card: Callable[[bool], None] | None = None,
        on_toggle_triage_sound: Callable[[bool], None] | None = None,
        on_toggle_event_alerts: Callable[[bool], None] | None = None,
        on_toggle_bridge: Callable[[bool], None] | None = None,
        on_toggle_debug: Callable[[bool], None] | None = None,
        on_toggle_auto_save_failed: Callable[[bool], None] | None = None,
        on_open_debug_dir: Callable[[], None] | None = None,
        on_reset_gear: Callable[[], None] | None = None,
        on_reset_codex: Callable[[], None] | None = None,
        on_scan_stats_c: Callable[[], CharacterStatsSnapshot | None] | None = None,
        on_open_skills: Callable[[], None] | None = None,
        on_open_paragon: Callable[[], None] | None = None,
        on_open_paragon_overlay: Callable[[], None] | None = None,
        on_price_check_last: Callable[[], None] | None = None,
        on_reset_session: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint,
        )
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.builds_dir = builds_dir
        self.active_build = active_build
        self.dlc_config = dlc_config
        self.progress = progress
        self.ledger = ledger
        self.town_checklist = town_checklist
        self.lang = lang
        self.torment_tier = torment_tier
        self.engine_name = engine_name
        self.game_ocr_language = game_ocr_language if game_ocr_language in ("en", "tr") else "en"
        self.loot_strictness = (
            loot_strictness if loot_strictness in ("relaxed", "balanced", "strict") else "balanced"
        )
        self.overlay_compact_mode = bool(overlay_compact_mode)
        self.overlay_manual_dismiss = bool(overlay_manual_dismiss)
        self.prefer_secondary_monitor = bool(prefer_secondary_monitor)
        self.show_mini_hud = bool(show_mini_hud)
        self.dlc_adaptation = dlc_adaptation
        self.diablo_only = diablo_only
        self.triage_enabled = triage_enabled
        self.triage_sound = triage_sound
        self.debug_captures = debug_captures
        self.auto_save_failed_scans = auto_save_failed_scans
        self.debug_dir = debug_dir if debug_dir is not None else (get_runtime_root() / "debug-captures")
        self.active_character = (active_character or "Default").strip() or "Default"
        self.triage_full_card = triage_full_card
        self.event_alerts = event_alerts
        self.bridge_enabled = bridge_enabled
        self.bridge_port = bridge_port
        self.bridge_running = bridge_running
        self.scan_hotkey = scan_hotkey
        self.triage_hotkey = triage_hotkey
        self.skill_hotkey = skill_hotkey
        self.paragon_hotkey = paragon_hotkey
        self.next_skill_hotkey = next_skill_hotkey
        self.trade_hotkey = trade_hotkey
        self.session = session if session is not None else SessionTracker()
        self.game_mode = game_mode if game_mode in ("auto", "d4", "poe2") else "auto"
        self.effective_game = effective_game if effective_game in ("d4", "poe2") else "d4"
        self.poe2_builds_dir = poe2_builds_dir or get_poe2_builds_dir()
        if active_poe2_build is not None:
            self.active_poe2_build: Poe2BuildProfile | None = active_poe2_build
        else:
            p2_found = discover_poe2_builds(self.poe2_builds_dir)
            self.active_poe2_build = p2_found[0][1] if p2_found else None
        self.poe2_clipboard_watch = poe2_clipboard_watch
        self.poe2_league = poe2_league
        self.poe2_ledger = poe2_ledger if poe2_ledger is not None else Poe2GearLedger()
        self.poe2_character = (poe2_character or "Default").strip() or "Default"
        self.poe2_oauth_client_id = (poe2_oauth_client_id or "").strip()
        self.poe2_economy = poe2_economy if poe2_economy is not None else Poe2EconomyStore()
        self.poe2_log_watcher = poe2_log_watcher if poe2_log_watcher is not None else Poe2ClientLogWatcher()
        self.poe2_client_log_path = (poe2_client_log_path or "").strip()
        self.poe2_client_log_watch = bool(poe2_client_log_watch)
        self._last_stats_snapshot: CharacterStatsSnapshot | None = None

        self._cb_activate_build = on_activate_build
        self._cb_set_stage = on_set_stage
        self._cb_activate_poe2_build = on_activate_poe2_build
        self._cb_delete_build = on_delete_build
        self._cb_delete_poe2_build = on_delete_poe2_build
        self._cb_set_game_mode = on_set_game_mode
        self._cb_switch_effective_game = on_switch_effective_game
        self._cb_toggle_poe2_watch = on_toggle_poe2_watch
        self._cb_set_poe2_league = on_set_poe2_league
        self._cb_set_poe2_character = on_set_poe2_character
        self._cb_set_poe2_oauth_client_id = on_set_poe2_oauth_client_id
        self._cb_register_poe2_oauth_callback = on_register_poe2_oauth_callback
        self._cb_toggle_poe2_log_watch = on_toggle_poe2_log_watch
        self._cb_set_poe2_client_log_path = on_set_poe2_client_log_path
        self._cb_open_poe2_gems = on_open_poe2_gems
        self._cb_open_poe2_passives = on_open_poe2_passives
        self._cb_set_character = on_set_character
        self._cb_toggle_voh = on_toggle_voh
        self._cb_toggle_loh = on_toggle_loh
        self._cb_set_language = on_set_language
        self._cb_set_game_ocr_language = on_set_game_ocr_language
        self._cb_open_onboarding = on_open_onboarding
        self._cb_set_engine = on_set_engine
        self._cb_set_strictness = on_set_strictness
        self._cb_toggle_overlay_compact = on_toggle_overlay_compact
        self._cb_toggle_overlay_manual_dismiss = on_toggle_overlay_manual_dismiss
        self._cb_toggle_prefer_secondary_monitor = on_toggle_prefer_secondary_monitor
        self._cb_toggle_show_mini_hud = on_toggle_show_mini_hud
        self._cb_update_hotkeys = on_update_hotkeys
        self._cb_toggle_diablo_only = on_toggle_diablo_only
        self._cb_toggle_triage = on_toggle_triage
        self._cb_toggle_triage_full_card = on_toggle_triage_full_card
        self._cb_toggle_triage_sound = on_toggle_triage_sound
        self._cb_toggle_event_alerts = on_toggle_event_alerts
        self._cb_toggle_bridge = on_toggle_bridge
        self._cb_toggle_debug = on_toggle_debug
        self._cb_toggle_auto_save_failed = on_toggle_auto_save_failed
        self._cb_open_debug_dir = on_open_debug_dir
        self._cb_reset_gear = on_reset_gear
        self._cb_reset_codex = on_reset_codex
        self._cb_scan_stats_c = on_scan_stats_c
        self._cb_open_skills = on_open_skills
        self._cb_open_paragon = on_open_paragon
        self._cb_open_paragon_overlay = on_open_paragon_overlay
        self._cb_price_check_last = on_price_check_last
        self._cb_reset_session = on_reset_session

        self._entries: list[tuple[Path, BuildProfile]] = []
        self._selected_profile: BuildProfile | None = active_build
        self._last_warnings: dict[str, list[str]] = {}
        self._import_worker: _ImportWorker | None = None
        self._current_page = max(0, min(6, initial_page))

        self.setStyleSheet(DESKTOP_THEME_QSS)
        self.resize(1180, 720)
        self.setMinimumSize(980, 600)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)
        self._build_ui()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _build_ui(self) -> None:
        self._clear_layout(self._root)
        is_poe2 = self.effective_game == "poe2"
        tr_mode = self.lang == "tr"
        g_title = "Path of Exile 2" if is_poe2 else "Diablo IV"
        self.setWindowTitle(
            f"SanctumForge — {g_title} Kontrol Merkezi"
            if tr_mode
            else f"SanctumForge — {g_title} Control Center"
        )

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # --- Left Navigation Sidebar ---
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(226)
        sb_l = QVBoxLayout(sidebar)
        sb_l.setContentsMargins(0, 14, 0, 14)
        sb_l.setSpacing(2)

        brand = QLabel("  SANCTUMFORGE")
        brand.setStyleSheet("color: #ecc77d; font-size: 14px; font-weight: 800; letter-spacing: 1.2px; padding: 0 14px;")
        sb_l.addWidget(brand)
        ver_sub = QLabel(
            "  Diablo IV • Path of Exile 2"
        )
        ver_sub.setStyleSheet("color: #7c7267; font-size: 10.5px; padding: 0 14px 8px 14px;")
        sb_l.addWidget(ver_sub)

        # Segmented Game Mode Switcher right in the sidebar
        gsw_wrap = QWidget()
        gsw_l = QHBoxLayout(gsw_wrap)
        gsw_l.setContentsMargins(12, 2, 12, 10)
        gsw_l.setSpacing(6)
        b_d4 = QPushButton("Diablo IV")
        b_p2 = QPushButton("PoE 2")
        if not is_poe2:
            b_d4.setStyleSheet(
                "background-color: #3a1916; border: 1px solid #d93829; color: #ffdeda; font-weight: 700; padding: 5px 4px; font-size: 11.5px;"
            )
            b_p2.setStyleSheet("padding: 5px 4px; font-size: 11.5px; color: #9e9488;")
        else:
            b_d4.setStyleSheet("padding: 5px 4px; font-size: 11.5px; color: #9e9488;")
            b_p2.setStyleSheet(
                "background-color: #143627; border: 1px solid #3fb984; color: #dcffef; font-weight: 700; padding: 5px 4px; font-size: 11.5px;"
            )
        b_d4.clicked.connect(lambda: self._switch_effective_game("d4"))
        b_p2.clicked.connect(lambda: self._switch_effective_game("poe2"))
        gsw_l.addWidget(b_d4, 1)
        gsw_l.addWidget(b_p2, 1)
        sb_l.addWidget(gsw_wrap)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        if is_poe2:
            nav_labels = (
                [
                    "Genel Bakış && Kampanya",
                    "Buildler && PoB2 Aktarım",
                    "Craft, Filtre && Senkron",
                    "Power Tools (Ekonomi && Regex)",
                    "Direnç && Spirit Limit",
                    "Bosslar && Sözlük",
                    "Ayarlar",
                ]
                if tr_mode
                else [
                    "Overview && Campaign",
                    "Builds && PoB2 Importer",
                    "Crafting, Filter && Sync",
                    "Power Tools (Economy && Regex)",
                    "Survival Caps && Spirit",
                    "Bosses && Glossary",
                    "Settings",
                ]
            )
        else:
            nav_labels = (
                [
                    "Build && Ekipman",
                    "Yetenek && Paragon",
                    "Ayarlar",
                ]
                if tr_mode
                else [
                    "Build && Gear",
                    "Skills && Paragon",
                    "Settings",
                ]
            )

        if self._current_page >= len(nav_labels):
            self._current_page = 0

        self._nav_buttons: list[QPushButton] = []
        for idx, lbl_txt in enumerate(nav_labels):
            btn = QPushButton(lbl_txt)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setChecked(idx == self._current_page)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self._nav_group.addButton(btn, idx)
            self._nav_buttons.append(btn)
            sb_l.addWidget(btn)

        sb_l.addStretch(1)

        # Quick-launch In-Game Panels inside Sidebar Footer
        panel_box = QVBoxLayout()
        panel_box.setContentsMargins(12, 8, 12, 0)
        panel_box.setSpacing(6)

        if is_poe2:
            if self._cb_open_poe2_gems is not None:
                b_g = QPushButton(
                    f"Yetenek Taşları ({self.skill_hotkey})"
                    if tr_mode
                    else f"Skill Gems & Spirit ({self.skill_hotkey})".replace("&", "&&")
                )
                b_g.clicked.connect(self._cb_open_poe2_gems)
                panel_box.addWidget(b_g)
            if self._cb_open_poe2_passives is not None:
                b_pa = QPushButton(
                    f"Pasifler & Atlas ({self.paragon_hotkey})".replace("&", "&&")
                    if tr_mode
                    else f"Passives & Atlas ({self.paragon_hotkey})".replace("&", "&&")
                )
                b_pa.clicked.connect(self._cb_open_poe2_passives)
                panel_box.addWidget(b_pa)
            p2_tip = QLabel(
                "PoE 2: Eşyada Ctrl+C / Ctrl+Alt+C bas → Anında değerlendir!"
                if tr_mode
                else "PoE 2: Press Ctrl+C / Ctrl+Alt+C on any item for instant eval!"
            )
            p2_tip.setWordWrap(True)
            p2_tip.setStyleSheet(
                "background: #12211a; border: 1px solid #285c43; border-radius: 6px; "
                "color: #7ee3b5; font-size: 10.5px; padding: 7px 8px;"
            )
            panel_box.addWidget(p2_tip)
        else:
            if self._cb_open_skills is not None:
                b_sk = QPushButton(tr("btn_open_skills", self.lang))
                b_sk.clicked.connect(self._cb_open_skills)
                panel_box.addWidget(b_sk)
            if self._cb_open_paragon is not None:
                b_pg = QPushButton(tr("btn_open_paragon", self.lang))
                b_pg.clicked.connect(self._cb_open_paragon)
                panel_box.addWidget(b_pg)
            if self._cb_open_paragon_overlay is not None:
                b_pgo = QPushButton(
                    "🎯 Oyun Üstü Paragon" if tr_mode else "🎯 In-Game Paragon"
                )
                b_pgo.setObjectName("primaryBtn")
                b_pgo.clicked.connect(self._cb_open_paragon_overlay)
                panel_box.addWidget(b_pgo)

            ev = fetch_world_event_status(allow_network=False)
            ev_lbl = QLabel(ev.format_short(lang=self.lang))
            ev_lbl.setWordWrap(True)
            ev_lbl.setStyleSheet(
                "background: #171412; border: 1px solid #2b241e; border-radius: 6px; "
                "color: #cfa254; font-size: 10.5px; padding: 7px 8px;"
            )
            panel_box.addWidget(ev_lbl)
        sb_l.addLayout(panel_box)

        body.addWidget(sidebar)

        # --- Right Workspace (Top Status Strip + Stacked Pages) ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topBar")
        topbar.setFixedHeight(50)
        tb_l = QHBoxLayout(topbar)
        tb_l.setContentsMargins(14, 0, 14, 0)
        tb_l.setSpacing(7)

        if is_poe2:
            pb = self.active_poe2_build
            bname = pb.name if pb else ("PoE 2 Build seçilmedi" if tr_mode else "No PoE 2 build")
            bcls = f" ({pb.class_name} / {pb.ascendancy})" if (pb and pb.ascendancy) else (f" ({pb.class_name})" if pb else "")
            b_lbl = QLabel(f"<b>{html.escape(bname)}</b><span style='color:#9e9488;'>{html.escape(bcls)}</span>")
            b_lbl.setStyleSheet("font-size: 13.5px; color: #f5ecde;")
            tb_l.addWidget(b_lbl)
            tb_l.addStretch(1)
            if pb:
                sp_pill = QLabel(f"Spirit {pb.total_spirit_used}/{pb.target_spirit}")
                sp_pill.setObjectName("pillGold")
                tb_l.addWidget(sp_pill)
            mode_pill = QLabel("Path of Exile 2")
            mode_pill.setObjectName("pillGreen")
            tb_l.addWidget(mode_pill)
        else:
            bname = self.active_build.name if self.active_build else ("Build seçilmedi" if tr_mode else "No active build")
            bcls = f" ({self.active_build.class_name})" if self.active_build else ""
            b_lbl = QLabel(f"<b>{html.escape(bname)}</b><span style='color:#9e9488;'>{html.escape(bcls)}</span>")
            b_lbl.setStyleSheet("font-size: 13.5px; color: #f5ecde;")
            tb_l.addWidget(b_lbl)

            if self.active_build and self.active_build.stages:
                st_lbl = QLabel(tr("stage_selector_lbl", self.lang))
                st_lbl.setStyleSheet("color: #9e9488; font-size: 11px;")
                tb_l.addWidget(st_lbl)

                self._stage_cb = QComboBox()
                self._stage_cb.setFixedWidth(155)
                self._stage_cb.addItem(tr("tray_stage_default", self.lang), "")
                sel_st_idx = 0
                for idx_s, (sid, st_cfg) in enumerate(self.active_build.stages.items(), start=1):
                    self._stage_cb.addItem(st_cfg.label, sid)
                    if self.active_build.active_stage == sid:
                        sel_st_idx = idx_s
                self._stage_cb.setCurrentIndex(sel_st_idx)
                self._stage_cb.currentIndexChanged.connect(self._on_stage_combo_changed)
                tb_l.addWidget(self._stage_cb)
            elif self.active_build and self.active_build.stage_label:
                st_pill = QLabel(self.active_build.stage_label)
                st_pill.setObjectName("pillGreen")
                tb_l.addWidget(st_pill)

            tb_l.addStretch(1)

            # Loot Strictness selector right in the top bar for 1-click tuning
            str_lbl = QLabel("Katılık:" if tr_mode else "Filter:")
            str_lbl.setStyleSheet("color: #9e9488; font-size: 11px;")
            tb_l.addWidget(str_lbl)

            self._strictness_cb = QComboBox()
            self._strictness_cb.setFixedWidth(96)
            strict_items = (
                [("Rahat", "relaxed"), ("Dengeli", "balanced"), ("Sıkı", "strict")]
                if tr_mode
                else [("Relaxed", "relaxed"), ("Balanced", "balanced"), ("Strict", "strict")]
            )
            sel_str_idx = 1
            for s_i, (s_lbl, s_key) in enumerate(strict_items):
                self._strictness_cb.addItem(s_lbl, s_key)
                if s_key == self.loot_strictness:
                    sel_str_idx = s_i
            self._strictness_cb.setCurrentIndex(sel_str_idx)
            self._strictness_cb.setToolTip(
                "Eşya değerlendirme esnekliği: Rahat (leveling/esnek) • Dengeli (önerilen) • Sıkı (endgame BiS)"
                if tr_mode
                else "Loot strictness: Relaxed (leveling/flexible) • Balanced (recommended) • Strict (endgame BiS)"
            )
            self._strictness_cb.currentIndexChanged.connect(
                lambda _i: self._on_strictness_pick(str(self._strictness_cb.currentData() or "balanced"))
            )
            tb_l.addWidget(self._strictness_cb)

            # Character profile switcher (multi-character GearLedger isolation)
            char_cb = QComboBox()
            chars = list(self.ledger.list_characters())
            if self.active_character not in chars:
                chars.append(self.active_character)
            for ch in chars:
                char_cb.addItem(ch, ch)
            char_cb.setCurrentText(self.active_character)
            char_cb.setFixedWidth(92)
            char_cb.setToolTip(tr("char_profile_lbl", self.lang))
            char_cb.currentTextChanged.connect(self._switch_character)
            tb_l.addWidget(char_cb)

            new_ch_btn = QPushButton("+")
            new_ch_btn.setToolTip(tr("btn_new_char", self.lang))
            new_ch_btn.setFixedWidth(30)
            new_ch_btn.setStyleSheet("padding: 4px 0px; font-weight: 800; font-size: 14px;")
            new_ch_btn.clicked.connect(self._create_character)
            tb_l.addWidget(new_ch_btn)

            # Crisp DLC Compatibility Badge (Base-Game / Adapted / DLC Blocked)
            adapt_info = self._effective_dlc_adaptation()
            badge_txt = adapt_info.badge_text if adapt_info is not None else self.dlc_config.label(self.lang)
            dlc_pill = QLabel(badge_txt)
            if adapt_info is not None and adapt_info.badge_kind in ("native_base", "dlc_owned"):
                dlc_pill.setObjectName("pillGreen")
            elif adapt_info is not None and adapt_info.badge_kind == "skill_blocked":
                dlc_pill.setStyleSheet(
                    "background: #421a16; border: 1px solid #c0392b; border-radius: 10px; "
                    "color: #ffb8b0; font-size: 10.5px; font-weight: 700; padding: 3px 9px;"
                )
            else:
                dlc_pill.setObjectName("pillGold")
            if adapt_info is not None and adapt_info.changes:
                dlc_pill.setToolTip("\n".join(f"• {c}" for c in adapt_info.changes))
            tb_l.addWidget(dlc_pill)

        # Re-open Interactive Tutorial / Onboarding Wizard anytime (D4 & PoE 2)
        self._tutorial_btn = QPushButton("? Eğitim" if tr_mode else "? Tutorial")
        self._tutorial_btn.setToolTip(
            "Etkileşimli başlangıç sihirbazını tekrar aç (D4 / PoE 2)"
            if tr_mode
            else "Reopen the interactive onboarding tutorial (D4 / PoE 2)"
        )
        self._tutorial_btn.setFixedWidth(82)
        self._tutorial_btn.clicked.connect(self._on_open_onboarding_click)
        tb_l.addWidget(self._tutorial_btn)

        # Instant TR / EN Switch Pill right in top bar
        lang_btn = QPushButton("TR" if self.lang == "en" else "EN")
        lang_btn.setToolTip("Dili değiştir / Switch Language (TR / EN)")
        lang_btn.setFixedWidth(44)
        lang_btn.clicked.connect(lambda: self._switch_language("tr" if self.lang == "en" else "en"))
        tb_l.addWidget(lang_btn)

        right_col.addWidget(topbar)

        self._stack = QStackedWidget()
        if is_poe2:
            self._stack.addWidget(build_poe2_overview_page(self))
            self._stack.addWidget(build_poe2_builds_page(self))
            self._stack.addWidget(build_poe2_crafting_page(self))
            self._stack.addWidget(build_poe2_power_tools_page(self))
            self._stack.addWidget(build_poe2_survival_page(self))
            self._stack.addWidget(build_poe2_guides_page(self))
            self._stack.addWidget(build_poe2_settings_page(self))
        else:
            self._stack.addWidget(self._page_d4_build_and_gear())
            self._stack.addWidget(self._page_d4_skills_and_paragon())
            self._stack.addWidget(self._page_d4_settings_and_tools())
        self._current_page = max(0, min(self._stack.count() - 1, self._current_page))
        self._stack.setCurrentIndex(self._current_page)
        right_col.addWidget(self._stack, 1)

        body.addLayout(right_col, 1)
        self._root.addLayout(body, 1)

    def _switch_effective_game(self, game: str) -> None:
        if game not in ("d4", "poe2"):
            return
        self.effective_game = game
        if self.game_mode == "auto":
            if self._cb_switch_effective_game is not None:
                self._cb_switch_effective_game(game)
        else:
            self.game_mode = game
            if self._cb_set_game_mode is not None:
                self._cb_set_game_mode(game)
        self._build_ui()

    def _switch_game_mode(self, mode: str) -> None:
        if mode not in ("auto", "d4", "poe2"):
            return
        self.game_mode = mode
        if mode in ("d4", "poe2"):
            self.effective_game = mode
        if self._cb_set_game_mode is not None:
            self._cb_set_game_mode(mode)
        self._build_ui()

    def _effective_dlc_adaptation(self) -> DlcBuildAdaptation | None:
        if self.dlc_adaptation is not None and self.dlc_adaptation.dlc_config == self.dlc_config:
            return self.dlc_adaptation
        if self.active_build is None:
            return None
        _adapted, info = adapt_build_for_dlc(self.active_build, self.dlc_config, lang=self.lang)
        return info

    def _on_strictness_pick(self, mode: str) -> None:
        clean = mode if mode in ("relaxed", "balanced", "strict") else "balanced"
        if clean == self.loot_strictness:
            return
        self.loot_strictness = clean
        if self._cb_set_strictness is not None:
            self._cb_set_strictness(clean)
        # Keep top bar and settings combo synchronized without tearing down dialog mid-signal
        if hasattr(self, "_strictness_cb"):
            idx = self._strictness_cb.findData(clean)
            if idx >= 0 and self._strictness_cb.currentIndex() != idx:
                self._strictness_cb.blockSignals(True)
                self._strictness_cb.setCurrentIndex(idx)
                self._strictness_cb.blockSignals(False)
        if hasattr(self, "_settings_strictness_cb"):
            idx = self._settings_strictness_cb.findData(clean)
            if idx >= 0 and self._settings_strictness_cb.currentIndex() != idx:
                self._settings_strictness_cb.blockSignals(True)
                self._settings_strictness_cb.setCurrentIndex(idx)
                self._settings_strictness_cb.blockSignals(False)

    def _switch_page(self, idx: int) -> None:
        if self._stack.count() == 0:
            return
        safe_idx = max(0, min(self._stack.count() - 1, idx))
        self._current_page = safe_idx
        self._stack.setCurrentIndex(safe_idx)
        if 0 <= safe_idx < len(self._nav_buttons):
            self._nav_buttons[safe_idx].setChecked(True)

    def _switch_character(self, name: str) -> None:
        clean = (name or "Default").strip() or "Default"
        if clean == self.active_character:
            return
        self.active_character = clean
        if self._cb_set_character is not None:
            self._cb_set_character(clean)
        self._build_ui()

    def _on_stage_combo_changed(self, idx: int) -> None:
        if not hasattr(self, "_stage_cb") or self.active_build is None:
            return
        sid_raw = self._stage_cb.itemData(idx)
        stage_id = str(sid_raw).strip() if sid_raw else None
        if stage_id == self.active_build.active_stage:
            return
        if self._cb_set_stage is not None:
            self._cb_set_stage(stage_id)
        if stage_id and stage_id in self.active_build.stages:
            self.active_build = self.active_build.with_stage(stage_id)
        else:
            # Reload base build without stage overrides when switching back to Default
            for _p, prof in self._entries:
                if prof.id == self.active_build.id:
                    self.active_build = prof
                    break
            else:
                self.active_build.active_stage = None
        self._build_ui()

    def _create_character(self) -> None:
        title = "Yeni Karakter Profili" if self.lang == "tr" else "New Character Profile"
        prompt = (
            "Karakter adı gir (örn: Sezon Rogue, HC Barb):"
            if self.lang == "tr"
            else "Enter character profile name (e.g. Season Rogue, HC Barb):"
        )
        name, ok = QInputDialog.getText(self, title, prompt)
        if ok and name.strip():
            self._switch_character(name.strip())

    def _switch_language(self, new_lang: str) -> None:
        if new_lang == self.lang:
            return
        self.lang = new_lang
        if self._cb_set_language is not None:
            self._cb_set_language(new_lang)
        self._build_ui()

    def _toggle_voh_local(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=checked, lord_of_hatred=self.dlc_config.lord_of_hatred)
        self.dlc_adaptation = None
        if self._cb_toggle_voh is not None:
            self._cb_toggle_voh(checked)
        self._build_ui()

    def _toggle_loh_local(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=self.dlc_config.vessel_of_hatred, lord_of_hatred=checked)
        self.dlc_adaptation = None
        if self._cb_toggle_loh is not None:
            self._cb_toggle_loh(checked)
        self._build_ui()

    # =========================================================================
    # STREAMLINED 3-TAB D4 WORKSPACE WRAPPERS
    # =========================================================================
    def _page_d4_build_and_gear(self) -> QWidget:
        """D4 Tab 0: Clean 2-subtab hub uniting Gear Audit + Build Importer/List."""
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(16, 12, 16, 14)
        vl.setSpacing(8)

        tabs = QTabWidget()
        tabs.addTab(
            self._page_overview(),
            "Ekipman & Özet" if self.lang == "tr" else "Gear & Summary",
        )
        tabs.addTab(
            self._page_builds(),
            "Buildler & Aktarım" if self.lang == "tr" else "Builds & Importer",
        )
        self._d4_build_tabs = tabs
        vl.addWidget(tabs, 1)
        return page

    def _page_d4_skills_and_paragon(self) -> QWidget:
        """D4 Tab 1: Dedicated Skill Tree, Specialization & Paragon Board launchpad."""
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(14)
        tr_mode = self.lang == "tr"

        title = QLabel("Yetenek Ağacı & Paragon" if tr_mode else "Skill Tree & Paragon")
        title.setObjectName("pageTitle")
        vl.addWidget(title)

        # Action Launch Cards Row
        act_row = QHBoxLayout()
        act_row.setSpacing(12)

        # Card A: Skill Tree Helper (F4)
        c_sk = QFrame()
        c_sk.setObjectName("card")
        c_sk_l = QVBoxLayout(c_sk)
        c_sk_l.setContentsMargins(16, 14, 16, 14)
        c_sk_l.setSpacing(8)
        sk_h = QLabel("Yetenek Ağacı Yardımcısı (F4)" if tr_mode else "Skill Tree Helper (F4)")
        sk_h.setObjectName("sectionTitle")
        c_sk_l.addWidget(sk_h)

        sk_count = 0
        bar_preview = "—"
        if self.active_build and self.active_build.skills:
            sk_count = len(self.active_build.skills.allocations)
            if self.active_build.skills.skill_bar:
                bar_preview = " • ".join(self.active_build.skills.skill_bar[:6])
        sk_desc = QLabel(
            f"<b>Aktif Bar:</b> {html.escape(bar_preview)}<br>"
            f"<span style='color:#9e9488;'>{sk_count} yetenek adımı • F6 ile Alt-Tab yapmadan +1 puan işaretle</span>"
            if tr_mode
            else f"<b>Skill Bar:</b> {html.escape(bar_preview)}<br>"
            f"<span style='color:#9e9488;'>{sk_count} skill steps • Press F6 in-game to mark +1 point without Alt-Tab</span>"
        )
        sk_desc.setWordWrap(True)
        c_sk_l.addWidget(sk_desc)
        btn_sk = QPushButton(tr("btn_open_skills", self.lang))
        btn_sk.setObjectName("primaryBtn")
        if self._cb_open_skills is not None:
            btn_sk.clicked.connect(self._cb_open_skills)
        else:
            btn_sk.setEnabled(False)
        c_sk_l.addWidget(btn_sk)
        act_row.addWidget(c_sk, 1)

        # Card B: Paragon Panel (F5) + Transparent In-Game Overlay
        c_pg = QFrame()
        c_pg.setObjectName("card")
        c_pg_l = QVBoxLayout(c_pg)
        c_pg_l.setContentsMargins(16, 14, 16, 14)
        c_pg_l.setSpacing(8)
        pg_h = QLabel("Paragon Tahtası & Oyun Üstü Çizim (F5)" if tr_mode else "Paragon Board & In-Game Overlay (F5)")
        pg_h.setObjectName("sectionTitle")
        c_pg_l.addWidget(pg_h)

        board_cnt = len(self.active_build.paragon.boards) if (self.active_build and self.active_build.paragon) else 0
        glyphs_txt = (
            " → ".join(self.active_build.paragon.glyph_priority[:5])
            if (self.active_build and self.active_build.paragon and self.active_build.paragon.glyph_priority)
            else "—"
        )
        pg_desc = QLabel(
            f"<b>{board_cnt} Paragon Tahtası</b> • <b>Glyph Sırası:</b> {html.escape(glyphs_txt)}<br>"
            f"<span style='color:#9e9488;'>Şeffaf oyun üstü overlay ile doğrudan oyundaki Paragon tahtasının üzerine rota çizer.</span>"
            if tr_mode
            else f"<b>{board_cnt} Paragon Boards</b> • <b>Glyph Priority:</b> {html.escape(glyphs_txt)}<br>"
            f"<span style='color:#9e9488;'>Draw the click-through waypoint path directly on top of your in-game Paragon board.</span>"
        )
        pg_desc.setWordWrap(True)
        c_pg_l.addWidget(pg_desc)

        pg_btns = QHBoxLayout()
        pg_btns.setSpacing(8)
        btn_pg = QPushButton(tr("btn_open_paragon", self.lang))
        if self._cb_open_paragon is not None:
            btn_pg.clicked.connect(self._cb_open_paragon)
        else:
            btn_pg.setEnabled(False)
        pg_btns.addWidget(btn_pg)

        btn_pgo = QPushButton(
            "🎯 Oyun Üstü Şeffaf Overlay" if tr_mode else "🎯 In-Game Transparent Overlay"
        )
        btn_pgo.setObjectName("primaryBtn")
        if self._cb_open_paragon_overlay is not None:
            btn_pgo.clicked.connect(self._cb_open_paragon_overlay)
        else:
            btn_pgo.setEnabled(False)
        pg_btns.addWidget(btn_pgo)
        c_pg_l.addLayout(pg_btns)
        act_row.addWidget(c_pg, 1)

        vl.addLayout(act_row)

        # Build Summary Details (Specialization + Skill Combo + Paragon Boards Table)
        if self.active_build is not None:
            combo_rec = recommend_skill_combo(self.active_build, lang=self.lang)
            if combo_rec is not None and combo_rec.combo_steps:
                c_cb = QFrame()
                c_cb.setObjectName("card")
                c_cb_l = QVBoxLayout(c_cb)
                c_cb_l.setContentsMargins(16, 12, 16, 12)
                c_cb_l.setSpacing(6)
                cb_h = QLabel(tr("combo_preview_hdr", self.lang))
                cb_h.setObjectName("sectionTitle")
                c_cb_l.addWidget(cb_h)
                chain = "  ➜  ".join(
                    (f"[{s.keybind}] " if s.keybind else "") + s.skill for s in combo_rec.combo_steps
                )
                chain_lbl = QLabel(f"<b style='color:#ecc77d; font-size:13px;'>{html.escape(chain)}</b>")
                chain_lbl.setWordWrap(True)
                c_cb_l.addWidget(chain_lbl)
                if combo_rec.synergy_tip:
                    tip_l = QLabel(combo_rec.synergy_tip)
                    tip_l.setWordWrap(True)
                    tip_l.setStyleSheet("color: #c7d9ce; font-size: 11.5px;")
                    c_cb_l.addWidget(tip_l)
                vl.addWidget(c_cb)

            if self.active_build.paragon and self.active_build.paragon.boards:
                c_b = QFrame()
                c_b.setObjectName("card")
                c_b_l = QVBoxLayout(c_b)
                c_b_l.setContentsMargins(16, 12, 16, 12)
                c_b_l.setSpacing(8)
                bh = QLabel("Paragon Tahtaları Özeti" if tr_mode else "Paragon Boards Summary")
                bh.setObjectName("sectionTitle")
                c_b_l.addWidget(bh)

                boards = self.active_build.paragon.boards
                tbl = QTableWidget(len(boards), 4)
                tbl.setHorizontalHeaderLabels(
                    ["#", "Tahta" if tr_mode else "Board", "Glyph", "Döndürme / Düğüm" if tr_mode else "Rotation / Nodes"]
                )
                tbl.verticalHeader().setVisible(False)
                tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
                tbl.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
                tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
                tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
                tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
                tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
                tbl.setMinimumHeight(min(260, 42 + len(boards) * 34))
                for idx_b, brd in enumerate(boards):
                    tbl.setItem(idx_b, 0, QTableWidgetItem(str(brd.index)))
                    tbl.setItem(idx_b, 1, QTableWidgetItem(brd.name))
                    tbl.setItem(idx_b, 2, QTableWidgetItem(brd.glyph or "—"))
                    n_pts = len(brd.allocated_indices)
                    tbl.setItem(idx_b, 3, QTableWidgetItem(f"{brd.rotation}° • {n_pts} pts"))
                c_b_l.addWidget(tbl)
                vl.addWidget(c_b)

        vl.addStretch(1)
        return _scroll_page(inner)

    def _page_d4_settings_and_tools(self) -> QWidget:
        """D4 Tab 2: Clean Settings + secondary 'Extra Tools' sub-tab (zero clutter on main nav!)."""
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(16, 12, 16, 14)
        vl.setSpacing(8)
        tr_mode = self.lang == "tr"

        tabs = QTabWidget()
        tabs.addTab(self._page_settings(), "Genel Ayarlar" if tr_mode else "General Settings")

        # Secondary Tools container (Character Caps, Boss Mats, Town Checklist, DLC Matrix, Guides)
        tools_wrap = QWidget()
        tw_l = QVBoxLayout(tools_wrap)
        tw_l.setContentsMargins(6, 6, 6, 6)
        sub_tabs = QTabWidget()
        sub_tabs.addTab(
            self._page_town_caps(),
            "Karakter Sınırları & Şehir" if tr_mode else "Character Caps & Town",
        )
        sub_tabs.addTab(
            self._page_guides(),
            "Boss Hesaplayıcı & Rehber" if tr_mode else "Boss Calc & Guides",
        )
        sub_tabs.addTab(
            self._page_dlc(),
            "DLC Alternatif Matrisi" if tr_mode else "DLC Alternatives Matrix",
        )
        tw_l.addWidget(sub_tabs, 1)
        tabs.addTab(tools_wrap, "Ek Araçlar (Caps / Boss / DLC)" if tr_mode else "Extra Tools (Caps / Boss / DLC)")
        vl.addWidget(tabs, 1)
        return page

    # =========================================================================
    # PAGE 0: OVERVIEW & CHARACTER AUDIT
    # =========================================================================
    def _page_overview(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(14)

        hdr_row = QHBoxLayout()
        t = QLabel(tr("nav_overview", self.lang))
        t.setObjectName("pageTitle")
        hdr_row.addWidget(t, 1)
        ref_btn = QPushButton(tr("btn_refresh", self.lang))
        ref_btn.clicked.connect(self._build_ui)
        hdr_row.addWidget(ref_btn)
        vl.addLayout(hdr_row)

        if self.active_build is None:
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            el.setContentsMargins(18, 18, 18, 18)
            el.addWidget(
                QLabel(
                    "Aktif build seçilmedi. Soldaki 'Buildler & Aktarım' ekranından bir build seç veya aktar."
                    if self.lang == "tr"
                    else "No active build selected. Open 'Builds & Importer' on the left to choose or import a build."
                )
            )
            vl.addWidget(empty)
            vl.addStretch(1)
            return _scroll_page(inner)

        report = audit_character(
            self.active_build,
            self.ledger,
            dlc_config=self.dlc_config,
            lang=self.lang,
            character=self.active_character,
        )

        # Automatic No-DLC Base-Game Adaptation Summary Banner (only when adapted or skill-blocked)
        adapt_info = self._effective_dlc_adaptation()
        if adapt_info is not None and (adapt_info.changes or adapt_info.blocked_items):
            a_card = QFrame()
            a_card.setObjectName("card")
            if adapt_info.badge_kind == "skill_blocked":
                a_card.setStyleSheet("QFrame#card { background-color: #2c1715; border: 1px solid #c0392b; border-radius: 8px; }")
                a_col = "#ffb8b0"
            else:
                a_card.setStyleSheet("QFrame#card { background-color: #1f1b13; border: 1px solid #8a6d3b; border-radius: 8px; }")
                a_col = "#f5d08a"
            a_l = QVBoxLayout(a_card)
            a_l.setContentsMargins(14, 10, 14, 10)
            a_l.setSpacing(4)
            ah = QLabel(f"<b style='color:{a_col}; font-size:12.5px;'>{html.escape(adapt_info.badge_text)}</b>")
            a_l.addWidget(ah)
            bullets = "<br>".join(f"&bull; {html.escape(c)}" for c in adapt_info.changes[:5])
            ab = QLabel(bullets)
            ab.setWordWrap(True)
            ab.setStyleSheet("color: #dfd6c8; font-size: 11px;")
            a_l.addWidget(ab)
            vl.addWidget(a_card)

        # KPI Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        obol_lbl = slot_label(report.best_obol_slot, self.lang) if report.best_obol_slot else "—"
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_scanned", self.lang),
                f"{report.scanned_slots} / {report.total_slots}",
                "F2 ile ekipmanını tara" if self.lang == "tr" else "Hover equipped gear + F2",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_obol_slot", self.lang),
                obol_lbl,
                report.best_obol_reason[:70] + ("..." if len(report.best_obol_reason) > 70 else ""),
                value_color="#ecc77d",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_farm_targets", self.lang),
                str(len(report.farm_targets)),
                "Unique / Aspect hedefi" if self.lang == "tr" else "Uniques & Aspects to hunt",
                value_color="#7cc4f5",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_craft_tasks", self.lang),
                str(len(report.crafting_alerts)),
                "Tamamlanacak craft adımı" if self.lang == "tr" else "Unfinished craft steps",
                value_color="#5fe39d" if not report.crafting_alerts else "#f5c26b",
            )
        )
        vl.addLayout(kpi_row)

        # Two-column section: Slot Health Table + Farm & Crafting Cards
        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Left: Gear Health Table
        tbl_card = QFrame()
        tbl_card.setObjectName("card")
        tl = QVBoxLayout(tbl_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        sh = QLabel(tr("sec_slot_health", self.lang))
        sh.setObjectName("sectionTitle")
        tl.addWidget(sh)

        tbl = QTableWidget(len(report.slot_entries), 3)
        tbl.setHorizontalHeaderLabels(
            ["Slot", "Durum" if self.lang == "tr" else "Status", "Üstündeki Eşya / Özet" if self.lang == "tr" else "Equipped Item / Summary"]
        )
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tbl.setMinimumHeight(310)

        health_tr = {
            "STRONG": ("GÜÇLÜ", "#5fe39d"),
            "NEEDS_WORK": ("GELİŞTİR", "#f5c26b"),
            "WEAK": ("ZAYIF", "#f28b82"),
            "NOT_SCANNED": ("TARANMADI", "#7c7267"),
        }
        health_en = {
            "STRONG": ("STRONG", "#5fe39d"),
            "NEEDS_WORK": ("NEEDS WORK", "#f5c26b"),
            "WEAK": ("WEAK", "#f28b82"),
            "NOT_SCANNED": ("NOT SCANNED", "#7c7267"),
        }
        hmap = health_tr if self.lang == "tr" else health_en

        for r, entry in enumerate(report.slot_entries):
            tbl.setItem(r, 0, QTableWidgetItem(slot_label(entry.slot, self.lang)))
            htxt, hcol = hmap.get(entry.health, (entry.health, "#a89e92"))
            hi = QTableWidgetItem(htxt)
            hi.setForeground(QColor(hcol))
            tbl.setItem(r, 1, hi)
            desc = f"{entry.equipped_name} — {entry.summary}" if entry.equipped_name else entry.summary
            tbl.setItem(r, 2, QTableWidgetItem(desc))
        tl.addWidget(tbl)
        cols.addWidget(tbl_card, 3)

        # Right: Farm Targets & Pending Crafts
        right_stack = QVBoxLayout()
        right_stack.setSpacing(12)

        farm_card = QFrame()
        farm_card.setObjectName("card")
        fl = QVBoxLayout(farm_card)
        fl.setContentsMargins(14, 12, 14, 12)
        fl.setSpacing(6)
        fh = QLabel(tr("sec_farm_targets", self.lang))
        fh.setObjectName("sectionTitle")
        fl.addWidget(fh)
        if report.farm_targets:
            for ft in report.farm_targets[:7]:
                lbl = QLabel(
                    f"<b style='color:#ecc77d;'>[{slot_label(ft.slot, self.lang)}] {html.escape(ft.name)}</b><br>"
                    f"<span style='color:#a89e92; font-size:11px;'>{html.escape(ft.source)}</span>"
                )
                lbl.setWordWrap(True)
                fl.addWidget(lbl)
        else:
            fl.addWidget(
                QLabel(
                    "Tüm ana hedefler tamamlandı!" if self.lang == "tr" else "All key slot targets covered!"
                )
            )
        fl.addStretch(1)
        right_stack.addWidget(farm_card, 1)

        if report.crafting_alerts:
            cr_card = QFrame()
            cr_card.setObjectName("warnCard")
            cl = QVBoxLayout(cr_card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(5)
            ch = QLabel(tr("sec_craft_alerts", self.lang))
            ch.setStyleSheet("color: #f5c26b; font-weight: 700; font-size: 12.5px;")
            cl.addWidget(ch)
            for al in report.crafting_alerts[:5]:
                al_l = QLabel(f"• {al}")
                al_l.setWordWrap(True)
                al_l.setStyleSheet("color: #f0e4d2; font-size: 11px;")
                cl.addWidget(al_l)
            right_stack.addWidget(cr_card)

        cols.addLayout(right_stack, 2)
        vl.addLayout(cols)

        # Live Session Farm & Loot Stats Dashboard
        vl.addWidget(self._build_session_stats_card())

        # Level 1 -> 60 -> Torment 4 Progression Roadmap Card
        ms_card = QFrame()
        ms_card.setObjectName("card")
        msl = QVBoxLayout(ms_card)
        msl.setContentsMargins(14, 12, 14, 12)
        msl.setSpacing(8)

        done_ms = self.progress.get_milestones_done()
        ms_hdr_row = QHBoxLayout()
        msh = QLabel(tr("sec_milestones", self.lang))
        msh.setObjectName("sectionTitle")
        ms_hdr_row.addWidget(msh)
        ms_hdr_row.addStretch(1)
        ms_badge = QLabel(f"{len(done_ms)} / {len(PROGRESSION_MILESTONES)}")
        ms_badge.setObjectName("pillGreen" if len(done_ms) >= len(PROGRESSION_MILESTONES) else "pillGold")
        ms_hdr_row.addWidget(ms_badge)
        msl.addLayout(ms_hdr_row)

        ms_grid = QGridLayout()
        ms_grid.setSpacing(8)
        next_found = False
        for idx, m in enumerate(PROGRESSION_MILESTONES):
            is_done = m.id in done_ms
            is_next = not is_done and not next_found
            if is_next:
                next_found = True
            item_box = QFrame()
            item_box.setObjectName("okCard" if is_done else ("accentCard" if is_next else "kpiCard"))
            ibl = QVBoxLayout(item_box)
            ibl.setContentsMargins(10, 8, 10, 8)
            ibl.setSpacing(4)

            top_r = QHBoxLayout()
            top_r.setContentsMargins(0, 0, 0, 0)
            top_r.setSpacing(8)
            cb = QCheckBox("")
            cb.setChecked(is_done)
            cb.setFixedWidth(22)
            cb.toggled.connect(lambda st, mid=m.id: self._toggle_milestone(mid, st))
            top_r.addWidget(cb, alignment=Qt.AlignmentFlag.AlignTop)

            title_lbl = QLabel(
                f"<span style='color:#cfa254; font-weight:700;'>[{html.escape(m.stage_tag)}]</span> "
                f"<b style='color:#f5ecde;'>{html.escape(m.title(self.lang))}</b>"
            )
            title_lbl.setWordWrap(True)
            title_lbl.setStyleSheet("font-size: 11.5px;")
            top_r.addWidget(title_lbl, 1)
            ibl.addLayout(top_r)

            tip = QLabel(m.action(self.lang))
            tip.setWordWrap(True)
            tip.setStyleSheet("color: #a89e92; font-size: 10.5px; margin-left: 30px;")
            ibl.addWidget(tip)
            ms_grid.addWidget(item_box, idx // 2, idx % 2)
        ms_grid.setColumnStretch(0, 1)
        ms_grid.setColumnStretch(1, 1)
        msl.addLayout(ms_grid)
        vl.addWidget(ms_card)

        return _scroll_page(inner)

    def _toggle_milestone(self, mid: str, done: bool) -> None:
        self.progress.set_milestone_done(mid, done)
        self._build_ui()

    def _build_session_stats_card(self) -> QFrame:
        """Compact live Session Farm & Loot Stats card (shared across Diablo IV & PoE 2 Overview)."""
        card = QFrame()
        card.setObjectName("card")
        sl = QVBoxLayout(card)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(8)

        is_tr = self.lang == "tr"
        sess = self.session
        g_stats = sess.summary_for_game(self.effective_game)
        g_drops = sess.notable_drops_for_game(self.effective_game)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        sh = QLabel(tr("session_stats_hdr", self.lang))
        sh.setObjectName("sectionTitle")
        hdr.addWidget(sh, 1)

        if self._cb_price_check_last is not None:
            btn_pc = QPushButton(tr("btn_price_check_last", self.lang))
            btn_pc.clicked.connect(self._cb_price_check_last)
            hdr.addWidget(btn_pc)

        btn_rst = QPushButton(tr("btn_reset_session", self.lang))
        btn_rst.clicked.connect(self._on_reset_session_click)
        hdr.addWidget(btn_rst)
        sl.addLayout(hdr)

        # 4 Mini KPI strip (strictly scoped to active game)
        stat_row = QHBoxLayout()
        stat_row.setSpacing(10)
        stat_row.addWidget(
            _kpi_card(
                "Taranan" if is_tr else "Scanned",
                str(g_stats["total_scanned"]),
                f"{g_stats['items_per_hour']:.0f} / {'saat' if is_tr else 'hr'}",
            )
        )
        stat_row.addWidget(
            _kpi_card(
                "Saklanan" if is_tr else "Kept / Craft",
                f"{g_stats['kept_count']} ({g_stats['keep_rate_pct']:.0f}%)",
                f"{g_stats['salvaged_count']} {'parçalandı' if is_tr else 'salvaged'}",
                value_color="#5fe39d",
            )
        )
        stat_row.addWidget(
            _kpi_card(
                "Ticaret Uyarısı" if is_tr else "Trade Alerts",
                str(g_stats["trade_alerts_count"]),
                f"[{self.trade_hotkey}] {'Fiyat Bak' if is_tr else 'Price-Check'}",
                value_color="#d9a6ff",
            )
        )
        stat_row.addWidget(
            _kpi_card(
                "Alt / Meta Uyumu" if is_tr else "Alt / Meta Matches",
                str(g_stats["alt_matches_count"]),
                "Diğer buildler için" if is_tr else "Saved across alts",
                value_color="#ecc77d",
            )
        )
        sl.addLayout(stat_row)

        if g_drops:
            for entry in g_drops[:8]:
                r = QHBoxLayout()
                r.setSpacing(8)
                alt_bit = f"  ★ {entry.alt_match_label}" if entry.alt_match_label else ""
                tr_bit = "  ♦ TRADE" if entry.is_trade_alert else ""
                txt = QLabel(
                    f"<span style='color:#8f8579; font-size:10.5px;'>{html.escape(entry.timestamp)}</span> "
                    f"<b style='color:#ecc77d;'>[{html.escape(entry.verdict)}]</b> "
                    f"<b style='color:#f5ecde;'>{html.escape(entry.item_name)}</b>"
                    f"<span style='color:#d9a6ff; font-size:10.5px;'>{html.escape(tr_bit + alt_bit)}</span> "
                    f"<span style='color:#a89e92; font-size:10.5px;'>— {html.escape(entry.headline[:80])}</span>"
                )
                txt.setWordWrap(True)
                r.addWidget(txt, 1)
                if entry.trade_url:
                    tb = QPushButton("Trade ↗")
                    tb.setFixedWidth(74)
                    tb.setStyleSheet("padding: 3px 6px; font-size: 10.5px;")
                    tb.clicked.connect(lambda _=False, u=entry.trade_url: webbrowser.open(u))
                    r.addWidget(tb)
                sl.addLayout(r)
        else:
            empty_l = QLabel(
                "Bu oturumda henüz eşya taranmadı — oyun içinde eşyaları taradıkça burası canlı güncellenir."
                if is_tr
                else "No items scanned this session yet — scan drops in-game to populate live pace & notable drops."
            )
            empty_l.setObjectName("muted")
            sl.addWidget(empty_l)
        return card

    def _on_reset_session_click(self) -> None:
        if self._cb_reset_session is not None:
            self._cb_reset_session()
        else:
            self.session.reset()
        self._build_ui()

    # =========================================================================
    # PAGE 1: BUILDS & WEBSITE IMPORTER
    # =========================================================================
    def _page_builds(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_builds", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Import Card
        imp_card = QFrame()
        imp_card.setObjectName("card")
        il = QVBoxLayout(imp_card)
        il.setContentsMargins(14, 12, 14, 12)
        il.setSpacing(8)

        top_bar = QHBoxLayout()
        for label, url in (
            ("Maxroll", "https://maxroll.gg/d4/build-guides"),
            ("D4Builds", "https://d4builds.gg/builds/"),
            ("Mobalytics", "https://mobalytics.gg/diablo-4/builds"),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, u=url: webbrowser.open(u))
            top_bar.addWidget(b)

        top_bar.addStretch(1)

        self._btn_html = QPushButton(tr("btn_import_html", self.lang))
        self._btn_html.clicked.connect(self._import_local_html)
        top_bar.addWidget(self._btn_html)

        self._btn_clip = QPushButton(tr("btn_paste_clip", self.lang).replace("&", "&&"))
        self._btn_clip.setObjectName("primaryBtn")
        self._btn_clip.clicked.connect(self._import_clipboard)
        top_bar.addWidget(self._btn_clip)
        il.addLayout(top_bar)

        hint = QLabel(tr("import_hint", self.lang))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        il.addWidget(hint)

        inp_row = QHBoxLayout()
        self._paste_box = QPlainTextEdit()
        self._paste_box.setMaximumHeight(68)
        self._paste_box.setPlaceholderText(tr("import_placeholder", self.lang))
        inp_row.addWidget(self._paste_box, 4)

        rcol = QVBoxLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText(tr("custom_name_placeholder", self.lang))
        rcol.addWidget(self._name_edit)
        self._btn_imp = QPushButton(tr("btn_import_url", self.lang))
        self._btn_imp.setObjectName("primaryBtn")
        self._btn_imp.clicked.connect(lambda: self._start_import(self._paste_box.toPlainText()))
        rcol.addWidget(self._btn_imp)
        inp_row.addLayout(rcol, 1)
        il.addLayout(inp_row)

        self._imp_status = QLabel("")
        self._imp_status.setStyleSheet("color: #ecc77d; font-size: 11.5px;")
        il.addWidget(self._imp_status)

        # 1-Click Browser Bookmarklet Strip (zero Cloudflare issues — runs inside user's own tab)
        bm_strip = QFrame()
        bm_strip.setObjectName("accentCard")
        bml = QHBoxLayout(bm_strip)
        bml.setContentsMargins(10, 7, 10, 7)
        bml.setSpacing(10)
        br_pill = QLabel(
            (f"127.0.0.1:{self.bridge_port} Aktif" if self.lang == "tr" else f"127.0.0.1:{self.bridge_port} Ready")
            if (self.bridge_enabled or self.bridge_running)
            else ("Köprü Kapalı" if self.lang == "tr" else "Bridge Off")
        )
        br_pill.setObjectName("pillGreen" if (self.bridge_enabled or self.bridge_running) else "pillGold")
        bml.addWidget(br_pill)
        bm_lbl = QLabel(
            "Tarayıcında (Maxroll / D4Builds / Mobalytics) tek tıkla aktarmak için yer imini kopyala:"
            if self.lang == "tr"
            else "Send any open build page (Maxroll / D4Builds / Mobalytics) in 1 click from your browser:"
        )
        bm_lbl.setWordWrap(True)
        bm_lbl.setStyleSheet("color: #ddd4c7; font-size: 11px;")
        bml.addWidget(bm_lbl, 1)
        bm_btn = QPushButton(tr("btn_copy_bookmarklet", self.lang))
        bm_btn.clicked.connect(self._copy_bookmarklet)
        bml.addWidget(bm_btn)
        il.addWidget(bm_strip)

        vl.addWidget(imp_card)

        # Saved Builds + Preview Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_p = QWidget()
        lpl = QVBoxLayout(left_p)
        lpl.setContentsMargins(0, 0, 6, 0)
        lpl.setSpacing(6)
        sh1 = QLabel(tr("saved_builds_hdr", self.lang))
        sh1.setObjectName("sectionTitle")
        lpl.addWidget(sh1)
        self._build_list = QListWidget()
        self._build_list.currentRowChanged.connect(self._on_build_row_changed)
        lpl.addWidget(self._build_list, 1)

        lbtns = QHBoxLayout()
        lbtns.setSpacing(5)
        b_use = QPushButton(tr("btn_use_build", self.lang))
        b_use.setObjectName("primaryBtn")
        b_use.clicked.connect(self._activate_selected_build)
        lbtns.addWidget(b_use)
        self._btn_refresh_build = QPushButton(tr("btn_refresh_build", self.lang))
        self._btn_refresh_build.clicked.connect(self._refresh_selected_build)
        lbtns.addWidget(self._btn_refresh_build)
        b_yaml = QPushButton(tr("btn_edit_yaml", self.lang))
        b_yaml.clicked.connect(self._open_selected_yaml)
        lbtns.addWidget(b_yaml)
        b_del = QPushButton(tr("btn_delete", self.lang))
        b_del.setObjectName("dangerBtn")
        b_del.clicked.connect(self._delete_selected_build)
        lbtns.addWidget(b_del)
        lpl.addLayout(lbtns)

        right_p = QWidget()
        rpl = QVBoxLayout(right_p)
        rpl.setContentsMargins(6, 0, 0, 0)
        rpl.setSpacing(6)
        hdr_p = QHBoxLayout()
        sh2 = QLabel(tr("build_preview_hdr", self.lang))
        sh2.setObjectName("sectionTitle")
        hdr_p.addWidget(sh2, 1)
        b_exp1 = QPushButton(tr("btn_export_chk", self.lang))
        b_exp1.clicked.connect(lambda: self._export_filter("checklist"))
        hdr_p.addWidget(b_exp1)
        b_exp2 = QPushButton(tr("btn_export_d4lf", self.lang))
        b_exp2.clicked.connect(lambda: self._export_filter("d4lf"))
        hdr_p.addWidget(b_exp2)
        rpl.addLayout(hdr_p)

        self._build_preview = QTextBrowser()
        rpl.addWidget(self._build_preview, 1)

        splitter.addWidget(left_p)
        splitter.addWidget(right_p)
        splitter.setSizes([270, 560])
        vl.addWidget(splitter, 1)

        self._refresh_builds_list()
        return page

    def _refresh_builds_list(self, select_id: str | None = None) -> None:
        self._build_list.clear()
        self._entries = []
        self.builds_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(
            list(self.builds_dir.glob("*.yaml"))
            + list(self.builds_dir.glob("*.yml"))
            + list(self.builds_dir.glob("*.json"))
        ):
            try:
                self._entries.append((path, load_build_profile(path)))
            except Exception:
                continue

        target_id = select_id or (self.active_build.id if self.active_build else None)
        sel_idx = 0
        act_tag = " [AKTİF]" if self.lang == "tr" else " [ACTIVE]"
        for idx, (_p, prof) in enumerate(self._entries):
            badge = act_tag if (self.active_build and prof.id == self.active_build.id) else ""
            it = QListWidgetItem(f"{prof.name}{badge}\n{prof.class_name} • {len(prof.slots)} slot")
            self._build_list.addItem(it)
            if target_id and prof.id == target_id:
                sel_idx = idx
        if self._entries:
            self._build_list.setCurrentRow(sel_idx)

    def _on_build_row_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._entries):
            if hasattr(self, "_btn_refresh_build"):
                self._btn_refresh_build.setEnabled(False)
            return
        _p, prof = self._entries[row]
        self._selected_profile = prof
        if hasattr(self, "_btn_refresh_build"):
            src_url = extract_build_source_url(prof)
            self._btn_refresh_build.setEnabled(bool(src_url))
            if src_url:
                self._btn_refresh_build.setToolTip(
                    f"Kaynaktan yeniden çek ve güncelle: {src_url}"
                    if self.lang == "tr"
                    else f"Re-import latest build data from: {src_url}"
                )
            else:
                self._btn_refresh_build.setToolTip(
                    "Bu yerel build dosyasında kaynak URL kayıtlı değil."
                    if self.lang == "tr"
                    else "No source URL recorded in this local YAML build."
                )
        self._build_preview.setHtml(
            _render_build_preview(
                prof, self.lang, dlc_config=self.dlc_config, warnings=self._last_warnings.get(prof.id)
            )
        )

    def _refresh_selected_build(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        _p, prof = self._entries[row]
        src_url = extract_build_source_url(prof)
        if not src_url:
            return
        self._start_import(src_url, override_name=prof.name)

    def _copy_bookmarklet(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(generate_bookmarklet_js(self.bridge_port))
        self._imp_status.setText(tr("bookmarklet_copied", self.lang))

    def _import_clipboard(self) -> None:
        cb = QGuiApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if not txt:
            QMessageBox.information(
                self,
                "Pano Boş" if self.lang == "tr" else "Clipboard Empty",
                "Önce tarayıcıdan bir link veya Ctrl+A -> Ctrl+C ile sayfa metni kopyala."
                if self.lang == "tr"
                else "Copy a build URL or press Ctrl+A then Ctrl+C on a build guide in your browser first.",
            )
            return
        self._paste_box.setPlainText(txt)
        self._start_import(txt)

    def _import_local_html(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("btn_import_html", self.lang),
            str(Path.home() / "Downloads"),
            "HTML Files (*.html *.htm);;All Files (*)",
        )
        if path:
            self._start_import(path)

    def _start_import(self, raw: str, override_name: str | None = None) -> None:
        raw = raw.strip()
        if not raw:
            return
        override = override_name if override_name is not None else (self._name_edit.text().strip() or None)
        self._btn_imp.setEnabled(False)
        self._btn_clip.setEnabled(False)
        self._btn_html.setEnabled(False)
        if hasattr(self, "_btn_refresh_build"):
            self._btn_refresh_build.setEnabled(False)
        self._imp_status.setText(
            "Build aktarılıyor (ekipman, yetenek, uzmanlık, War Plans ve Paragon çözülüyor)..."
            if self.lang == "tr"
            else "Importing build (extracting gear, skills, specialization, War Plans & Paragon)..."
        )
        self._import_worker = _ImportWorker(raw, self.builds_dir, override)
        self._import_worker.completed.connect(self._on_import_done)
        self._import_worker.start()

    def _on_import_done(self, res: ImportResult) -> None:
        self._btn_imp.setEnabled(True)
        self._btn_clip.setEnabled(True)
        self._btn_html.setEnabled(True)
        if hasattr(self, "_btn_refresh_build"):
            self._btn_refresh_build.setEnabled(bool(extract_build_source_url(self._selected_profile)))
        if not res.success or res.profile is None:
            self._imp_status.setText("Aktarım başarısız." if self.lang == "tr" else "Import failed.")
            QMessageBox.warning(
                self,
                "Aktarım Hatası" if self.lang == "tr" else "Import Failed",
                res.error or "Unknown error.",
            )
            return
        prof = res.profile
        self._last_warnings[prof.id] = list(res.warnings)
        self.active_build = prof
        self._selected_profile = prof
        if self._cb_activate_build is not None:
            self._cb_activate_build(prof)
        self._paste_box.clear()
        self._name_edit.clear()
        self._imp_status.setText(
            f"'{prof.name}' aktarıldı ve aktif yapıldı ({len(prof.slots)} slot)."
            if self.lang == "tr"
            else f"Imported & activated '{prof.name}' ({len(prof.slots)} slots)."
        )
        self._refresh_builds_list(select_id=prof.id)
        if hasattr(self, "_stage_cb") and self.active_build and self.active_build.stages:
            self._stage_cb.blockSignals(True)
            self._stage_cb.clear()
            self._stage_cb.addItem(tr("tray_stage_default", self.lang), "")
            sel_s = 0
            for i_s, (sid, scfg) in enumerate(self.active_build.stages.items(), start=1):
                self._stage_cb.addItem(scfg.label, sid)
                if self.active_build.active_stage == sid:
                    sel_s = i_s
            self._stage_cb.setCurrentIndex(sel_s)
            self._stage_cb.blockSignals(False)

    def _activate_selected_build(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        _p, prof = self._entries[row]
        self.active_build = prof
        self._selected_profile = prof
        if self._cb_activate_build is not None:
            self._cb_activate_build(prof)
        self._build_ui()

    def _open_selected_yaml(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, _ = self._entries[row]
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(path.as_uri())

    def _delete_selected_build(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, prof = self._entries[row]
        ans = QMessageBox.question(
            self,
            "Build Sil" if self.lang == "tr" else "Delete Build",
            f"'{prof.name}' ({path.name}) silinsin mi?" if self.lang == "tr" else f"Delete '{prof.name}' ({path.name})?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            path.unlink(missing_ok=True)
            was_active = self.active_build is not None and self.active_build.id == prof.id
            if self._cb_delete_build is not None:
                self.active_build = self._cb_delete_build(prof.id)
            elif was_active:
                rem = [
                    p
                    for f in sorted(
                        list(self.builds_dir.glob("*.yaml"))
                        + list(self.builds_dir.glob("*.yml"))
                        + list(self.builds_dir.glob("*.json"))
                    )
                    for p in [self._safe_load_build(f)]
                    if p is not None
                ]
                self.active_build = rem[0] if rem else None
            self._selected_profile = self.active_build
            if was_active:
                self._build_ui()
            else:
                self._refresh_builds_list()
                if not self._entries:
                    self._build_preview.clear()

    @staticmethod
    def _safe_load_build(path: Path) -> BuildProfile | None:
        try:
            return load_build_profile(path)
        except Exception:
            return None

    def _export_filter(self, fmt: str) -> None:
        prof = self._selected_profile or self.active_build
        if prof is None:
            return
        ext = "yaml" if fmt == "d4lf" else "txt"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Loot Filter Dışa Aktar" if self.lang == "tr" else "Export Loot Filter",
            str(self.builds_dir / f"{prof.id}_{fmt}.{ext}"),
            "YAML (*.yaml)" if fmt == "d4lf" else "Text (*.txt)",
        )
        if not out_path:
            return
        content = (
            export_d4lf_yaml(prof, self.dlc_config)
            if fmt == "d4lf"
            else export_filter_checklist(prof, self.dlc_config, lang=self.lang)
        )
        Path(out_path).write_text(content, encoding="utf-8")
        self._imp_status.setText(
            f"Dışa aktarıldı: {Path(out_path).name}" if self.lang == "tr" else f"Exported: {Path(out_path).name}"
        )

    # =========================================================================
    # PAGE 2: NO-DLC ALTERNATIVES & EXPANSIONS
    # =========================================================================
    def _page_dlc(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(12)

        t = QLabel(tr("nav_dlc", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Live Expansion Toggle Bar
        toggle_card = QFrame()
        toggle_card.setObjectName("accentCard")
        tl = QHBoxLayout(toggle_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(18)

        cb_voh = QCheckBox(tr("tray_dlc_voh", self.lang))
        cb_voh.setChecked(self.dlc_config.vessel_of_hatred)
        cb_voh.toggled.connect(self._toggle_voh_local)
        tl.addWidget(cb_voh)

        cb_loh = QCheckBox(tr("tray_dlc_loh", self.lang))
        cb_loh.setChecked(self.dlc_config.lord_of_hatred)
        cb_loh.toggled.connect(self._toggle_loh_local)
        tl.addWidget(cb_loh)
        tl.addStretch(1)
        vl.addWidget(toggle_card)

        audit = analyze_build_dlc_gaps(self.active_build, self.dlc_config, lang=self.lang) if self.active_build else None
        if audit is not None and audit.build_specific:
            sh = QLabel(
                f"Aktif Build ({self.active_build.name}) İçin DLC Analizi ve Alternatifler"
                if self.lang == "tr"
                else f"Active Build ({self.active_build.name}) DLC Items, Skills & Runewords"
            )
            sh.setObjectName("sectionTitle")
            vl.addWidget(sh)
            for adv in audit.build_specific:
                c = QFrame()
                c.setObjectName("okCard" if adv.is_owned else "warnCard")
                cl = QVBoxLayout(c)
                cl.setContentsMargins(14, 10, 14, 10)
                tag = (
                    ("DLC AKTİF" if self.lang == "tr" else "ACTIVE DLC")
                    if adv.is_owned
                    else ("DLC'SİZ ALTERNATİF" if self.lang == "tr" else "BASE-GAME ALTERNATIVE")
                )
                lbl = QLabel(
                    f"<b style='color:#ecc77d;'>[{tag}] {html.escape(adv.title)}</b><br>"
                    f"<span style='color:#efe8de;'>{html.escape(adv.alternative)}</span>"
                )
                lbl.setWordWrap(True)
                cl.addWidget(lbl)
                vl.addWidget(c)

        sh2 = QLabel(
            "DLC Sistemleri → Temel Oyun Alternatifleri (Farm, Bufflama, Affix Değiştirme, Ticaret)"
            if self.lang == "tr"
            else "DLC Systems → Base-Game Equivalents (Farming, Buffing, Affix Modification, Trading)"
        )
        sh2.setObjectName("sectionTitle")
        vl.addWidget(sh2)

        cat_tr = {
            "farming": "FARM / KASMA",
            "buffing": "BUFFLAMA",
            "affix_mod": "AFFİX & CRAFT",
            "trading": "TİCARET & ALTIN",
        }
        cat_en = {
            "farming": "FARMING",
            "buffing": "BUFFING",
            "affix_mod": "AFFIX & CRAFTING",
            "trading": "TRADING & GOLD",
        }
        cmap = cat_tr if self.lang == "tr" else cat_en
        guides = audit.system_guides if audit is not None else get_system_dlc_guides(self.dlc_config, lang=self.lang)
        for sg in guides:
            c = QFrame()
            c.setObjectName("okCard" if sg.is_owned else "card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            dlc_lbl = "Vessel of Hatred" if sg.dlc == "voh" else "Lord of Hatred"
            prefix = (
                ("DLC Aktif Rehber:" if self.lang == "tr" else "Owned DLC Guide:")
                if sg.is_owned
                else ("DLC'siz Alternatif:" if self.lang == "tr" else "Base-Game Alternative:")
            )
            lbl = QLabel(
                f"<span style='color:#cfa254; font-weight:700;'>[{cmap.get(sg.category, sg.category.upper())} • {dlc_lbl}]</span> "
                f"<b style='color:#f5ecde;'>{html.escape(sg.title)}</b><br>"
                f"<b style='color:#5fe39d;'>{prefix}</b> <span style='color:#ddd4c7;'>{html.escape(sg.alternative)}</span>"
            )
            lbl.setWordWrap(True)
            cl.addWidget(lbl)
            vl.addWidget(c)

        vl.addStretch(1)
        return _scroll_page(inner)

    # =========================================================================
    # PAGE 3: TOWN RETURN CHECKLIST & TORMENT SURVIVAL CAPS
    # =========================================================================
    def _page_town_caps(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_town_caps", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Left: Smart Town Return Checklist
        tc_card = QFrame()
        tc_card.setObjectName("card")
        tcl = QVBoxLayout(tc_card)
        tcl.setContentsMargins(14, 12, 14, 12)
        tcl.setSpacing(8)
        sh_t = QLabel(tr("sec_town_checklist", self.lang))
        sh_t.setObjectName("sectionTitle")
        tcl.addWidget(sh_t)

        self._town_box = QTextEdit()
        self._town_box.setReadOnly(True)
        self._town_box.setPlainText(self.town_checklist.format_text(lang=self.lang))
        tcl.addWidget(self._town_box, 1)

        clr_btn = QPushButton(tr("btn_clear_town", self.lang))
        clr_btn.clicked.connect(self._clear_town_list)
        tcl.addWidget(clr_btn, alignment=Qt.AlignmentFlag.AlignRight)
        cols.addWidget(tc_card, 1)

        # Right: Torment Survival Cap Checker
        cap_card = QFrame()
        cap_card.setObjectName("card")
        cpl = QVBoxLayout(cap_card)
        cpl.setContentsMargins(14, 12, 14, 12)
        cpl.setSpacing(8)
        sh_c = QLabel(tr("sec_survival_caps", self.lang))
        sh_c.setObjectName("sectionTitle")
        cpl.addWidget(sh_c)

        grid = QGridLayout()
        grid.setSpacing(6)
        grid.addWidget(QLabel(tr("torment_tier_lbl", self.lang)), 0, 0)
        self._tier_cb = QComboBox()
        self._tier_cb.addItems([tr(f"tier_{i}", self.lang) for i in range(5)])
        self._tier_cb.setCurrentIndex(self.torment_tier)
        grid.addWidget(self._tier_cb, 0, 1)

        est_arm, est_res, scanned_n = (
            estimate_stats_from_ledger(
                self.active_build.id, self.ledger, character=self.active_character
            )
            if self.active_build
            else (850, {lbl: 55.0 for _, lbl in RESIST_ELEMENTS}, 0)
        )

        grid.addWidget(QLabel(tr("armor_lbl", self.lang)), 1, 0)
        self._arm_spin = QSpinBox()
        self._arm_spin.setRange(0, 20000)
        self._arm_spin.setValue(est_arm if scanned_n > 0 else 850)
        grid.addWidget(self._arm_spin, 1, 1)

        self._res_spins: dict[str, QDoubleSpinBox] = {}
        for idx, (_rk, lbl) in enumerate(RESIST_ELEMENTS):
            el_name = tr(f"elem_{lbl}", self.lang)
            grid.addWidget(QLabel(tr("res_lbl", self.lang, el=el_name)), 2 + idx, 0)
            sp = QDoubleSpinBox()
            sp.setRange(-100.0, 100.0)
            sp.setDecimals(1)
            sp.setValue(est_res.get(lbl, 55.0) if scanned_n > 0 else 55.0)
            grid.addWidget(sp, 2 + idx, 1)
            self._res_spins[lbl] = sp

        cpl.addLayout(grid)

        cap_btns = QHBoxLayout()
        cap_btns.setSpacing(6)
        if self._cb_scan_stats_c is not None:
            scan_c_btn = QPushButton(tr("btn_scan_stats_c", self.lang))
            scan_c_btn.setObjectName("primaryBtn")
            scan_c_btn.clicked.connect(self._scan_stats_live_c)
            cap_btns.addWidget(scan_c_btn)

        scan_f_btn = QPushButton(tr("btn_scan_stats_file", self.lang))
        scan_f_btn.clicked.connect(self._scan_stats_from_file)
        cap_btns.addWidget(scan_f_btn)

        chk_btn = QPushButton(tr("btn_check_caps", self.lang))
        if self._cb_scan_stats_c is None:
            chk_btn.setObjectName("primaryBtn")
        chk_btn.clicked.connect(self._run_caps)
        cap_btns.addWidget(chk_btn)
        cpl.addLayout(cap_btns)

        self._cap_out = QTextEdit()
        self._cap_out.setReadOnly(True)
        cpl.addWidget(self._cap_out, 1)
        self._run_caps()
        cols.addWidget(cap_card, 1)

        vl.addLayout(cols, 1)
        return page

    def _apply_stats_snapshot(self, snap: CharacterStatsSnapshot | None) -> None:
        if snap is None or snap.parsed_field_count == 0:
            self._cap_out.setPlainText(
                "Karakter statları okunamadı. Diablo IV içinde 'C' -> 'Stats & Materials' panelinin açık olduğundan emin ol."
                if self.lang == "tr"
                else "Could not read character stats. Make sure Diablo IV's 'C' -> 'Stats & Materials' panel is visible."
            )
            return
        self._last_stats_snapshot = snap
        if snap.armor is not None:
            self._arm_spin.setValue(int(snap.armor))
        for elem, val in snap.resistances.items():
            if elem in self._res_spins:
                self._res_spins[elem].setValue(float(val))
        self._run_caps()

    def _scan_stats_live_c(self) -> None:
        if self._cb_scan_stats_c is None:
            return
        self._cap_out.setPlainText(
            "1.2 sn sonra ekran taranacak — Diablo IV 'C' -> Stats & Materials paneline geç..."
            if self.lang == "tr"
            else "Scanning screen in 1.2s — show Diablo IV 'C' -> Stats & Materials panel..."
        )
        self.showMinimized()

        def _do_scan() -> None:
            snap = self._cb_scan_stats_c() if self._cb_scan_stats_c else None
            self.showNormal()
            self.raise_()
            self.activateWindow()
            self._apply_stats_snapshot(snap)

        QTimer.singleShot(1200, _do_scan)

    def _scan_stats_from_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("btn_scan_stats_file", self.lang),
            str(Path.home() / "Pictures"),
            "Images (*.png *.jpg *.jpeg *.bmp);;All Files (*)",
        )
        if not path:
            return
        try:
            import cv2
            from d4companion.ocr import create_ocr_backend

            img = cv2.imread(path)
            if img is None:
                return
            backend = create_ocr_backend(self.engine_name)
            snap = scan_character_stats_image(img, backend)
            self._apply_stats_snapshot(snap)
        except Exception as exc:
            self._cap_out.setPlainText(str(exc))

    def _clear_town_list(self) -> None:
        self.town_checklist.clear()
        self._town_box.setPlainText(self.town_checklist.format_text(lang=self.lang))

    def _run_caps(self) -> None:
        tier = self._tier_cb.currentIndex()
        armor = self._arm_spin.value()
        res_map = {lbl: sp.value() for lbl, sp in self._res_spins.items()}
        rep = check_torment_caps(tier, armor, res_map, already_penalized=True, lang=self.lang)
        if self.lang == "tr":
            hdr = f"=== Torment {rep.torment_tier} Hayatta Kalma Kontrolü ==="
            arm_st = f" (EKSİK: -{rep.armor_deficit})" if rep.armor_deficit else " (TAMAM)"
            res_str = " | ".join(f"{tr(f'elem_{k}', 'tr').split()[0]}: %{v:.0f}" for k, v in rep.resistances.items())
            lines = [hdr, f"Armor: {rep.effective_armor} / {rep.armor_cap}{arm_st}", f"Dirençler: {res_str}", ""]
        else:
            hdr = f"=== Torment {rep.torment_tier} Survival Check ==="
            arm_st = f" (DEFICIT: -{rep.armor_deficit})" if rep.armor_deficit else " (CAPPED)"
            res_str = " | ".join(f"{k}: {v:.0f}%" for k, v in rep.resistances.items())
            lines = [hdr, f"Armor: {rep.effective_armor} / {rep.armor_cap}{arm_st}", f"Resistances: {res_str}", ""]
        for r in rep.recommendations:
            lines.append(f"• {r}")
        if self._last_stats_snapshot is not None:
            bp_rep = evaluate_combat_breakpoints(
                self._last_stats_snapshot, torment_tier=tier, lang=self.lang
            )
            bp_lines = bp_rep.format_lines(lang=self.lang)
            if bp_lines:
                lines.append("")
                lines.extend(bp_lines)
        self._cap_out.setPlainText("\n".join(lines))

    # =========================================================================
    # PAGE 4: BEGINNER GUIDES, BOSS LADDER & GLOSSARY
    # =========================================================================
    def _page_guides(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_guides", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        tabs = QTabWidget()

        # Sub-tab 1: Setup Checklist
        s_in = QWidget()
        sl = QVBoxLayout(s_in)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(8)
        done = self.progress.get_setup_checklist_done()
        for item in SETUP_CHECKLIST:
            c = QFrame()
            c.setObjectName("card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(12, 10, 12, 10)
            cb = QCheckBox(item.title(self.lang))
            cb.setChecked(item.id in done)
            cb.toggled.connect(lambda st, iid=item.id: self.progress.set_setup_item_done(iid, st))
            cl.addWidget(cb)
            det = QLabel(item.detail(self.lang))
            det.setWordWrap(True)
            det.setStyleSheet("color: #a89e92; font-size: 11.5px; margin-left: 25px;")
            cl.addWidget(det)
            sl.addWidget(c)
        sl.addStretch(1)
        tabs.addTab(_scroll_page(s_in), tr("tab_setup", self.lang).replace("&", "&&"))

        # Sub-tab 2: Boss Ladder + Interactive Boss Mats / Lair Run Calculator
        b_in = QWidget()
        bl = QVBoxLayout(b_in)
        bl.setContentsMargins(14, 14, 14, 14)
        bl.setSpacing(10)

        # Interactive Boss Mats Calculator Card
        bc_card = QFrame()
        bc_card.setObjectName("accentCard")
        bcl = QVBoxLayout(bc_card)
        bcl.setContentsMargins(14, 10, 14, 10)
        bcl.setSpacing(8)
        bc_hdr = QLabel(f"⚔ {tr('boss_calc_hdr', self.lang)}")
        bc_hdr.setObjectName("sectionTitle")
        bcl.addWidget(bc_hdr)

        saved_mats = self.progress.get_boss_mat_counts()
        self._boss_mat_spins: dict[str, QSpinBox] = {}
        bm_grid = QGridLayout()
        bm_grid.setSpacing(6)
        for idx_m, spec in enumerate(BOSS_MAT_SPECS):
            mat_lbl = spec.mat_name_tr if self.lang == "tr" else spec.mat_name_en
            lbl_w = QLabel(f"{mat_lbl} ({spec.cost_per_run}/run → {spec.boss_name}):")
            lbl_w.setStyleSheet("font-size: 11px; color: #e2d9cb;")
            sp = QSpinBox()
            sp.setRange(0, 9999)
            sp.setValue(int(saved_mats.get(spec.key, 0)))
            sp.setFixedWidth(86)
            sp.valueChanged.connect(lambda val, k=spec.key: self._on_boss_mat_changed(k, val))
            row_i, col_i = idx_m // 2, (idx_m % 2) * 2
            bm_grid.addWidget(lbl_w, row_i, col_i)
            bm_grid.addWidget(sp, row_i, col_i + 1)
            self._boss_mat_spins[spec.key] = sp
        bcl.addLayout(bm_grid)

        self._boss_calc_out = QLabel("")
        self._boss_calc_out.setWordWrap(True)
        self._boss_calc_out.setStyleSheet(
            "background-color: #161311; border: 1px solid #3c3226; border-radius: 5px; "
            "padding: 8px 10px; font-size: 11.5px; color: #f5ecde;"
        )
        bcl.addWidget(self._boss_calc_out)
        self._refresh_boss_calc_summary()
        bl.addWidget(bc_card)

        drops_lbl = "Önemli Ganimetler:" if self.lang == "tr" else "Key Drops:"
        for row in BOSS_LADDER:
            c = QFrame()
            c.setObjectName("card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            act = row.activity_tr if self.lang == "tr" else row.activity_en
            lbl = QLabel(
                f"<b style='color:#7cc4f5;'>1. {html.escape(act)}</b> &rarr; "
                f"<b style='color:#ecc77d;'>{html.escape(row.material)}</b> &rarr; "
                f"<b style='color:#f5ecde;'>{html.escape(row.summon_boss)}</b><br>"
                f"&nbsp;&nbsp;&nbsp;&nbsp;&rarr; <b style='color:#f5a65b;'>{html.escape(row.pinnacle_mat)}</b> &rarr; "
                f"<b style='color:#f28b82;'>{html.escape(row.pinnacle_boss)}</b><br>"
                f"<span style='color:#a89e92; font-size:11px;'>{drops_lbl} {html.escape(row.key_drops)}</span>"
            )
            lbl.setWordWrap(True)
            cl.addWidget(lbl)
            bl.addWidget(c)

        mc = QFrame()
        mc.setObjectName("okCard")
        ml = QVBoxLayout(mc)
        ml.setContentsMargins(14, 10, 14, 10)
        m_txt = (
            "<b>Mythic Unique (Mor Eşya) Üretimi:</b><br>"
            "• <b>Temel Oyun (DLC Yok):</b> Demirci (Blacksmith → Forge Equipment) → <b>2 Resplendent Spark + 50M Altın</b> ile Mythic Unique Cache bas!<br>"
            "• <b>Vessel of Hatred DLC:</b> Kuyumcu (Jeweler → Craft Mythics) → 2 Spark + 18 ilgili Rune ile doğrudan istediğin Mythic'i üret."
            if self.lang == "tr"
            else "<b>Mythic Unique Crafting:</b><br>"
            "• <b>Base Game (No DLC):</b> Blacksmith → Forge Equipment → craft a random <b>Mythic Unique Cache (2 Resplendent Sparks + 50M Gold)</b>.<br>"
            "• <b>Vessel of Hatred DLC:</b> Jeweler → Craft Mythics → target an exact Mythic using 2 Sparks + 18 matching Runes."
        )
        mlbl = QLabel(m_txt)
        mlbl.setWordWrap(True)
        ml.addWidget(mlbl)
        bl.addWidget(mc)
        bl.addStretch(1)
        tabs.addTab(_scroll_page(b_in), tr("tab_bosses", self.lang).replace("&", "&&"))

        # Sub-tab 3: Season Blessings (Smoldering Ashes Priority)
        sb_in = QWidget()
        sbl = QVBoxLayout(sb_in)
        sbl.setContentsMargins(14, 14, 14, 14)
        sbl.setSpacing(10)
        sb_profiles = get_season_blessings_profiles(self.lang)
        tip_card = QFrame()
        tip_card.setObjectName("accentCard")
        tcl = QVBoxLayout(tip_card)
        tcl.setContentsMargins(14, 10, 14, 10)
        tip_hdr = QLabel(
            f"<b style='color:#ecc77d;'>✦ {html.escape(sb_profiles['endgame'].season_name)} — "
            f"{html.escape(tr('blessings_preview_hdr', self.lang))}</b><br>"
            f"<span style='color:#e2d9cb; font-size:11.5px;'>{html.escape(sb_profiles['endgame'].respec_tip)}</span>"
        )
        tip_hdr.setWordWrap(True)
        tcl.addWidget(tip_hdr)
        sbl.addWidget(tip_card)

        ashes_u = tr("blessings_ashes_unit", self.lang)
        for mode_key in ("leveling", "endgame"):
            prof_b = sb_profiles[mode_key]
            m_hdr = QLabel(f"{prof_b.label} ({prof_b.total_ashes} {ashes_u})")
            m_hdr.setObjectName("sectionTitle")
            sbl.addWidget(m_hdr)
            for ent in prof_b.entries:
                bc = QFrame()
                bc.setObjectName("card")
                bcl = QVBoxLayout(bc)
                bcl.setContentsMargins(12, 8, 12, 8)
                blbl = QLabel(
                    f"<b style='color:#ecc77d;'>#{ent.order} {html.escape(ent.name)}</b> "
                    f"<span style='color:#8af0b8; font-size:11px;'>({ent.max_ranks}/{ent.max_ranks} {html.escape(ashes_u)})</span><br>"
                    f"<span style='color:#efe8de; font-size:11.5px;'>{html.escape(ent.effect)}</span><br>"
                    f"<span style='color:#a89e92; font-size:11px;'>{html.escape(ent.reason)}</span>"
                )
                blbl.setWordWrap(True)
                bcl.addWidget(blbl)
                sbl.addWidget(bc)

        # Horadric Cube, Talisman & War Plan Trap Guard Card (Season 16)
        hg_card = QFrame()
        hg_card.setObjectName("warnCard")
        hgl = QVBoxLayout(hg_card)
        hgl.setContentsMargins(14, 10, 14, 10)
        hg_txt = (
            f"<b style='color:#ecc77d;'>⚠ {html.escape(tr('horadric_guard_hdr', self.lang))}</b><br>"
            "• <b>5 Set Charm Dönüşümü RASTGELEDİR:</b> 5 Set Charm harcayarak bir Legendary eşyayı Horadric yapmak hedef seti garantilemez.<br>"
            "• <b>Horadric Takı (Yüzük/Kolye) +1 Set Sayar:</b> Talisman 2pc/3pc setlerini erken açar ama <b>Küp yeniden zarlama (reroll) takılarda çalışmaz</b>.<br>"
            "• <b>War Plan Sırası Zorunludur:</b> F4 → Sezon & Aktivite sekmesindeki sırayı bozarsan ödül tetiklenmez; Tactics sıfırlama Altın değil <b>Marks of Wisdom</b> harcar."
            if self.lang == "tr"
            else f"<b style='color:#ecc77d;'>⚠ {html.escape(tr('horadric_guard_hdr', self.lang))}</b><br>"
            "• <b>5 Set Charms Transmutation is RANDOM:</b> Turning a Legendary into a Horadric item rolls a random set (never guarantees your target set).<br>"
            "• <b>Horadric Jewelry adds +1 Set Count:</b> Unlocks 2pc/3pc Talisman sets early, but <b>Horadric Cube re-roll does NOT work on Jewelry</b>.<br>"
            "• <b>War Plan Sequence is Strict:</b> Run your 5 activities in exact order (track in F4 → Seasonal & Activity); respeccing War Plan Tactics costs <b>Marks of Wisdom</b> (not Gold)."
        )
        hg_lbl = QLabel(hg_txt)
        hg_lbl.setWordWrap(True)
        hg_lbl.setStyleSheet("font-size: 11.5px; color: #f2e4ce;")
        hgl.addWidget(hg_lbl)
        sbl.addWidget(hg_card)

        sbl.addStretch(1)
        tabs.addTab(_scroll_page(sb_in), tr("tab_blessings", self.lang).replace("&", "&&"))

        # Sub-tab 4: Glossary
        g_in = QWidget()
        gl = QVBoxLayout(g_in)
        gl.setContentsMargins(14, 14, 14, 14)
        gl.setSpacing(8)
        self._gloss_in = QLineEdit()
        self._gloss_in.setPlaceholderText(tr("glossary_placeholder", self.lang))
        self._gloss_in.textChanged.connect(self._filter_glossary)
        gl.addWidget(self._gloss_in)
        self._gloss_view = QTextBrowser()
        gl.addWidget(self._gloss_view, 1)
        self._filter_glossary("")
        tabs.addTab(g_in, tr("tab_glossary", self.lang).replace("&", "&&"))

        vl.addWidget(tabs, 1)
        return page

    def _filter_glossary(self, q: str) -> None:
        ql = q.strip().lower()
        blocks = []
        for entry in GLOSSARY_ENTRIES:
            txt = entry.text(self.lang)
            if ql and ql not in entry.term.lower() and ql not in txt.lower():
                continue
            blocks.append(
                f"<div style='margin-bottom:10px; padding-bottom:8px; border-bottom:1px solid #26211d;'>"
                f"<b style='color:#ecc77d; font-size:13px;'>{html.escape(entry.term)}</b><br>"
                f"<span style='color:#d9d0c4; font-size:12px;'>{html.escape(txt)}</span></div>"
            )
        if not blocks:
            blocks.append(
                "<span style='color:#8f857a;'>Eşleşen terim bulunamadı.</span>"
                if self.lang == "tr"
                else "<span style='color:#8f857a;'>No matching terms found.</span>"
            )
        self._gloss_view.setHtml("".join(blocks))

    # =========================================================================
    # PAGE 5: SETTINGS
    # =========================================================================
    def _page_settings(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(14)

        t = QLabel(tr("nav_settings", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Card 1: Language & Expansion Ownership
        c1 = QFrame()
        c1.setObjectName("card")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(16, 14, 16, 14)
        c1l.setSpacing(10)
        sh1 = QLabel("Dil ve Genişleme Paketleri" if self.lang == "tr" else "Language & Expansions")
        sh1.setObjectName("sectionTitle")
        c1l.addWidget(sh1)

        lrow = QHBoxLayout()
        lrow.addWidget(QLabel(tr("tray_language", self.lang) + ":"))
        btn_tr = QPushButton("Türkçe")
        btn_tr.setObjectName("primaryBtn" if self.lang == "tr" else "")
        btn_tr.clicked.connect(lambda: self._switch_language("tr"))
        btn_en = QPushButton("English")
        btn_en.setObjectName("primaryBtn" if self.lang == "en" else "")
        btn_en.clicked.connect(lambda: self._switch_language("en"))
        lrow.addWidget(btn_tr)
        lrow.addWidget(btn_en)
        lrow.addStretch(1)
        c1l.addLayout(lrow)

        cb_voh = QCheckBox(tr("tray_dlc_voh", self.lang))
        cb_voh.setChecked(self.dlc_config.vessel_of_hatred)
        cb_voh.toggled.connect(self._toggle_voh_local)
        c1l.addWidget(cb_voh)

        cb_loh = QCheckBox(tr("tray_dlc_loh", self.lang))
        cb_loh.setChecked(self.dlc_config.lord_of_hatred)
        cb_loh.toggled.connect(self._toggle_loh_local)
        c1l.addWidget(cb_loh)
        vl.addWidget(c1)

        # Card 2: OCR & Scan Preferences
        c2 = QFrame()
        c2.setObjectName("card")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(16, 14, 16, 14)
        c2l.setSpacing(10)
        sh2 = QLabel("Tarama ve OCR Motoru" if self.lang == "tr" else "Scanning & OCR Engine")
        sh2.setObjectName("sectionTitle")
        c2l.addWidget(sh2)

        erow = QHBoxLayout()
        erow.addWidget(QLabel(tr("tray_ocr_engine", self.lang) + ":"))
        eng_cb = QComboBox()
        eng_cb.addItem("WinRT (Hızlı ~75 ms)" if self.lang == "tr" else "WinRT (Fast ~75 ms)", "winrt")
        eng_cb.addItem("RapidOCR D4 ONNX (%100 Doğruluk)" if self.lang == "tr" else "RapidOCR D4 ONNX (100% Accuracy)", "rapidocr")
        eng_cb.setCurrentIndex(0 if self.engine_name == "winrt" else 1)
        eng_cb.currentIndexChanged.connect(
            lambda _i: self._on_engine_pick(eng_cb.currentData())
        )
        erow.addWidget(eng_cb)
        erow.addStretch(1)
        c2l.addLayout(erow)

        # Independent In-Game OCR Language (EN / TR) — independent of App UI language!
        orow = QHBoxLayout()
        orow.addWidget(
            QLabel(
                "Oyun İçi Kart Dili (OCR):" if self.lang == "tr" else "In-Game Text Language (OCR):"
            )
        )
        self._ocr_lang_cb = QComboBox()
        self._ocr_lang_cb.addItem(
            "İngilizce / English (Önerilen — %100 Doğruluk)"
            if self.lang == "tr"
            else "English (Recommended — 100% Accuracy)",
            "en",
        )
        self._ocr_lang_cb.addItem(
            "Türkçe / Turkish (Beta — WinRT tr-TR)"
            if self.lang == "tr"
            else "Turkish (Beta — WinRT tr-TR)",
            "tr",
        )
        self._ocr_lang_cb.setCurrentIndex(0 if self.game_ocr_language == "en" else 1)
        self._ocr_lang_cb.currentIndexChanged.connect(
            lambda _i: self._on_ocr_lang_pick(str(self._ocr_lang_cb.currentData() or "en"))
        )
        orow.addWidget(self._ocr_lang_cb)
        orow.addStretch(1)
        c2l.addLayout(orow)

        ocr_hint = QLabel(
            "Not: Arayüz dili (TR/EN) ile oyun içi eşya okuma dili birbirinden tamamen bağımsızdır. "
            "Türkçe oyun seçildiğinde otomatik olarak Windows WinRT (tr-TR) kullanılır."
            if self.lang == "tr"
            else "Note: App UI language and in-game OCR language are completely independent. "
            "Turkish OCR automatically uses Windows WinRT (tr-TR)."
        )
        ocr_hint.setWordWrap(True)
        ocr_hint.setStyleSheet("color: #8f857a; font-size: 10.5px;")
        c2l.addWidget(ocr_hint)

        # Loot Evaluation Strictness (Relaxed / Balanced / Strict)
        srow = QHBoxLayout()
        srow.addWidget(
            QLabel("Loot Değerlendirme Katılığı:" if self.lang == "tr" else "Loot Evaluation Strictness:")
        )
        self._settings_strictness_cb = QComboBox()
        strict_opts = (
            [
                ("Rahat — Leveling / Esnek (daha fazla uyumlu eşya)", "relaxed"),
                ("Dengeli — Önerilen (semantik + yararlı stat uyumu)", "balanced"),
                ("Sıkı — Endgame BiS (sadece tam hedef statlar)", "strict"),
            ]
            if self.lang == "tr"
            else [
                ("Relaxed — Leveling / Flexible (more usable drops)", "relaxed"),
                ("Balanced — Recommended (semantic + synergy matching)", "balanced"),
                ("Strict — Endgame BiS (exact build affixes only)", "strict"),
            ]
        )
        sel_s_idx = 1
        for i_s, (lbl_s, key_s) in enumerate(strict_opts):
            self._settings_strictness_cb.addItem(lbl_s, key_s)
            if key_s == self.loot_strictness:
                sel_s_idx = i_s
        self._settings_strictness_cb.setCurrentIndex(sel_s_idx)
        self._settings_strictness_cb.currentIndexChanged.connect(
            lambda _i: self._on_strictness_pick(str(self._settings_strictness_cb.currentData() or "balanced"))
        )
        srow.addWidget(self._settings_strictness_cb)
        srow.addStretch(1)
        c2l.addLayout(srow)

        cb_compact = QCheckBox(
            "Kompakt Tarama Kartı (Sade 3 bloklu oyun içi kart — önerilen)"
            if self.lang == "tr"
            else "Compact Scan Card (Clean 3-block in-game card — recommended)"
        )
        cb_compact.setChecked(self.overlay_compact_mode)
        cb_compact.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_overlay_compact, v, "overlay_compact_mode")
        )
        c2l.addWidget(cb_compact)

        cb_manual = QCheckBox(
            f"Tarama kartını manuel kapat ({self.scan_hotkey}: Aç → Aynı eşyada {self.scan_hotkey}: Detay → {self.scan_hotkey}: Kapat)"
            if self.lang == "tr"
            else f"Manual dismiss scan card ({self.scan_hotkey}: Open → {self.scan_hotkey} same item: Details → {self.scan_hotkey}: Close)"
        )
        cb_manual.setChecked(self.overlay_manual_dismiss)
        cb_manual.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_overlay_manual_dismiss, v, "overlay_manual_dismiss")
        )
        c2l.addWidget(cb_manual)

        cb_sec_mon = QCheckBox(
            "Yardımcı pencereleri 2. monitörde aç (Oyun içi F2 kartı & Paragon şeffaf overlay Monitör 1'de kalır)"
            if self.lang == "tr"
            else "Open helper windows on Monitor 2 (In-game F2 card & transparent Paragon overlay stay on Monitor 1)"
        )
        cb_sec_mon.setChecked(self.prefer_secondary_monitor)
        cb_sec_mon.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_prefer_secondary_monitor, v, "prefer_secondary_monitor")
        )
        c2l.addWidget(cb_sec_mon)

        cb_hud = QCheckBox(
            "Oyun üstünde ince mini durum/kısayol şeridi göster (Monitör 1 üst kenar)"
            if self.lang == "tr"
            else "Show ultra-thin mini status/hotkey strip on Monitor 1"
        )
        cb_hud.setChecked(self.show_mini_hud)
        cb_hud.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_show_mini_hud, v, "show_mini_hud")
        )
        c2l.addWidget(cb_hud)

        cb_fg = QCheckBox(tr("tray_diablo_only", self.lang))
        cb_fg.setChecked(self.diablo_only)
        cb_fg.toggled.connect(lambda v: self._call_opt(self._cb_toggle_diablo_only, v, "diablo_only"))
        c2l.addWidget(cb_fg)

        cb_tr = QCheckBox(tr("tray_triage_mode_hk", self.lang, hotkey=self.triage_hotkey))
        cb_tr.setChecked(self.triage_enabled)
        cb_tr.toggled.connect(lambda v: self._call_opt(self._cb_toggle_triage, v, "triage_enabled"))
        c2l.addWidget(cb_tr)

        cb_fc = QCheckBox(tr("tray_triage_full_card", self.lang))
        cb_fc.setChecked(self.triage_full_card)
        cb_fc.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_triage_full_card, v, "triage_full_card")
        )
        c2l.addWidget(cb_fc)

        cb_snd = QCheckBox(tr("tray_triage_sound", self.lang))
        cb_snd.setChecked(self.triage_sound)
        cb_snd.toggled.connect(lambda v: self._call_opt(self._cb_toggle_triage_sound, v, "triage_sound"))
        c2l.addWidget(cb_snd)

        cb_dbg = QCheckBox(tr("tray_debug_caps", self.lang))
        cb_dbg.setChecked(self.debug_captures)
        cb_dbg.toggled.connect(lambda v: self._call_opt(self._cb_toggle_debug, v, "debug_captures"))
        c2l.addWidget(cb_dbg)

        cb_dbg_fail = QCheckBox(tr("tray_auto_save_failed", self.lang))
        cb_dbg_fail.setChecked(self.auto_save_failed_scans)
        cb_dbg_fail.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_auto_save_failed, v, "auto_save_failed_scans")
        )
        c2l.addWidget(cb_dbg_fail)

        dbg_row = QHBoxLayout()
        dbg_row.setSpacing(8)
        n_bundles, n_files = count_debug_bundles(self.debug_dir)
        self._dbg_count_lbl = QLabel(
            f"debug-captures/: {n_bundles} paket ({n_files} dosya)"
            if self.lang == "tr"
            else f"debug-captures/: {n_bundles} bundles ({n_files} files)"
        )
        self._dbg_count_lbl.setStyleSheet("color: #9e9488; font-size: 11px;")
        dbg_row.addWidget(self._dbg_count_lbl, 1)

        b_open_dbg = QPushButton(tr("btn_open_debug_dir", self.lang))
        b_open_dbg.clicked.connect(self._on_open_debug_dir_click)
        dbg_row.addWidget(b_open_dbg)

        b_clr_dbg = QPushButton(tr("btn_clear_debug_dir", self.lang))
        b_clr_dbg.clicked.connect(self._on_clear_debug_dir_click)
        dbg_row.addWidget(b_clr_dbg)
        c2l.addLayout(dbg_row)
        vl.addWidget(c2)

        # Card 2.5: Alerts, Browser Bridge & Windows Startup
        c_sys = QFrame()
        c_sys.setObjectName("card")
        csyl = QVBoxLayout(c_sys)
        csyl.setContentsMargins(16, 14, 16, 14)
        csyl.setSpacing(8)
        sh_sys = QLabel(
            "Bildirimler, Tarayıcı Köprüsü ve Windows"
            if self.lang == "tr"
            else "Alerts, Browser Bridge & Windows"
        )
        sh_sys.setObjectName("sectionTitle")
        csyl.addWidget(sh_sys)

        cb_ev = QCheckBox(tr("tray_event_alerts", self.lang))
        cb_ev.setChecked(self.event_alerts)
        cb_ev.toggled.connect(
            lambda v: self._call_opt(self._cb_toggle_event_alerts, v, "event_alerts")
        )
        csyl.addWidget(cb_ev)

        cb_br = QCheckBox(tr("tray_bridge_enabled", self.lang, port=self.bridge_port))
        cb_br.setChecked(self.bridge_enabled)
        cb_br.toggled.connect(lambda v: self._call_opt(self._cb_toggle_bridge, v, "bridge_enabled"))
        csyl.addWidget(cb_br)

        cb_auto = QCheckBox(tr("tray_autostart", self.lang))
        cb_auto.setChecked(is_autostart_enabled())
        cb_auto.toggled.connect(self._on_autostart_toggle)
        csyl.addWidget(cb_auto)
        vl.addWidget(c_sys)

        # Card 3: Hotkeys & Maintenance
        c3 = QFrame()
        c3.setObjectName("card")
        c3l = QVBoxLayout(c3)
        c3l.setContentsMargins(16, 14, 16, 14)
        c3l.setSpacing(8)
        sh3 = QLabel("Kısayollar ve Bakım" if self.lang == "tr" else "Hotkeys & Maintenance")
        sh3.setObjectName("sectionTitle")
        c3l.addWidget(sh3)

        # Customizable Hotkeys Editor Grid
        hk_grid = QGridLayout()
        hk_grid.setSpacing(6)
        presets = [
            "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
            "Alt+Q", "Alt+W", "Alt+E", "Alt+R", "Alt+D", "Alt+F", "Ctrl+Shift+D", "Ctrl+Shift+T",
        ]
        hk_specs = [
            ("scan", "Eşya Tara / Detay / Kapat" if self.lang == "tr" else "Scan / Details / Close", self.scan_hotkey),
            ("triage", "Oto Çanta Tarama (F3)" if self.lang == "tr" else "Auto Bag Triage", self.triage_hotkey),
            ("skills", "Yetenek Ağacı Paneli" if self.lang == "tr" else "Skill Tree Panel", self.skill_hotkey),
            ("paragon", "Paragon & Glyph Paneli" if self.lang == "tr" else "Paragon & Glyph Panel", self.paragon_hotkey),
            ("next_skill", "+1 Yetenek Puanı" if self.lang == "tr" else "+1 Skill Point", self.next_skill_hotkey),
            ("trade", "1-Tık Pazar Fiyat Bak" if self.lang == "tr" else "1-Click Trade Search", self.trade_hotkey),
        ]
        self._hotkey_inputs: dict[str, QComboBox] = {}
        for i_hk, (hk_key, hk_label, cur_val) in enumerate(hk_specs):
            r_i, c_i = divmod(i_hk, 2)
            lbl_hk = QLabel(hk_label + ":")
            lbl_hk.setStyleSheet("color: #cfc6b9; font-size: 11px;")
            cb_hk = QComboBox()
            cb_hk.setEditable(True)
            cb_hk.setFixedWidth(122)
            for p_val in presets:
                cb_hk.addItem(p_val)
            cb_hk.setCurrentText(cur_val)
            self._hotkey_inputs[hk_key] = cb_hk
            hk_grid.addWidget(lbl_hk, r_i, c_i * 2)
            hk_grid.addWidget(cb_hk, r_i, c_i * 2 + 1)
        c3l.addLayout(hk_grid)

        hk_act_row = QHBoxLayout()
        hk_act_row.setSpacing(8)
        b_apply_hk = QPushButton("Kısayolları Uygula" if self.lang == "tr" else "Apply Hotkeys")
        b_apply_hk.setObjectName("primaryBtn")
        b_apply_hk.clicked.connect(self._on_apply_hotkeys_click)
        hk_act_row.addWidget(b_apply_hk)

        self._hk_status_lbl = QLabel("")
        self._hk_status_lbl.setStyleSheet("color: #9e9488; font-size: 11px;")
        hk_act_row.addWidget(self._hk_status_lbl, 1)
        c3l.addLayout(hk_act_row)

        maint_row = QHBoxLayout()
        maint_row.setSpacing(8)
        rbtn = QPushButton(tr("btn_reset_gear", self.lang))
        rbtn.setObjectName("dangerBtn")
        rbtn.clicked.connect(self._on_reset_gear_click)
        maint_row.addWidget(rbtn)

        cbtn = QPushButton(tr("btn_reset_codex", self.lang))
        cbtn.setObjectName("dangerBtn")
        cbtn.clicked.connect(self._on_reset_codex_click)
        maint_row.addWidget(cbtn)

        dbtn = QPushButton(tr("btn_open_data_dir", self.lang))
        dbtn.clicked.connect(self._on_open_data_dir_click)
        maint_row.addWidget(dbtn)
        maint_row.addStretch(1)
        c3l.addLayout(maint_row)

        data_lbl = QLabel(f"{tr('data_dir_lbl', self.lang)}  <b>{html.escape(str(get_runtime_root()))}</b>")
        data_lbl.setWordWrap(True)
        data_lbl.setStyleSheet("color: #9e9488; font-size: 10.5px;")
        c3l.addWidget(data_lbl)
        vl.addWidget(c3)

        vl.addStretch(1)
        return _scroll_page(inner)

    def _on_apply_hotkeys_click(self) -> None:
        if not hasattr(self, "_hotkey_inputs"):
            return
        mapping = {k: cb.currentText().strip() for k, cb in self._hotkey_inputs.items()}
        if self._cb_update_hotkeys is not None:
            ok, msg = self._cb_update_hotkeys(mapping)
        else:
            ok, msg = True, ("Kısayollar güncellendi." if self.lang == "tr" else "Hotkeys updated.")
        if ok:
            self.scan_hotkey = mapping.get("scan", self.scan_hotkey)
            self.triage_hotkey = mapping.get("triage", self.triage_hotkey)
            self.skill_hotkey = mapping.get("skills", self.skill_hotkey)
            self.paragon_hotkey = mapping.get("paragon", self.paragon_hotkey)
            self.next_skill_hotkey = mapping.get("next_skill", self.next_skill_hotkey)
            self.trade_hotkey = mapping.get("trade", self.trade_hotkey)
            self._hk_status_lbl.setStyleSheet("color: #5fe39d; font-size: 11px;")
        else:
            self._hk_status_lbl.setStyleSheet("color: #ff8b80; font-size: 11px;")
        self._hk_status_lbl.setText(msg)

    def _on_autostart_toggle(self, enabled: bool) -> None:
        ok, err = set_autostart_enabled(enabled)
        if not ok and err:
            QMessageBox.warning(
                self,
                "Windows Başlangıç" if self.lang == "tr" else "Windows Startup",
                err,
            )

    def _on_reset_codex_click(self) -> None:
        if self._cb_reset_codex is not None:
            self._cb_reset_codex()

    def _on_open_debug_dir_click(self) -> None:
        if self._cb_open_debug_dir is not None:
            self._cb_open_debug_dir()
            return
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(self.debug_dir))  # type: ignore[attr-defined]
        else:
            webbrowser.open(self.debug_dir.as_uri())

    def _on_open_data_dir_click(self) -> None:
        root = get_runtime_root()
        root.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(root))  # type: ignore[attr-defined]
        else:
            webbrowser.open(root.as_uri())

    def _on_clear_debug_dir_click(self) -> None:
        clear_debug_dir(self.debug_dir)
        n_b, n_f = count_debug_bundles(self.debug_dir)
        if hasattr(self, "_dbg_count_lbl"):
            self._dbg_count_lbl.setText(
                f"debug-captures/: {n_b} paket ({n_f} dosya)"
                if self.lang == "tr"
                else f"debug-captures/: {n_b} bundles ({n_f} files)"
            )

    def _on_engine_pick(self, engine_key: str) -> None:
        self.engine_name = str(engine_key)
        if self._cb_set_engine is not None:
            self._cb_set_engine(self.engine_name)

    def _on_ocr_lang_pick(self, code: str) -> None:
        clean = code if code in ("en", "tr") else "en"
        if clean == self.game_ocr_language:
            return
        self.game_ocr_language = clean
        if self._cb_set_game_ocr_language is not None:
            self._cb_set_game_ocr_language(clean)

    def _on_open_onboarding_click(self) -> None:
        if self._cb_open_onboarding is not None:
            self._cb_open_onboarding()

    def _call_opt(self, cb: Callable[[bool], None] | None, val: bool, attr: str) -> None:
        setattr(self, attr, val)
        if cb is not None:
            cb(val)

    def _on_reset_gear_click(self) -> None:
        if self._cb_reset_gear is not None:
            self._cb_reset_gear()
        elif self.active_build is not None:
            self.ledger.clear_build(self.active_build.id, character=self.active_character)
        self._build_ui()

    def _on_boss_mat_changed(self, key: str, value: int) -> None:
        self.progress.set_boss_mat_count(key, value)
        self._refresh_boss_calc_summary()

    def _refresh_boss_calc_summary(self) -> None:
        if not hasattr(self, "_boss_calc_out"):
            return
        counts = {k: sp.value() for k, sp in self._boss_mat_spins.items()}
        summ = calculate_boss_runs(counts)
        lair_bits = " • ".join(f"{boss}: <b>{runs}</b>" for boss, runs in summ.lair_runs_by_boss.items())
        if self.lang == "tr":
            html_out = (
                f"<b>Solo Lair Turları ({summ.total_lair_runs}):</b> {lair_bits}<br>"
                f"<b>Tahmini Pinnacle Turları ({summ.total_pinnacle_runs}):</b> "
                f"Duriel <b>{summ.estimated_duriel_runs}</b> • Andariel <b>{summ.estimated_andariel_runs}</b> • "
                f"Doğrudan Anahtar <b>{summ.direct_pinnacle_runs}</b><br>"
                f"<span style='color:#5fe39d;'><b>4 Kişilik Parti Rotasyonu (×4):</b> Toplam <b>{summ.party_4p_equivalent_runs}</b> Boss kesimi!</span>"
            )
        else:
            html_out = (
                f"<b>Solo Lair Runs ({summ.total_lair_runs}):</b> {lair_bits}<br>"
                f"<b>Estimated Pinnacle Runs ({summ.total_pinnacle_runs}):</b> "
                f"Duriel <b>{summ.estimated_duriel_runs}</b> • Andariel <b>{summ.estimated_andariel_runs}</b> • "
                f"Direct Keys <b>{summ.direct_pinnacle_runs}</b><br>"
                f"<span style='color:#5fe39d;'><b>4-Player Party Rotation (×4):</b> <b>{summ.party_4p_equivalent_runs}</b> total Boss kills!</span>"
            )
        self._boss_calc_out.setText(html_out)
