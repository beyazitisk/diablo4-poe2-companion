from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from d4companion.builds import BuildProfile, ImportResult, load_build_profile
from d4companion.data import DlcConfig
from d4companion.i18n import tr
from d4companion.live import (
    DEFAULT_BRIDGE_PORT,
    HoverIdleWatcher,
    LocalImportBridge,
    Win32HotkeyListener,
    capture_screen,
    compute_crop_fingerprint,
    enable_dpi_awareness,
    fetch_world_event_status,
    is_diablo_foreground,
    play_triage_chime,
)
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.overlay.paragon_helper import ParagonHelperWindow
from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.parsing import CharacterStatsSnapshot, scan_character_stats_image
from d4companion.paths import get_builds_dir, get_runtime_root
from d4companion.pipeline import ScanResult, TooltipScanner
from d4companion.state import CodexTracker, GearLedger, ProgressStore, TownChecklist, UserSettings

_DEFAULT_BUILDS_DIR = get_builds_dir()
_DEFAULT_DEBUG_DIR = get_runtime_root() / "debug-captures"


def _create_tray_icon() -> QIcon:
    """Programmatically draw a crisp dark crimson/gold Diablo-themed D4 tray icon."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#161311"))
    painter.setPen(QPen(QColor("#cfa254"), 4))
    painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
    painter.setPen(QColor("#d93829"))
    font = QFont("Segoe UI", 24, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "D4")
    painter.end()
    return QIcon(pix)


def discover_builds(builds_dir: Path) -> list[tuple[Path, BuildProfile]]:
    profiles: list[tuple[Path, BuildProfile]] = []
    if not builds_dir.exists():
        return profiles
    for path in sorted(
        list(builds_dir.glob("*.yaml"))
        + list(builds_dir.glob("*.yml"))
        + list(builds_dir.glob("*.json"))
    ):
        try:
            profiles.append((path, load_build_profile(path)))
        except Exception:
            continue
    return profiles


class _ScanSignals(QObject):
    hotkey_pressed = Signal()
    triage_hotkey_pressed = Signal()
    skill_hotkey_pressed = Signal()
    paragon_hotkey_pressed = Signal()
    triage_triggered = Signal()
    bridge_build_imported = Signal(object)  # ImportResult from localhost bookmarklet bridge
    scan_completed = Signal(object, object, object, bool)  # (ScanResult, anchor_rect, monitor_origin, is_triage)
    notice_ready = Signal(str, str)


class CompanionController:
    """Coordinates hotkeys (F2/F3/F4/F5), scanner, GearLedger, CodexTracker, Bridge, Control Center, Panels & Tray."""

    def __init__(
        self,
        app: QApplication,
        builds_dir: Path = _DEFAULT_BUILDS_DIR,
        initial_build_path: Path | None = None,
        initial_stage: str | None = None,
        engine: str = "winrt",
        hotkey: str = "F2",
        triage_hotkey: str = "F3",
        skill_hotkey: str = "F4",
        paragon_hotkey: str = "F5",
        diablo_only: bool = True,
        hide_ms: int = 6500,
        debug_captures: bool = False,
        triage_sound: bool = True,
        owns_dlc: bool = False,
        dlc_config: DlcConfig | None = None,
        lang: str | None = None,
        ledger_path: Path | None = None,
    ) -> None:
        self.app = app
        self.builds_dir = builds_dir
        self.engine_name = engine
        self.hotkey_spec = hotkey
        self.triage_hotkey_spec = triage_hotkey
        self.skill_hotkey_spec = skill_hotkey
        self.paragon_hotkey_spec = paragon_hotkey
        self.diablo_only = diablo_only
        self.hide_ms = hide_ms
        self.debug_captures = debug_captures
        self.triage_enabled = False
        self.triage_sound = triage_sound

        self.settings = UserSettings.load()
        if dlc_config is not None:
            self.settings.vessel_of_hatred = dlc_config.vessel_of_hatred
            self.settings.lord_of_hatred = dlc_config.lord_of_hatred
        elif owns_dlc:
            self.settings.vessel_of_hatred = True
            self.settings.lord_of_hatred = True
        if lang in ("en", "tr"):
            self.settings.language = lang
            self.settings.save()

        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self.lang = self.settings.language
        self.active_character = self.settings.active_character or "Default"
        self.triage_full_card = bool(self.settings.triage_full_card)
        self.event_alerts = bool(self.settings.event_alerts)
        self.bridge_enabled = bool(self.settings.bridge_enabled)
        self.bridge_port = int(self.settings.bridge_port or DEFAULT_BRIDGE_PORT)

        self._scan_lock = threading.Lock()
        self._scanner_lock = threading.Lock()
        self._scanner: TooltipScanner | None = None
        self._last_triage_fp: str | None = None
        self._last_event_alert_key: str | None = None
        self._control_center: ControlCenterDialog | None = None

        self.ledger = GearLedger(ledger_path) if ledger_path is not None else GearLedger()
        self.codex = CodexTracker()
        self.progress = ProgressStore()
        self.town_checklist = TownChecklist()
        self.builds = discover_builds(builds_dir)
        self._base_build: BuildProfile | None = None
        self.active_stage: str | None = initial_stage
        self.active_build: BuildProfile | None = None

        if initial_build_path is not None:
            self._base_build = load_build_profile(initial_build_path)
        elif self.builds:
            self._base_build = self.builds[0][1]
        self._resolve_active_build()

        self.signals = _ScanSignals()
        self.overlay = OverlayCard(hotkey_label=hotkey, lang=self.lang)
        self.skill_helper = SkillTreeHelperWindow(
            progress=self.progress, dlc_config=self.dlc_config, lang=self.lang
        )
        self.paragon_helper = ParagonHelperWindow(progress=self.progress, lang=self.lang)

        self.signals.hotkey_pressed.connect(lambda: self.trigger_scan(is_triage=False))
        self.signals.triage_hotkey_pressed.connect(self._on_triage_hotkey)
        self.signals.skill_hotkey_pressed.connect(self.toggle_skill_helper)
        self.signals.paragon_hotkey_pressed.connect(self.toggle_paragon_helper)
        self.signals.triage_triggered.connect(lambda: self.trigger_scan(is_triage=True))
        self.signals.bridge_build_imported.connect(self._on_bridge_imported)
        self.signals.scan_completed.connect(self._on_scan_completed)
        self.signals.notice_ready.connect(self._on_notice)

        self._tray_menu = QMenu()
        self._tray_menu.setStyleSheet(DESKTOP_THEME_QSS)
        self.tray = QSystemTrayIcon(_create_tray_icon(), self.app)
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        self.tray.show()

        self.hotkey_listener = Win32HotkeyListener(
            hotkey_spec=hotkey,
            on_trigger=self.signals.hotkey_pressed.emit,
            hotkey_id=1,
        )
        self.skill_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=skill_hotkey,
            on_trigger=self.signals.skill_hotkey_pressed.emit,
            hotkey_id=2,
        )
        self.paragon_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=paragon_hotkey,
            on_trigger=self.signals.paragon_hotkey_pressed.emit,
            hotkey_id=3,
        )
        self.triage_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=triage_hotkey,
            on_trigger=self.signals.triage_hotkey_pressed.emit,
            hotkey_id=4,
        )
        self.hover_watcher = HoverIdleWatcher(
            on_idle_hover=self.signals.triage_triggered.emit,
            idle_ms=420,
            diablo_only=diablo_only,
        )
        self.local_bridge = LocalImportBridge(
            builds_dir=self.builds_dir,
            on_imported=self.signals.bridge_build_imported.emit,
            port=self.bridge_port,
        )
        self._event_timer = QTimer()
        self._event_timer.timeout.connect(self._refresh_event_tooltip)
        self._event_timer.start(60_000)
        self._refresh_event_tooltip()

    def _resolve_active_build(self) -> None:
        if self._base_build is None:
            self.active_build = None
            return
        if self.active_stage and self.active_stage in self._base_build.stages:
            self.active_build = self._base_build.with_stage(self.active_stage)
        else:
            self.active_stage = None
            self.active_build = self._base_build

    def _get_scanner(self) -> TooltipScanner:
        with self._scanner_lock:
            expected_name = "winrt" if self.engine_name == "winrt" else "rapidocr_d4"
            if self._scanner is None or self._scanner.backend.name != expected_name:
                self._scanner = TooltipScanner(
                    engine=self.engine_name,
                    ledger=self.ledger,
                    codex_tracker=self.codex,
                )
            return self._scanner

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_control_center(initial_page=0)

    def _rebuild_tray_menu(self) -> None:
        """Build a clean, disciplined 6-group hierarchical tray menu localized in TR or EN."""
        m = self._tray_menu
        m.clear()
        lang = self.lang

        # 0. Informative status header (disabled)
        b_name = self.active_build.name if self.active_build else ("Build yok" if lang == "tr" else "No build")
        st_tag = f" [{self.active_build.stage_label}]" if (self.active_build and self.active_build.stage_label) else ""
        hdr1 = QAction(f"D4 Companion  •  {b_name}{st_tag}", m)
        hdr1.setEnabled(False)
        m.addAction(hdr1)

        ev_short = fetch_world_event_status(allow_network=False).format_short(lang=lang)
        hdr2 = QAction(f"{self.dlc_config.label(lang)}  •  {ev_short.split('•')[0].strip()}", m)
        hdr2.setEnabled(False)
        m.addAction(hdr2)
        m.addSeparator()

        # 1. Unified Control Center (Primary action)
        act_cc = QAction(tr("tray_open_hub", lang), m)
        f_bold = act_cc.font()
        f_bold.setBold(True)
        act_cc.setFont(f_bold)
        act_cc.triggered.connect(lambda: self.open_control_center(initial_page=0))
        m.addAction(act_cc)

        # 2. Scan Hovered Item (F2)
        act_scan = QAction(tr("tray_scan_now", lang, hotkey=self.hotkey_spec), m)
        act_scan.triggered.connect(lambda: self.trigger_scan(ignore_fg_gate=True, is_triage=False))
        m.addAction(act_scan)

        # 3. In-Game Panels submenu
        panels_menu = m.addMenu(tr("tray_overlays", lang))
        panels_menu.setStyleSheet(DESKTOP_THEME_QSS)
        act_sk = QAction(tr("tray_skill_helper", lang, hotkey=self.skill_hotkey_spec), panels_menu)
        act_sk.triggered.connect(self.toggle_skill_helper)
        panels_menu.addAction(act_sk)

        act_pg = QAction(tr("tray_paragon_helper", lang, hotkey=self.paragon_hotkey_spec), panels_menu)
        act_pg.triggered.connect(self.toggle_paragon_helper)
        panels_menu.addAction(act_pg)

        panels_menu.addSeparator()
        act_hide = QAction(tr("tray_hide_overlay", lang), panels_menu)
        act_hide.triggered.connect(self.overlay.hide)
        panels_menu.addAction(act_hide)

        # 4. Quick Switch submenu (Build, Stage, Auto-Scan, World Events)
        quick_menu = m.addMenu(tr("tray_quick_switch", lang))
        quick_menu.setStyleSheet(DESKTOP_THEME_QSS)

        build_sub = quick_menu.addMenu(tr("tray_active_build", lang))
        build_sub.setStyleSheet(DESKTOP_THEME_QSS)
        self.builds = discover_builds(self.builds_dir)
        b_group = QActionGroup(build_sub)
        b_group.setExclusive(True)
        for _path, prof in self.builds:
            act = QAction(f"{prof.name} ({prof.class_name})", build_sub, checkable=True)
            act.setChecked(self._base_build is not None and self._base_build.id == prof.id)
            act.triggered.connect(lambda _=False, p=prof: self._set_active_build(p))
            b_group.addAction(act)
            build_sub.addAction(act)
        build_sub.addSeparator()
        act_reload = QAction(tr("tray_reload_builds", lang), build_sub)
        act_reload.triggered.connect(self._rebuild_tray_menu)
        build_sub.addAction(act_reload)

        stage_sub = quick_menu.addMenu(tr("tray_build_stage", lang))
        stage_sub.setStyleSheet(DESKTOP_THEME_QSS)
        s_group = QActionGroup(stage_sub)
        s_group.setExclusive(True)
        act_def = QAction(tr("tray_stage_default", lang), stage_sub, checkable=True)
        act_def.setChecked(self.active_stage is None)
        act_def.triggered.connect(lambda _=False: self._set_stage(None))
        s_group.addAction(act_def)
        stage_sub.addAction(act_def)
        if self._base_build is not None and self._base_build.stages:
            stage_sub.addSeparator()
            for sid, st in self._base_build.stages.items():
                act = QAction(st.label, stage_sub, checkable=True)
                act.setChecked(self.active_stage == sid)
                act.triggered.connect(lambda _=False, s=sid: self._set_stage(s))
                s_group.addAction(act)
                stage_sub.addAction(act)

        quick_menu.addSeparator()
        act_triage = QAction(
            tr("tray_triage_mode_hk", lang, hotkey=self.triage_hotkey_spec),
            quick_menu,
            checkable=True,
        )
        act_triage.setChecked(self.triage_enabled)
        act_triage.toggled.connect(self._toggle_triage_mode)
        quick_menu.addAction(act_triage)

        act_ev = QAction(tr("tray_world_events", lang), quick_menu)
        act_ev.triggered.connect(self._show_world_events_notice)
        quick_menu.addAction(act_ev)

        # 5. Settings submenu (ALL preferences tucked cleanly in one place)
        set_menu = m.addMenu(tr("tray_settings", lang))
        set_menu.setStyleSheet(DESKTOP_THEME_QSS)

        lang_sub = set_menu.addMenu(tr("tray_language", lang))
        lang_sub.setStyleSheet(DESKTOP_THEME_QSS)
        l_grp = QActionGroup(lang_sub)
        l_grp.setExclusive(True)
        for code, label in (("tr", "Türkçe"), ("en", "English")):
            al = QAction(label, lang_sub, checkable=True)
            al.setChecked(self.lang == code)
            al.triggered.connect(lambda _=False, c=code: self._set_language(c))
            l_grp.addAction(al)
            lang_sub.addAction(al)

        dlc_sub = set_menu.addMenu(tr("tray_dlc", lang))
        dlc_sub.setStyleSheet(DESKTOP_THEME_QSS)
        act_voh = QAction(tr("tray_dlc_voh", lang), dlc_sub, checkable=True)
        act_voh.setChecked(self.dlc_config.vessel_of_hatred)
        act_voh.toggled.connect(self._toggle_voh)
        dlc_sub.addAction(act_voh)

        act_loh = QAction(tr("tray_dlc_loh", lang), dlc_sub, checkable=True)
        act_loh.setChecked(self.dlc_config.lord_of_hatred)
        act_loh.toggled.connect(self._toggle_loh)
        dlc_sub.addAction(act_loh)

        eng_sub = set_menu.addMenu(tr("tray_ocr_engine", lang))
        eng_sub.setStyleSheet(DESKTOP_THEME_QSS)
        e_grp = QActionGroup(eng_sub)
        e_grp.setExclusive(True)
        for key, label in (
            ("winrt", "WinRT (~75 ms)"),
            ("rapidocr", "RapidOCR D4 ONNX (100%)"),
        ):
            ae = QAction(label, eng_sub, checkable=True)
            ae.setChecked(self.engine_name == key)
            ae.triggered.connect(lambda _=False, k=key: self._set_engine(k))
            e_grp.addAction(ae)
            eng_sub.addAction(ae)

        set_menu.addSeparator()
        act_fg = QAction(tr("tray_diablo_only", lang), set_menu, checkable=True)
        act_fg.setChecked(self.diablo_only)
        act_fg.toggled.connect(self._toggle_diablo_only)
        set_menu.addAction(act_fg)

        act_snd = QAction(tr("tray_triage_sound", lang), set_menu, checkable=True)
        act_snd.setChecked(self.triage_sound)
        act_snd.toggled.connect(lambda v: setattr(self, "triage_sound", v))
        set_menu.addAction(act_snd)

        act_dbg = QAction(tr("tray_debug_caps", lang), set_menu, checkable=True)
        act_dbg.setChecked(self.debug_captures)
        act_dbg.toggled.connect(lambda v: setattr(self, "debug_captures", v))
        set_menu.addAction(act_dbg)

        set_menu.addSeparator()
        act_rst = QAction(tr("tray_reset_gear", lang), set_menu)
        act_rst.triggered.connect(self._reset_equipped_gear)
        set_menu.addAction(act_rst)

        m.addSeparator()

        # 6. Quit
        act_quit = QAction(tr("tray_quit", lang), m)
        act_quit.triggered.connect(self.shutdown)
        m.addAction(act_quit)

    def _refresh_helpers(self) -> None:
        if self.skill_helper.isVisible():
            self.skill_helper.set_context(self.active_build, self.dlc_config, self.lang)
        if self.paragon_helper.isVisible():
            self.paragon_helper.set_context(self.active_build, self.lang)

    def open_control_center(self, initial_page: int = 0) -> None:
        dlg = ControlCenterDialog(
            builds_dir=self.builds_dir,
            active_build=self.active_build,
            dlc_config=self.dlc_config,
            progress=self.progress,
            ledger=self.ledger,
            town_checklist=self.town_checklist,
            lang=self.lang,
            torment_tier=self.settings.torment_tier,
            engine_name=self.engine_name,
            diablo_only=self.diablo_only,
            triage_enabled=self.triage_enabled,
            triage_sound=self.triage_sound,
            debug_captures=self.debug_captures,
            active_character=self.active_character,
            triage_full_card=self.triage_full_card,
            event_alerts=self.event_alerts,
            bridge_enabled=self.bridge_enabled,
            bridge_port=self.bridge_port,
            bridge_running=self.local_bridge.is_running,
            triage_hotkey=self.triage_hotkey_spec,
            initial_page=initial_page,
            on_activate_build=self._set_active_build,
            on_set_character=self._set_character,
            on_toggle_voh=self._toggle_voh,
            on_toggle_loh=self._toggle_loh,
            on_set_language=self._set_language,
            on_set_engine=self._set_engine,
            on_toggle_diablo_only=self._toggle_diablo_only,
            on_toggle_triage=self._toggle_triage_mode,
            on_toggle_triage_full_card=self._toggle_triage_full_card,
            on_toggle_triage_sound=lambda v: setattr(self, "triage_sound", v),
            on_toggle_event_alerts=self._toggle_event_alerts,
            on_toggle_bridge=self._toggle_bridge,
            on_toggle_debug=lambda v: setattr(self, "debug_captures", v),
            on_reset_gear=self._reset_equipped_gear,
            on_reset_codex=self._reset_codex,
            on_scan_stats_c=self.scan_character_stats_live,
            on_open_skills=self.toggle_skill_helper,
            on_open_paragon=self.toggle_paragon_helper,
        )
        self._control_center = dlg
        dlg.exec()
        self._control_center = None
        self._rebuild_tray_menu()

    def toggle_skill_helper(self) -> None:
        if self.skill_helper.isVisible():
            self.skill_helper.hide()
        else:
            self.skill_helper.set_context(self.active_build, self.dlc_config, self.lang)
            self.skill_helper.show()
            self.skill_helper.raise_()

    def toggle_paragon_helper(self) -> None:
        if self.paragon_helper.isVisible():
            self.paragon_helper.hide()
        else:
            self.paragon_helper.set_context(self.active_build, self.lang)
            self.paragon_helper.show()
            self.paragon_helper.raise_()

    def _set_active_build(self, profile: BuildProfile) -> None:
        self._base_build = profile
        self.active_stage = None
        self._resolve_active_build()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        self.overlay.show_notice(
            tr("notice_build_switched", self.lang),
            f"{profile.name} ({profile.class_name})",
            duration_ms=2200,
        )

    def _set_stage(self, stage_id: str | None) -> None:
        self.active_stage = stage_id
        self._resolve_active_build()
        self._rebuild_tray_menu()
        label = (
            self.active_build.stage_label
            if (self.active_build and self.active_build.stage_label)
            else tr("tray_stage_default", self.lang)
        )
        self.overlay.show_notice(
            tr("notice_stage_switched", self.lang),
            tr("notice_stage_body", self.lang, stage=label),
            duration_ms=2200,
        )

    def _set_engine(self, engine: str) -> None:
        self.engine_name = engine
        self._rebuild_tray_menu()
        self.overlay.show_notice(tr("notice_engine_switched", self.lang), engine, duration_ms=1800)

    def _toggle_diablo_only(self, checked: bool) -> None:
        self.diablo_only = checked
        self.hover_watcher.diablo_only = checked
        self._rebuild_tray_menu()

    def _toggle_triage_mode(self, enabled: bool) -> None:
        self.triage_enabled = enabled
        self._last_triage_fp = None
        self._rebuild_tray_menu()
        if enabled:
            self.hover_watcher.start()
            self.overlay.show_notice(
                tr("notice_triage_on", self.lang),
                tr("notice_triage_on_body", self.lang),
                duration_ms=2800,
            )
        else:
            self.hover_watcher.stop()
            self.overlay.show_notice(
                tr("notice_triage_off", self.lang),
                tr("notice_triage_off_body", self.lang, hotkey=self.hotkey_spec),
                duration_ms=2000,
            )

    def _toggle_voh(self, enabled: bool) -> None:
        self.settings.vessel_of_hatred = enabled
        self.settings.save()
        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self._rebuild_tray_menu()
        self._refresh_helpers()
        self.overlay.show_notice(
            tr("notice_dlc_updated", self.lang),
            self.dlc_config.label(self.lang),
            duration_ms=2400,
        )

    def _toggle_loh(self, enabled: bool) -> None:
        self.settings.lord_of_hatred = enabled
        self.settings.save()
        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self._rebuild_tray_menu()
        self._refresh_helpers()
        self.overlay.show_notice(
            tr("notice_dlc_updated", self.lang),
            self.dlc_config.label(self.lang),
            duration_ms=2400,
        )

    def _set_language(self, code: str) -> None:
        self.lang = code
        self.overlay.lang = code
        self.settings.language = code
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        self._refresh_event_tooltip()
        self.overlay.show_notice(
            tr("notice_lang_title", self.lang),
            tr("notice_lang_body", self.lang),
            duration_ms=2400,
        )

    def _on_triage_hotkey(self) -> None:
        self._toggle_triage_mode(not self.triage_enabled)

    def _toggle_triage_full_card(self, enabled: bool) -> None:
        self.triage_full_card = enabled
        self.settings.triage_full_card = enabled
        self.settings.save()

    def _toggle_event_alerts(self, enabled: bool) -> None:
        self.event_alerts = enabled
        self.settings.event_alerts = enabled
        self.settings.save()

    def _toggle_bridge(self, enabled: bool) -> None:
        self.bridge_enabled = enabled
        self.settings.bridge_enabled = enabled
        self.settings.save()
        if enabled:
            self.local_bridge.start()
        else:
            self.local_bridge.stop()

    def _set_character(self, name: str) -> None:
        clean = (name or "Default").strip() or "Default"
        self.active_character = clean
        self.settings.active_character = clean
        self.settings.save()

    def _reset_codex(self) -> None:
        self.codex.clear()
        self.overlay.show_notice(
            tr("notice_codex_cleared", self.lang),
            tr("notice_codex_cleared_body", self.lang),
            duration_ms=2200,
        )

    def _on_bridge_imported(self, res: ImportResult) -> None:
        if not res.success or res.profile is None:
            return
        self._set_active_build(res.profile)
        self.overlay.show_notice(
            tr("notice_bridge_imported", self.lang),
            f"{res.profile.name} ({len(res.profile.slots)} slot)",
            duration_ms=3400,
        )
        if self._control_center is not None:
            self._control_center.active_build = res.profile
            self._control_center._refresh_builds_list(select_id=res.profile.id)

    def scan_character_stats_live(self) -> CharacterStatsSnapshot | None:
        """Capture the screen and OCR Diablo IV's 'C' -> Stats & Materials panel."""
        try:
            frame = capture_screen(target_foreground=False)
            scanner = self._get_scanner()
            return scan_character_stats_image(frame.image_bgr, scanner.backend)
        except Exception:
            return None

    def _reset_equipped_gear(self) -> None:
        if self.active_build is not None:
            self.ledger.clear_build(self.active_build.id, character=self.active_character)
            self.overlay.show_notice(
                tr("notice_gear_cleared", self.lang),
                tr("notice_gear_cleared_body", self.lang, build=self.active_build.name),
                duration_ms=2200,
            )

    def _refresh_event_tooltip(self) -> None:
        try:
            st = fetch_world_event_status(allow_network=False)
            self.tray.setToolTip(f"Diablo IV Build Companion\n{st.format_short(lang=self.lang)}")
            if self.event_alerts:
                if not st.helltide_active and 0 < st.helltide_seconds_left <= 300:
                    key = f"ht_{time.strftime('%Y%m%d%H')}"
                    if key != self._last_event_alert_key:
                        self._last_event_alert_key = key
                        mins = max(1, (st.helltide_seconds_left + 59) // 60)
                        body = (
                            f"Yeni Helltide ~{mins} dk içinde başlıyor!"
                            if self.lang == "tr"
                            else f"Next Helltide begins in ~{mins} min!"
                        )
                        self.overlay.show_notice(
                            tr("notice_event_helltide_soon", self.lang), body, duration_ms=4200
                        )
                elif st.world_boss_seconds_left is not None and 0 < st.world_boss_seconds_left <= 600:
                    key = f"wb_{time.strftime('%Y%m%d%H')}"
                    if key != self._last_event_alert_key:
                        self._last_event_alert_key = key
                        mins = max(1, (st.world_boss_seconds_left + 59) // 60)
                        boss = st.world_boss_name or "World Boss"
                        body = (
                            f"{boss} ~{mins} dk içinde çıkacak!"
                            if self.lang == "tr"
                            else f"{boss} spawns in ~{mins} min!"
                        )
                        self.overlay.show_notice(
                            tr("notice_event_boss_soon", self.lang), body, duration_ms=4500
                        )
        except Exception:
            pass

    def _show_world_events_notice(self) -> None:
        def _worker() -> None:
            st = fetch_world_event_status(allow_network=True, timeout_s=2.5)
            self.signals.notice_ready.emit(
                tr("notice_events_title", self.lang),
                st.format_short(lang=self.lang),
            )

        threading.Thread(target=_worker, name="world-events-fetch", daemon=True).start()

    def start(self) -> None:
        threading.Thread(target=self._get_scanner, name="ocr-warmup", daemon=True).start()
        ok = self.hotkey_listener.start()
        self.triage_hotkey_listener.start()
        self.skill_hotkey_listener.start()
        self.paragon_hotkey_listener.start()
        if self.bridge_enabled:
            self.local_bridge.start()
        if ok:
            build_label = self.active_build.name if self.active_build else "—"
            stage_txt = (
                f" [{self.active_build.stage_label}]"
                if (self.active_build and self.active_build.stage_label)
                else ""
            )
            self.overlay.show_notice(
                tr("notice_ready_title", self.lang),
                tr(
                    "notice_ready_body",
                    self.lang,
                    f2=self.hotkey_spec,
                    f3=self.triage_hotkey_spec,
                    f4=self.skill_hotkey_spec,
                    f5=self.paragon_hotkey_spec,
                    build=f"{build_label}{stage_txt}",
                    dlc=self.dlc_config.label(self.lang),
                ),
                duration_ms=3600,
            )
        else:
            self.overlay.show_notice(
                tr("notice_hotkey_err", self.lang),
                self.hotkey_listener.error or f"Could not bind {self.hotkey_spec}.",
                duration_ms=4500,
            )

    def trigger_scan(self, ignore_fg_gate: bool = False, is_triage: bool = False) -> None:
        if self.diablo_only and not ignore_fg_gate and not is_diablo_foreground():
            return
        if not self._scan_lock.acquire(blocking=False):
            return
        threading.Thread(
            target=self._scan_worker, args=(is_triage,), name="d4-scan-worker", daemon=True
        ).start()

    def _scan_worker(self, is_triage: bool) -> None:
        try:
            t0 = time.perf_counter()
            frame = capture_screen(
                target_foreground=True,
                debug_dir=_DEFAULT_DEBUG_DIR if (self.debug_captures and not is_triage) else None,
            )
            scanner = self._get_scanner()

            if is_triage:
                from d4companion.detection import detect_tooltips

                det_quick = detect_tooltips(
                    frame.image_bgr, mode="fullscreen", cursor_pos=frame.cursor_pos, max_tooltips=1
                )
                if not det_quick.found or det_quick.primary is None:
                    return
                fp = compute_crop_fingerprint(det_quick.primary.crop)
                if fp == self._last_triage_fp:
                    return
                self._last_triage_fp = fp

            res = scanner.scan_image(
                frame.image_bgr,
                mode="fullscreen",
                cursor_pos=frame.cursor_pos,
                max_tooltips=2,
                build=self.active_build,
                ledger=self.ledger,
                codex_tracker=self.codex,
                character=self.active_character,
                dlc_config=self.dlc_config,
                lang=self.lang,
            )
            res.total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            anchor_rect = None
            if res.detection and res.detection.tooltips:
                xs1 = [t.box.x1 for t in res.detection.tooltips]
                ys1 = [t.box.y1 for t in res.detection.tooltips]
                xs2 = [t.box.x2 for t in res.detection.tooltips]
                ys2 = [t.box.y2 for t in res.detection.tooltips]
                anchor_rect = (min(xs1), min(ys1), max(xs2), max(ys2))

            self.signals.scan_completed.emit(
                res, anchor_rect, (frame.monitor_left, frame.monitor_top), is_triage
            )
        except Exception as exc:
            if not is_triage:
                self.signals.notice_ready.emit("Tarama Hatası" if self.lang == "tr" else "Scan Error", str(exc))
        finally:
            self._scan_lock.release()

    def _on_scan_completed(
        self,
        res: ScanResult,
        anchor_rect: tuple[int, int, int, int] | None,
        monitor_origin: tuple[int, int],
        is_triage: bool,
    ) -> None:
        if not res.found or not res.items:
            if not is_triage:
                self.overlay.show_notice(
                    tr("notice_no_tooltip_title", self.lang),
                    tr("notice_no_tooltip_body", self.lang, hotkey=self.hotkey_spec),
                    duration_ms=2000,
                )
            return

        if res.is_compare_view and len(res.evaluations) == 2 and not is_triage:
            eq_tag = tr("tag_equipped", self.lang)
            new_tag = tr("tag_new_item", self.lang)
            left_tag = eq_tag if res.items[0].is_equipped else new_tag
            right_tag = eq_tag if res.items[1].is_equipped else new_tag
            if left_tag == right_tag:
                left_tag, right_tag = tr("tag_left", self.lang), tr("tag_right", self.lang)
            self.overlay.show_compare_evaluation(
                left_ev=res.evaluations[0],
                right_ev=res.evaluations[1],
                comparison=res.comparison,
                elapsed_ms=res.total_ms,
                anchor_rect=anchor_rect,
                monitor_origin=monitor_origin,
                duration_ms=max(self.hide_ms, 8000),
                left_tag=left_tag,
                right_tag=right_tag,
            )
            return

        if res.primary_evaluation is not None:
            ev = res.primary_evaluation
            self.town_checklist.record_evaluation(ev)
            if is_triage:
                if self.triage_sound:
                    chime_verdict = (
                        "KEEP"
                        if (ev.trade_alert is not None or ev.codex_upgrade is not None)
                        else ev.verdict
                    )
                    play_triage_chime(chime_verdict)
                if self.triage_full_card:
                    self.overlay.show_evaluation(
                        ev,
                        elapsed_ms=res.total_ms,
                        anchor_rect=anchor_rect,
                        monitor_origin=monitor_origin,
                        duration_ms=4500,
                    )
                else:
                    self.overlay.show_triage_pill(
                        ev,
                        elapsed_ms=res.total_ms,
                        anchor_rect=anchor_rect,
                        monitor_origin=monitor_origin,
                        duration_ms=3500,
                    )
            else:
                self.overlay.show_evaluation(
                    ev,
                    elapsed_ms=res.total_ms,
                    anchor_rect=anchor_rect,
                    monitor_origin=monitor_origin,
                    duration_ms=self.hide_ms,
                )
        else:
            item = res.items[0]
            self.overlay.show_notice(
                f"{item.name}",
                f"Aktif build seçilmedi ({len(item.affixes)} stat, {res.total_ms:.0f} ms)."
                if self.lang == "tr"
                else f"No build selected ({len(item.affixes)} affixes, {res.total_ms:.0f} ms).",
                duration_ms=self.hide_ms,
            )

    def _on_notice(self, title: str, detail: str) -> None:
        self.overlay.show_notice(title, detail, duration_ms=3000)

    def shutdown(self) -> None:
        self._event_timer.stop()
        self.local_bridge.stop()
        self.hover_watcher.stop()
        self.hotkey_listener.stop()
        self.triage_hotkey_listener.stop()
        self.skill_hotkey_listener.stop()
        self.paragon_hotkey_listener.stop()
        self.skill_helper.hide()
        self.paragon_helper.hide()
        self.overlay.hide()
        self.tray.hide()
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    enable_dpi_awareness()
    parser = argparse.ArgumentParser(
        prog="d4companion-overlay",
        description="Diablo IV Build Companion live capture & click-through in-game overlay.",
    )
    parser.add_argument("--build", type=Path, default=None, help="Path to active YAML/JSON build profile.")
    parser.add_argument("--stage", default=None, help="Optional build stage (e.g. starter, ancestral, endgame).")
    parser.add_argument("--builds-dir", type=Path, default=_DEFAULT_BUILDS_DIR, help="Directory of build profiles.")
    parser.add_argument("--engine", choices=("winrt", "rapidocr"), default="winrt", help="OCR backend (default: winrt).")
    parser.add_argument("--hotkey", default="F2", help="Global scan hotkey (default: F2).")
    parser.add_argument("--triage-hotkey", default="F3", help="Global Auto-Scan (Town Triage) toggle hotkey (default: F3).")
    parser.add_argument("--skill-hotkey", default="F4", help="Global Skill Tree Helper toggle hotkey (default: F4).")
    parser.add_argument("--paragon-hotkey", default="F5", help="Global Paragon Helper toggle hotkey (default: F5).")
    parser.add_argument("--any-window", action="store_true", help="Allow scanning even when Diablo IV is not focused.")
    parser.add_argument("--hide-ms", type=int, default=6500, help="Overlay auto-hide timeout in ms (default: 6500).")
    parser.add_argument("--debug-captures", action="store_true", help="Save captured screenshots to debug-captures/.")
    parser.add_argument("--voh", action="store_true", help="Enable Vessel of Hatred DLC features.")
    parser.add_argument("--loh", action="store_true", help="Enable Lord of Hatred DLC features.")
    parser.add_argument("--owns-dlc", action="store_true", help="Enable all expansion DLC recommendations.")
    parser.add_argument("--lang", choices=("en", "tr"), default=None, help="Coach UI language (en or tr).")
    parser.add_argument("--preview", type=Path, default=None, help="Preview the overlay using a screenshot file.")
    parser.add_argument("--snapshot", type=Path, default=None, help="Render --preview overlay card to a PNG image and exit.")
    args = parser.parse_args(argv)

    cli_dlc: DlcConfig | None = None
    if args.owns_dlc:
        cli_dlc = DlcConfig(vessel_of_hatred=True, lord_of_hatred=True)
    elif args.voh or args.loh:
        cli_dlc = DlcConfig(vessel_of_hatred=args.voh, lord_of_hatred=args.loh)

    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    if args.preview is not None:
        if args.build:
            build = load_build_profile(args.build, stage=args.stage)
        else:
            found = discover_builds(args.builds_dir)
            build = found[0][1].with_stage(args.stage) if (found and args.stage) else (found[0][1] if found else None)
        eff_lang = args.lang or "en"
        scanner = TooltipScanner(
            engine=args.engine,
            build=build,
            dlc_config=cli_dlc or DlcConfig(),
            lang=eff_lang,
        )
        res = scanner.scan_file(args.preview, mode="auto")
        if not res.found or not res.evaluations:
            print(f"ERROR: {res.error or 'Could not preview image.'}", file=sys.stderr)
            return 1
        card = OverlayCard(hotkey_label=args.hotkey, lang=eff_lang)
        if res.is_compare_view and len(res.evaluations) == 2:
            eq_tag = tr("tag_equipped", eff_lang)
            new_tag = tr("tag_new_item", eff_lang)
            left_tag = eq_tag if res.items[0].is_equipped else new_tag
            right_tag = eq_tag if res.items[1].is_equipped else new_tag
            if left_tag == right_tag:
                left_tag, right_tag = tr("tag_left", eff_lang), tr("tag_right", eff_lang)
            card.show_compare_evaluation(
                res.evaluations[0],
                res.evaluations[1],
                res.comparison,
                elapsed_ms=res.total_ms,
                duration_ms=0 if args.snapshot else args.hide_ms,
                left_tag=left_tag,
                right_tag=right_tag,
            )
        else:
            card.show_evaluation(
                res.evaluations[0],
                elapsed_ms=res.total_ms,
                duration_ms=0 if args.snapshot else args.hide_ms,
            )
        if args.snapshot is not None:
            app.processEvents()
            args.snapshot.parent.mkdir(parents=True, exist_ok=True)
            card.grab().save(str(args.snapshot))
            card.hide()
            return 0
        card._hide_timer.timeout.connect(app.quit)
        return app.exec()

    controller = CompanionController(
        app=app,
        builds_dir=args.builds_dir,
        initial_build_path=args.build,
        initial_stage=args.stage,
        engine=args.engine,
        hotkey=args.hotkey,
        triage_hotkey=args.triage_hotkey,
        skill_hotkey=args.skill_hotkey,
        paragon_hotkey=args.paragon_hotkey,
        diablo_only=not args.any_window,
        hide_ms=args.hide_ms,
        debug_captures=args.debug_captures,
        dlc_config=cli_dlc,
        lang=args.lang,
    )
    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
