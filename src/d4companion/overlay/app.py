from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QGuiApplication, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from d4companion.builds import BuildProfile, ImportResult, LootStrictness, load_build_profile
from d4companion.data import DlcBuildAdaptation, DlcConfig, adapt_build_for_dlc, is_leveling_build
from d4companion.i18n import tr
from d4companion.live import (
    DEFAULT_BRIDGE_PORT,
    HoverIdleWatcher,
    LocalImportBridge,
    Win32HotkeyListener,
    build_d4_trade_url,
    build_poe2_trade_url,
    capture_screen,
    classify_scan_problem,
    compute_crop_fingerprint,
    detect_foreground_game,
    enable_dpi_awareness,
    fetch_world_event_status,
    format_d4_trade_summary,
    is_diablo_foreground,
    parse_hotkey,
    play_triage_chime,
    save_scan_debug_bundle,
)
from d4companion.models import Item
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.monitor_utils import place_helper_on_secondary_monitor
from d4companion.overlay.onboarding_wizard import OnboardingWizardDialog
from d4companion.overlay.overlay_window import MiniHudStrip, OverlayCard
from d4companion.overlay.paragon_helper import ParagonHelperWindow
from d4companion.overlay.poe2_helpers import (
    Poe2GemSpiritHelperWindow,
    Poe2PassiveAtlasHelperWindow,
)
from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.parsing import CharacterStatsSnapshot, scan_character_stats_image
from d4companion.paths import get_builds_dir, get_poe2_builds_dir, get_runtime_root
from d4companion.pipeline import ScanResult, TooltipScanner
from d4companion.poe2 import (
    Poe2BuildProfile,
    Poe2ClientLogWatcher,
    Poe2EconomyStore,
    Poe2GearLedger,
    Poe2ImportResult,
    Poe2LogEvent,
    compare_poe2_items,
    discover_poe2_builds,
    discover_poe2_client_log_path,
    evaluate_poe2_item,
    generate_poe2_leveling_order,
    is_poe2_clipboard_text,
    parse_poe2_clipboard,
)
from d4companion.poe2.clipboard_watcher import Poe2ClipboardWatcher
from d4companion.poe2.models import Poe2Item
from d4companion.state import (
    CodexTracker,
    GearLedger,
    ProgressStore,
    SessionTracker,
    TownChecklist,
    UserSettings,
)

_DEFAULT_BUILDS_DIR = get_builds_dir()
_DEFAULT_POE2_BUILDS_DIR = get_poe2_builds_dir()
_DEFAULT_DEBUG_DIR = get_runtime_root() / "debug-captures"


def _create_tray_icon(game: str = "d4") -> QIcon:
    """Draw a crisp SanctumForge adaptive tray icon: crimson-gold 'D4' or emerald-amber 'P2'."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#161311"))
    if game == "poe2":
        painter.setPen(QPen(QColor("#d49b38"), 4))
        painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
        painter.setPen(QColor("#3fb984"))
        label = "P2"
    else:
        painter.setPen(QPen(QColor("#cfa254"), 4))
        painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
        painter.setPen(QColor("#d93829"))
        label = "D4"
    font = QFont("Segoe UI", 24, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, label)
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
    next_skill_hotkey_pressed = Signal()
    trade_hotkey_pressed = Signal()
    triage_triggered = Signal()
    bridge_build_imported = Signal(object)  # ImportResult from localhost bookmarklet bridge (D4)
    bridge_poe2_imported = Signal(object)  # Poe2ImportResult from localhost bookmarklet bridge (PoE 2)
    scan_completed = Signal(object, object, object, bool, object, str)  # (ScanResult, anchor_rect, monitor_origin, is_triage, cursor_pos, crop_fp)
    notice_ready = Signal(str, str)


class CompanionController:
    """SanctumForge Dual-Mode Coordinator (Diablo IV + Path of Exile 2): hotkeys, OCR/Clipboard, Panels & Tray."""

    def __init__(
        self,
        app: QApplication,
        builds_dir: Path = _DEFAULT_BUILDS_DIR,
        poe2_builds_dir: Path = _DEFAULT_POE2_BUILDS_DIR,
        initial_build_path: Path | None = None,
        initial_stage: str | None = None,
        initial_game_mode: str | None = None,
        engine: str = "winrt",
        hotkey: str = "F2",
        triage_hotkey: str = "F3",
        skill_hotkey: str = "F4",
        paragon_hotkey: str = "F5",
        next_skill_hotkey: str = "F6",
        trade_hotkey: str = "F7",
        diablo_only: bool = True,
        hide_ms: int = 6500,
        debug_captures: bool = False,
        triage_sound: bool = True,
        owns_dlc: bool = False,
        dlc_config: DlcConfig | None = None,
        lang: str | None = None,
        ledger_path: Path | None = None,
        settings_path: Path | None = None,
    ) -> None:
        self.app = app
        self.builds_dir = builds_dir
        self.poe2_builds_dir = poe2_builds_dir
        self.engine_name = engine
        self.hotkey_spec = hotkey
        self.triage_hotkey_spec = triage_hotkey
        self.skill_hotkey_spec = skill_hotkey
        self.paragon_hotkey_spec = paragon_hotkey
        self.next_skill_hotkey_spec = next_skill_hotkey
        self.trade_hotkey_spec = trade_hotkey
        self.diablo_only = diablo_only
        self.hide_ms = hide_ms
        self.debug_captures = debug_captures
        self.triage_enabled = False
        self.triage_sound = triage_sound

        self.settings = UserSettings.load(settings_path)
        if dlc_config is not None:
            self.settings.vessel_of_hatred = dlc_config.vessel_of_hatred
            self.settings.lord_of_hatred = dlc_config.lord_of_hatred
        elif owns_dlc:
            self.settings.vessel_of_hatred = True
            self.settings.lord_of_hatred = True
        if lang in ("en", "tr"):
            self.settings.language = lang
            self.settings.save()
        if initial_game_mode in ("auto", "d4", "poe2"):
            self.settings.game_mode = initial_game_mode
            if initial_game_mode in ("d4", "poe2"):
                self.settings.last_active_game = initial_game_mode
            self.settings.save()

        self.game_mode = self.settings.game_mode
        self.effective_game = self.game_mode if self.game_mode in ("d4", "poe2") else self.settings.last_active_game
        self.poe2_clipboard_watch = bool(self.settings.poe2_clipboard_watch)
        self.poe2_league = self.settings.poe2_league or "Standard"

        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self.loot_strictness: LootStrictness = (
            self.settings.loot_strictness
            if self.settings.loot_strictness in ("relaxed", "balanced", "strict")
            else "balanced"
        )  # type: ignore[assignment]
        self.overlay_compact_mode = bool(self.settings.overlay_compact_mode)
        self.overlay_manual_dismiss = bool(self.settings.overlay_manual_dismiss)
        self.prefer_secondary_monitor = bool(self.settings.prefer_secondary_monitor)
        self.show_mini_hud = bool(self.settings.show_mini_hud)
        # Load saved custom hotkeys (CLI overrides take precedence only when non-default)
        if hotkey == "F2" and self.settings.hotkey_scan:
            self.hotkey_spec = self.settings.hotkey_scan
        if triage_hotkey == "F3" and self.settings.hotkey_triage:
            self.triage_hotkey_spec = self.settings.hotkey_triage
        if skill_hotkey == "F4" and self.settings.hotkey_skills:
            self.skill_hotkey_spec = self.settings.hotkey_skills
        if paragon_hotkey == "F5" and self.settings.hotkey_paragon:
            self.paragon_hotkey_spec = self.settings.hotkey_paragon
        if next_skill_hotkey == "F6" and self.settings.hotkey_next_skill:
            self.next_skill_hotkey_spec = self.settings.hotkey_next_skill
        if trade_hotkey == "F7" and self.settings.hotkey_trade:
            self.trade_hotkey_spec = self.settings.hotkey_trade

        self.dlc_adaptation: DlcBuildAdaptation | None = None
        self.lang = self.settings.language
        self.game_ocr_language: str = (
            self.settings.game_ocr_language if self.settings.game_ocr_language in ("en", "tr") else "en"
        )
        self.active_character = self.settings.active_character or "Default"
        self.triage_full_card = bool(self.settings.triage_full_card)
        self.event_alerts = bool(self.settings.event_alerts)
        self.bridge_enabled = bool(self.settings.bridge_enabled)
        self.bridge_port = int(self.settings.bridge_port or DEFAULT_BRIDGE_PORT)
        self.debug_captures = bool(debug_captures or self.settings.debug_captures)
        self.auto_save_failed_scans = bool(self.settings.auto_save_failed_scans)

        self._scan_lock = threading.Lock()
        self._scanner_lock = threading.Lock()
        self._scanner: TooltipScanner | None = None
        self._scanner_ocr_lang: str = self.game_ocr_language
        self._last_triage_fp: str | None = None
        self._last_card_fp: str | None = None
        self._last_card_item_key: tuple[str, str] | None = None
        self._hotkeys_started: bool = False
        self._last_event_alert_key: str | None = None
        self._control_center: ControlCenterDialog | None = None
        self._onboarding_wizard: OnboardingWizardDialog | None = None

        self.ledger = GearLedger(ledger_path) if ledger_path is not None else GearLedger()
        self.poe2_ledger = Poe2GearLedger()
        self.poe2_character: str = (self.settings.poe2_character or "Default").strip() or "Default"
        self.poe2_oauth_client_id: str = (self.settings.poe2_oauth_client_id or "").strip()
        self.poe2_client_log_path: str = (self.settings.poe2_client_log_path or "").strip()
        self.poe2_client_log_watch: bool = bool(self.settings.poe2_client_log_watch)
        self.poe2_economy = Poe2EconomyStore()
        self.poe2_log_watcher = Poe2ClientLogWatcher(
            log_path=discover_poe2_client_log_path(self.poe2_client_log_path or None),
            on_event=self._on_poe2_log_event,
            start_at_end=True,
        )
        self._poe2_oauth_callback = None
        self.codex = CodexTracker()
        self.progress = ProgressStore()
        self.town_checklist = TownChecklist()
        self.session = SessionTracker()
        self._last_scanned_d4_item: Item | None = None
        self._last_scanned_poe2_item: Poe2Item | None = None
        self.builds = discover_builds(builds_dir)
        self._base_build: BuildProfile | None = None
        self.active_stage: str | None = initial_stage
        self.active_build: BuildProfile | None = None

        if initial_build_path is not None:
            self._base_build = load_build_profile(initial_build_path)
        elif self.builds:
            saved_d4_id = self.settings.active_d4_build_id
            matched_d4 = next((prof for _p, prof in self.builds if prof.id == saved_d4_id), None) if saved_d4_id else None
            self._base_build = matched_d4 or self.builds[0][1]
            if self.active_stage is None and matched_d4 is not None and self.settings.active_d4_stage:
                if self.settings.active_d4_stage in matched_d4.stages:
                    self.active_stage = self.settings.active_d4_stage
        if (
            self.active_stage is None
            and self._base_build is not None
            and is_leveling_build(self._base_build)
            and "leveling" in self._base_build.stages
        ):
            self.active_stage = "leveling"
        self._resolve_active_build()

        self.poe2_builds = discover_poe2_builds(poe2_builds_dir)
        saved_p2_id = self.settings.active_poe2_build_id
        matched_p2 = (
            next((prof for _p, prof in self.poe2_builds if prof.id == saved_p2_id), None)
            if saved_p2_id
            else None
        )
        self.active_poe2_build: Poe2BuildProfile | None = (
            matched_p2 or (self.poe2_builds[0][1] if self.poe2_builds else None)
        )

        self.signals = _ScanSignals()
        self.overlay = OverlayCard(
            hotkey_label=self.hotkey_spec,
            lang=self.lang,
            trade_hotkey_label=self.trade_hotkey_spec,
            triage_hotkey_label=self.triage_hotkey_spec,
            compact_mode=self.overlay_compact_mode,
            manual_dismiss=self.overlay_manual_dismiss,
        )
        self.mini_hud = MiniHudStrip()
        self.skill_helper = SkillTreeHelperWindow(
            progress=self.progress,
            dlc_config=self.dlc_config,
            lang=self.lang,
            on_layout_changed=lambda lo: self._save_window_layout("skill_helper", lo),
        )
        self.paragon_helper = ParagonHelperWindow(
            progress=self.progress,
            lang=self.lang,
            on_layout_changed=lambda lo: self._save_window_layout("paragon_helper", lo),
            on_game_overlay_layout_changed=lambda lo: self._save_window_layout("paragon_game_overlay", lo),
        )
        self.skill_helper.apply_saved_layout(self.settings.window_layouts.get("skill_helper"))
        self.paragon_helper.apply_saved_layout(self.settings.window_layouts.get("paragon_helper"))
        self.paragon_helper.game_overlay.apply_saved_layout(self.settings.window_layouts.get("paragon_game_overlay"))
        self.poe2_gem_helper = Poe2GemSpiritHelperWindow(
            progress=self.progress,
            lang=self.lang,
            on_layout_changed=lambda lo: self._save_window_layout("poe2_gem_helper", lo),
            hotkey_label=self.skill_hotkey_spec,
            next_step_hotkey_label=self.next_skill_hotkey_spec,
            passive_hotkey_label=self.paragon_hotkey_spec,
        )
        self.poe2_passive_helper = Poe2PassiveAtlasHelperWindow(
            progress=self.progress,
            lang=self.lang,
            on_layout_changed=lambda lo: self._save_window_layout("poe2_passive_helper", lo),
            hotkey_label=self.paragon_hotkey_spec,
        )
        self.poe2_gem_helper.apply_saved_layout(self.settings.window_layouts.get("poe2_gem_helper"))
        self.poe2_passive_helper.apply_saved_layout(self.settings.window_layouts.get("poe2_passive_helper"))

        self.signals.hotkey_pressed.connect(lambda: self.trigger_scan(is_triage=False))
        self.signals.triage_hotkey_pressed.connect(self._on_triage_hotkey)
        self.signals.skill_hotkey_pressed.connect(self._on_f4_hotkey)
        self.signals.paragon_hotkey_pressed.connect(self._on_f5_hotkey)
        self.signals.next_skill_hotkey_pressed.connect(self._on_f6_hotkey)
        self.signals.trade_hotkey_pressed.connect(self._on_f7_hotkey)
        self.signals.triage_triggered.connect(lambda: self.trigger_scan(is_triage=True))
        self.signals.bridge_build_imported.connect(self._on_bridge_imported)
        self.signals.bridge_poe2_imported.connect(self._on_bridge_poe2_imported)
        self.signals.scan_completed.connect(self._on_scan_completed)
        self.signals.notice_ready.connect(self._on_notice)

        self._tray_menu = QMenu()
        self._tray_menu.setStyleSheet(DESKTOP_THEME_QSS)
        self.tray = QSystemTrayIcon(_create_tray_icon(self.effective_game), self.app)
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu()
        self.tray.show()

        self.hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.hotkey_spec,
            on_trigger=self.signals.hotkey_pressed.emit,
            hotkey_id=1,
        )
        self.skill_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.skill_hotkey_spec,
            on_trigger=self.signals.skill_hotkey_pressed.emit,
            hotkey_id=2,
        )
        self.paragon_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.paragon_hotkey_spec,
            on_trigger=self.signals.paragon_hotkey_pressed.emit,
            hotkey_id=3,
        )
        self.triage_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.triage_hotkey_spec,
            on_trigger=self.signals.triage_hotkey_pressed.emit,
            hotkey_id=4,
        )
        self.next_skill_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.next_skill_hotkey_spec,
            on_trigger=self.signals.next_skill_hotkey_pressed.emit,
            hotkey_id=5,
        )
        self.trade_hotkey_listener = Win32HotkeyListener(
            hotkey_spec=self.trade_hotkey_spec,
            on_trigger=self.signals.trade_hotkey_pressed.emit,
            hotkey_id=6,
        )
        self.hover_watcher = HoverIdleWatcher(
            on_idle_hover=self.signals.triage_triggered.emit,
            idle_ms=420,
            diablo_only=diablo_only,
        )
        self.poe2_clipboard_watcher = Poe2ClipboardWatcher(
            on_poe2_clipboard=self._on_poe2_clipboard_item,
            poe2_only=diablo_only,
            enabled=self.poe2_clipboard_watch,
        )
        self.local_bridge = LocalImportBridge(
            builds_dir=self.builds_dir,
            on_imported=self.signals.bridge_build_imported.emit,
            port=self.bridge_port,
            poe2_builds_dir=self.poe2_builds_dir,
            on_poe2_imported=self.signals.bridge_poe2_imported.emit,
            on_poe2_oauth_callback=self._dispatch_poe2_oauth_callback,
        )
        self._event_timer = QTimer()
        self._event_timer.timeout.connect(self._refresh_event_tooltip)
        self._event_timer.start(60_000)
        self._game_detect_timer = QTimer()
        self._game_detect_timer.timeout.connect(self._poll_foreground_game)
        self._game_detect_timer.start(1500)
        self._refresh_event_tooltip()

    def _resolve_active_build(self) -> None:
        if self._base_build is None:
            self.active_build = None
            self.dlc_adaptation = None
            return
        if self.active_stage and self.active_stage in self._base_build.stages:
            staged = self._base_build.with_stage(self.active_stage)
        else:
            self.active_stage = None
            staged = self._base_build
        adapted, adaptation = adapt_build_for_dlc(staged, self.dlc_config, lang=self.lang)
        self.active_build = adapted
        self.dlc_adaptation = adaptation

    def _get_scanner(self) -> TooltipScanner:
        with self._scanner_lock:
            ocr_lang = self.game_ocr_language if self.game_ocr_language in ("en", "tr") else "en"
            # RapidOCR D4 ONNX model is English-charset only; Turkish OCR uses WinRT (tr-TR) automatically.
            effective_engine = "winrt" if ocr_lang == "tr" else self.engine_name
            expected_name = "winrt" if effective_engine == "winrt" else "rapidocr_d4"
            if (
                self._scanner is None
                or self._scanner.backend.name != expected_name
                or self._scanner_ocr_lang != ocr_lang
            ):
                self._scanner = TooltipScanner(
                    engine=effective_engine,
                    ledger=self.ledger,
                    codex_tracker=self.codex,
                    ocr_lang=ocr_lang,
                )
                self._scanner_ocr_lang = ocr_lang
            return self._scanner

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_control_center(initial_page=0)

    def _rebuild_tray_menu(self) -> None:
        """Build SanctumForge's clean, disciplined 6-group hierarchical tray menu localized in TR or EN."""
        m = self._tray_menu
        m.clear()
        lang = self.lang
        is_p2 = self.effective_game == "poe2"

        # 0. Informative status header (disabled)
        if is_p2:
            b_name = self.active_poe2_build.name if self.active_poe2_build else ("Build yok" if lang == "tr" else "No build")
            hdr1 = QAction(f"SanctumForge [PoE 2]  •  {b_name}", m)
            hdr1.setEnabled(False)
            m.addAction(hdr1)
            hdr2 = QAction(
                "Ctrl+C / Ctrl+Alt+C Pano İzleyici Aktif" if (self.poe2_clipboard_watch and lang == "tr")
                else ("Ctrl+C / Ctrl+Alt+C Watcher ON" if self.poe2_clipboard_watch else "Manual F2 Mode"),
                m,
            )
            hdr2.setEnabled(False)
            m.addAction(hdr2)
        else:
            b_name = self.active_build.name if self.active_build else ("Build yok" if lang == "tr" else "No build")
            st_tag = f" [{self.active_build.stage_label}]" if (self.active_build and self.active_build.stage_label) else ""
            hdr1 = QAction(f"SanctumForge [D4]  •  {b_name}{st_tag}", m)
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

        # 2. Scan Hovered Item (F2) + Price-Check Last Item (F7)
        act_scan = QAction(tr("tray_scan_now", lang, hotkey=self.hotkey_spec), m)
        act_scan.triggered.connect(lambda: self.trigger_scan(ignore_fg_gate=True, is_triage=False))
        m.addAction(act_scan)

        act_trade = QAction(tr("tray_price_check", lang, hotkey=self.trade_hotkey_spec), m)
        act_trade.triggered.connect(self.open_last_item_trade_search)
        m.addAction(act_trade)

        # 3. In-Game Panels submenu (adapts cleanly to Diablo IV vs Path of Exile 2)
        panels_menu = m.addMenu(tr("tray_overlays", lang))
        panels_menu.setStyleSheet(DESKTOP_THEME_QSS)
        if is_p2:
            act_sk = QAction(
                f"Yetenek Taşları & Spirit ({self.skill_hotkey_spec})"
                if lang == "tr"
                else f"Skill Gems & Spirit ({self.skill_hotkey_spec})",
                panels_menu,
            )
            act_sk.triggered.connect(self.toggle_poe2_gem_helper)
            panels_menu.addAction(act_sk)

            act_pg = QAction(
                f"Pasifler, Ascendancy & Atlas ({self.paragon_hotkey_spec})"
                if lang == "tr"
                else f"Passives, Ascendancy & Atlas ({self.paragon_hotkey_spec})",
                panels_menu,
            )
            act_pg.triggered.connect(self.toggle_poe2_passive_helper)
            panels_menu.addAction(act_pg)
        else:
            act_sk = QAction(tr("tray_skill_helper", lang, hotkey=self.skill_hotkey_spec), panels_menu)
            act_sk.triggered.connect(self.toggle_skill_helper)
            panels_menu.addAction(act_sk)

            act_pg = QAction(tr("tray_paragon_helper", lang, hotkey=self.paragon_hotkey_spec), panels_menu)
            act_pg.triggered.connect(self.toggle_paragon_helper)
            panels_menu.addAction(act_pg)

            act_pg_ov = QAction(tr("tray_paragon_game_overlay", lang), panels_menu)
            act_pg_ov.triggered.connect(self.toggle_paragon_game_overlay)
            panels_menu.addAction(act_pg_ov)

            act_nxt_sk = QAction(tr("tray_next_skill", lang, hotkey=self.next_skill_hotkey_spec), panels_menu)
            act_nxt_sk.triggered.connect(self._on_f6_hotkey)
            panels_menu.addAction(act_nxt_sk)

        panels_menu.addSeparator()
        if not is_p2:
            act_wiz = QAction(
                "? Hızlı Eğitim / Sihirbaz" if lang == "tr" else "? Quick Tutorial / Onboarding",
                panels_menu,
            )
            act_wiz.triggered.connect(self.open_onboarding_wizard)
            panels_menu.addAction(act_wiz)
        act_hide = QAction(tr("tray_hide_overlay", lang), panels_menu)
        act_hide.triggered.connect(self.overlay.hide)
        panels_menu.addAction(act_hide)

        # 4. Quick Switch submenu (Game Mode, Active Build, Stage, Auto-Scan / Watcher)
        quick_menu = m.addMenu(tr("tray_quick_switch", lang))
        quick_menu.setStyleSheet(DESKTOP_THEME_QSS)

        gm_sub = quick_menu.addMenu("Oyun Modu" if lang == "tr" else "Game Mode")
        gm_sub.setStyleSheet(DESKTOP_THEME_QSS)
        gm_grp = QActionGroup(gm_sub)
        gm_grp.setExclusive(True)
        for gm_key, gm_lbl in (
            ("auto", "Otomatik (Aktif Oyun)" if lang == "tr" else "Auto-Detect Game"),
            ("d4", "Diablo IV"),
            ("poe2", "Path of Exile 2"),
        ):
            ag = QAction(gm_lbl, gm_sub, checkable=True)
            ag.setChecked(self.game_mode == gm_key)
            ag.triggered.connect(lambda _=False, g=gm_key: self._set_game_mode(g))
            gm_grp.addAction(ag)
            gm_sub.addAction(ag)

        build_sub = quick_menu.addMenu(tr("tray_active_build", lang))
        build_sub.setStyleSheet(DESKTOP_THEME_QSS)
        b_group = QActionGroup(build_sub)
        b_group.setExclusive(True)
        if is_p2:
            self.poe2_builds = discover_poe2_builds(self.poe2_builds_dir)
            for _path, p2prof in self.poe2_builds:
                act = QAction(f"{p2prof.name} ({p2prof.ascendancy or p2prof.class_name})", build_sub, checkable=True)
                act.setChecked(self.active_poe2_build is not None and self.active_poe2_build.id == p2prof.id)
                act.triggered.connect(lambda _=False, p=p2prof: self._set_active_poe2_build(p))
                b_group.addAction(act)
                build_sub.addAction(act)
        else:
            self.builds = discover_builds(self.builds_dir)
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

        if not is_p2:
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
        else:
            quick_menu.addSeparator()
            act_cw = QAction(
                "PoE 2 Ctrl+C Pano İzleyici" if lang == "tr" else "PoE 2 Ctrl+C Clipboard Watcher",
                quick_menu,
                checkable=True,
            )
            act_cw.setChecked(self.poe2_clipboard_watch)
            act_cw.toggled.connect(self._toggle_poe2_watch)
            quick_menu.addAction(act_cw)

            act_eq_p2 = QAction(
                f"Son Eşyayı Takılı Kaydet ({self.triage_hotkey_spec})"
                if lang == "tr"
                else f"Mark Last Item Equipped ({self.triage_hotkey_spec})",
                quick_menu,
            )
            act_eq_p2.triggered.connect(self.mark_last_poe2_item_equipped)
            quick_menu.addAction(act_eq_p2)

        # 5. Settings submenu (adapted for active game)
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

        if self.effective_game == "poe2":
            act_p2_watch = QAction(
                "Pasif Ctrl+C Pano İzleyici (PoE 2)" if lang == "tr" else "Passive Ctrl+C Clipboard Watcher (PoE 2)",
                set_menu,
                checkable=True,
            )
            act_p2_watch.setChecked(self.poe2_clipboard_watch)
            act_p2_watch.toggled.connect(self._toggle_poe2_watch)
            set_menu.addAction(act_p2_watch)

            act_man = QAction(
                f"Manuel Kapat ({self.hotkey_spec}: Aç / Kapat)" if lang == "tr" else f"Manual Dismiss ({self.hotkey_spec}: Toggle)",
                set_menu,
                checkable=True,
            )
            act_man.setChecked(self.overlay_manual_dismiss)
            act_man.toggled.connect(self._toggle_overlay_manual_dismiss)
            set_menu.addAction(act_man)

            act_hud = QAction(
                "Oyun Üstü Mini Durum Şeridi" if lang == "tr" else "In-Game Mini Status Strip",
                set_menu,
                checkable=True,
            )
            act_hud.setChecked(self.show_mini_hud)
            act_hud.toggled.connect(self._toggle_show_mini_hud)
            set_menu.addAction(act_hud)

            set_menu.addSeparator()
            act_fg = QAction(
                "Yalnızca Path of Exile 2 Öndeyken" if lang == "tr" else "Only When Path of Exile 2 Is Active",
                set_menu,
                checkable=True,
            )
            act_fg.setChecked(self.diablo_only)
            act_fg.toggled.connect(self._toggle_diablo_only)
            set_menu.addAction(act_fg)

            act_snd = QAction(tr("tray_triage_sound", lang), set_menu, checkable=True)
            act_snd.setChecked(self.triage_sound)
            act_snd.toggled.connect(lambda v: setattr(self, "triage_sound", v))
            set_menu.addAction(act_snd)
        else:
            ocr_lang_sub = set_menu.addMenu(
                "Oyun Dili (OCR)" if lang == "tr" else "Game Text Language (OCR)"
            )
            ocr_lang_sub.setStyleSheet(DESKTOP_THEME_QSS)
            ol_grp = QActionGroup(ocr_lang_sub)
            ol_grp.setExclusive(True)
            for ocode, olabel in (
                ("en", "İngilizce / English (Önerilen)" if lang == "tr" else "English (Recommended)"),
                ("tr", "Türkçe / Turkish (Beta — WinRT)" if lang == "tr" else "Turkish (Beta — WinRT)"),
            ):
                aol = QAction(olabel, ocr_lang_sub, checkable=True)
                aol.setChecked(self.game_ocr_language == ocode)
                aol.triggered.connect(lambda _=False, c=ocode: self._set_game_ocr_language(c))
                ol_grp.addAction(aol)
                ocr_lang_sub.addAction(aol)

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

            str_sub = set_menu.addMenu("Loot Katılığı" if lang == "tr" else "Loot Strictness")
            str_sub.setStyleSheet(DESKTOP_THEME_QSS)
            st_grp = QActionGroup(str_sub)
            st_grp.setExclusive(True)
            str_choices = (
                (("relaxed", "Rahat (Esnek)"), ("balanced", "Dengeli (Önerilen)"), ("strict", "Sıkı (Endgame)"))
                if lang == "tr"
                else (("relaxed", "Relaxed"), ("balanced", "Balanced (Recommended)"), ("strict", "Strict"))
            )
            for skey, slbl in str_choices:
                as_act = QAction(slbl, str_sub, checkable=True)
                as_act.setChecked(self.loot_strictness == skey)
                as_act.triggered.connect(lambda _=False, k=skey: self._set_strictness(k))
                st_grp.addAction(as_act)
                str_sub.addAction(as_act)

            act_cmp = QAction(
                "Kompakt Tarama Kartı (Sade)" if lang == "tr" else "Compact Scan Card",
                set_menu,
                checkable=True,
            )
            act_cmp.setChecked(self.overlay_compact_mode)
            act_cmp.toggled.connect(self._toggle_overlay_compact)
            set_menu.addAction(act_cmp)

            act_man = QAction(
                "Manuel Kapat (F2: Aç / Detay / Kapat)" if lang == "tr" else "Manual Dismiss (F2: Open / Details / Close)",
                set_menu,
                checkable=True,
            )
            act_man.setChecked(self.overlay_manual_dismiss)
            act_man.toggled.connect(self._toggle_overlay_manual_dismiss)
            set_menu.addAction(act_man)

            act_hud = QAction(
                "Oyun Üstü Mini Durum Şeridi" if lang == "tr" else "In-Game Mini Status Strip",
                set_menu,
                checkable=True,
            )
            act_hud.setChecked(self.show_mini_hud)
            act_hud.toggled.connect(self._toggle_show_mini_hud)
            set_menu.addAction(act_hud)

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
            act_dbg.toggled.connect(self._toggle_debug_captures)
            set_menu.addAction(act_dbg)

            act_dbg_fail = QAction(tr("tray_auto_save_failed", lang), set_menu, checkable=True)
            act_dbg_fail.setChecked(self.auto_save_failed_scans)
            act_dbg_fail.toggled.connect(self._toggle_auto_save_failed)
            set_menu.addAction(act_dbg_fail)

            act_open_dbg = QAction(tr("tray_open_debug_dir", lang), set_menu)
            act_open_dbg.triggered.connect(self.open_debug_captures_dir)
            set_menu.addAction(act_open_dbg)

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
        if self.paragon_helper.isVisible() or self.paragon_helper.game_overlay.is_active():
            self.paragon_helper.set_context(self.active_build, self.lang)
        if self.poe2_gem_helper.isVisible():
            self.poe2_gem_helper.set_context(self.active_poe2_build, self.lang)
        if self.poe2_passive_helper.isVisible():
            self.poe2_passive_helper.set_context(self.active_poe2_build, self.lang)
        self._refresh_mini_hud()

    def _refresh_mini_hud(self) -> None:
        if not hasattr(self, "mini_hud"):
            return
        if self.effective_game == "poe2":
            p2b = self.active_poe2_build
            b_name = p2b.name if p2b else "—"
            sp_txt = f"{p2b.total_spirit_used}/{p2b.target_spirit}" if p2b else ""
            z_txt = ""
            st = self.poe2_log_watcher.stats
            if st.current_zone:
                if st.in_map:
                    el = int(st.current_map_elapsed)
                    z_txt = f"⏱ {el // 60:02d}:{el % 60:02d} • {st.current_zone[:18]}"
                else:
                    z_txt = st.current_zone[:20]
                if st.character_level > 0:
                    z_txt = f"Lv.{st.character_level} • {z_txt}"
            self.mini_hud.update_status(
                hotkey_scan=self.hotkey_spec,
                hotkey_triage=self.triage_hotkey_spec,
                hotkey_skills=self.skill_hotkey_spec,
                hotkey_paragon=self.paragon_hotkey_spec,
                hotkey_trade=self.trade_hotkey_spec,
                triage_enabled=False,
                strictness=self.loot_strictness,
                build_name=b_name,
                lang=self.lang,
                visible=self.show_mini_hud,
                game="poe2",
                poe2_spirit_text=sp_txt,
                poe2_league=self.poe2_league,
                poe2_zone_text=z_txt,
            )
            return
        b_name = self.active_build.name if self.active_build else "—"
        self.mini_hud.update_status(
            hotkey_scan=self.hotkey_spec,
            hotkey_triage=self.triage_hotkey_spec,
            hotkey_skills=self.skill_hotkey_spec,
            hotkey_paragon=self.paragon_hotkey_spec,
            hotkey_trade=self.trade_hotkey_spec,
            triage_enabled=self.triage_enabled,
            strictness=self.loot_strictness,
            build_name=b_name,
            lang=self.lang,
            visible=self.show_mini_hud,
            game="d4",
        )

    def open_control_center(self, initial_page: int = 0) -> None:
        existing = self._control_center
        if existing is not None:
            try:
                existing.active_build = self.active_build
                existing.active_poe2_build = self.active_poe2_build
                existing.dlc_config = self.dlc_config
                existing.dlc_adaptation = self.dlc_adaptation
                existing.loot_strictness = self.loot_strictness
                existing.overlay_compact_mode = self.overlay_compact_mode
                existing.overlay_manual_dismiss = self.overlay_manual_dismiss
                existing.prefer_secondary_monitor = self.prefer_secondary_monitor
                existing.show_mini_hud = self.show_mini_hud
                existing.scan_hotkey = self.hotkey_spec
                existing.triage_hotkey = self.triage_hotkey_spec
                existing.skill_hotkey = self.skill_hotkey_spec
                existing.paragon_hotkey = self.paragon_hotkey_spec
                existing.next_skill_hotkey = self.next_skill_hotkey_spec
                existing.trade_hotkey = self.trade_hotkey_spec
                existing.lang = self.lang
                existing.game_ocr_language = self.game_ocr_language
                existing.game_mode = self.game_mode
                existing.effective_game = self.effective_game
                existing.poe2_clipboard_watch = self.poe2_clipboard_watch
                existing.poe2_league = self.poe2_league
                existing.poe2_ledger = self.poe2_ledger
                existing.poe2_character = self.poe2_character
                existing.poe2_oauth_client_id = self.poe2_oauth_client_id
                existing.poe2_economy = self.poe2_economy
                existing.poe2_log_watcher = self.poe2_log_watcher
                existing.poe2_client_log_path = self.poe2_client_log_path
                existing.poe2_client_log_watch = self.poe2_client_log_watch
                existing.triage_enabled = self.triage_enabled
                existing.debug_captures = self.debug_captures
                existing.auto_save_failed_scans = self.auto_save_failed_scans
                existing.active_character = self.active_character
                existing._current_page = max(0, min(6, initial_page))
                existing._build_ui()
                existing.showNormal()
                existing.raise_()
                existing.activateWindow()
                return
            except RuntimeError:
                self._control_center = None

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
            game_ocr_language=self.game_ocr_language,
            loot_strictness=self.loot_strictness,
            overlay_compact_mode=self.overlay_compact_mode,
            overlay_manual_dismiss=self.overlay_manual_dismiss,
            prefer_secondary_monitor=self.prefer_secondary_monitor,
            show_mini_hud=self.show_mini_hud,
            dlc_adaptation=self.dlc_adaptation,
            diablo_only=self.diablo_only,
            triage_enabled=self.triage_enabled,
            triage_sound=self.triage_sound,
            debug_captures=self.debug_captures,
            auto_save_failed_scans=self.auto_save_failed_scans,
            debug_dir=_DEFAULT_DEBUG_DIR,
            active_character=self.active_character,
            triage_full_card=self.triage_full_card,
            event_alerts=self.event_alerts,
            bridge_enabled=self.bridge_enabled,
            bridge_port=self.bridge_port,
            bridge_running=self.local_bridge.is_running,
            scan_hotkey=self.hotkey_spec,
            triage_hotkey=self.triage_hotkey_spec,
            skill_hotkey=self.skill_hotkey_spec,
            paragon_hotkey=self.paragon_hotkey_spec,
            next_skill_hotkey=self.next_skill_hotkey_spec,
            trade_hotkey=self.trade_hotkey_spec,
            session=self.session,
            game_mode=self.game_mode,
            effective_game=self.effective_game,
            poe2_builds_dir=self.poe2_builds_dir,
            active_poe2_build=self.active_poe2_build,
            poe2_clipboard_watch=self.poe2_clipboard_watch,
            poe2_league=self.poe2_league,
            poe2_ledger=self.poe2_ledger,
            poe2_character=self.poe2_character,
            poe2_oauth_client_id=self.poe2_oauth_client_id,
            poe2_economy=self.poe2_economy,
            poe2_log_watcher=self.poe2_log_watcher,
            poe2_client_log_path=self.poe2_client_log_path,
            poe2_client_log_watch=self.poe2_client_log_watch,
            initial_page=initial_page,
            on_activate_build=self._set_active_build,
            on_set_stage=self._set_stage,
            on_activate_poe2_build=self._set_active_poe2_build,
            on_delete_build=self._on_d4_build_deleted,
            on_delete_poe2_build=self._on_poe2_build_deleted,
            on_set_game_mode=self._set_game_mode,
            on_switch_effective_game=lambda g: self._apply_effective_game(g, announce=False),
            on_toggle_poe2_watch=self._toggle_poe2_watch,
            on_set_poe2_league=self._set_poe2_league,
            on_set_poe2_character=self._set_poe2_character,
            on_set_poe2_oauth_client_id=self._set_poe2_oauth_client_id,
            on_register_poe2_oauth_callback=self._register_poe2_oauth_callback,
            on_toggle_poe2_log_watch=self._toggle_poe2_log_watch,
            on_set_poe2_client_log_path=self._set_poe2_client_log_path,
            on_open_poe2_gems=self.toggle_poe2_gem_helper,
            on_open_poe2_passives=self.toggle_poe2_passive_helper,
            on_set_character=self._set_character,
            on_toggle_voh=self._toggle_voh,
            on_toggle_loh=self._toggle_loh,
            on_set_language=self._set_language,
            on_set_game_ocr_language=self._set_game_ocr_language,
            on_open_onboarding=self.open_onboarding_wizard,
            on_set_engine=self._set_engine,
            on_set_strictness=self._set_strictness,
            on_toggle_overlay_compact=self._toggle_overlay_compact,
            on_toggle_overlay_manual_dismiss=self._toggle_overlay_manual_dismiss,
            on_toggle_prefer_secondary_monitor=self._toggle_prefer_secondary_monitor,
            on_toggle_show_mini_hud=self._toggle_show_mini_hud,
            on_update_hotkeys=self.update_hotkeys,
            on_toggle_diablo_only=self._toggle_diablo_only,
            on_toggle_triage=self._toggle_triage_mode,
            on_toggle_triage_full_card=self._toggle_triage_full_card,
            on_toggle_triage_sound=lambda v: setattr(self, "triage_sound", v),
            on_toggle_event_alerts=self._toggle_event_alerts,
            on_toggle_bridge=self._toggle_bridge,
            on_toggle_debug=self._toggle_debug_captures,
            on_toggle_auto_save_failed=self._toggle_auto_save_failed,
            on_open_debug_dir=self.open_debug_captures_dir,
            on_reset_gear=self._reset_equipped_gear,
            on_reset_codex=self._reset_codex,
            on_scan_stats_c=self.scan_character_stats_live,
            on_open_skills=self.toggle_skill_helper,
            on_open_paragon=self.toggle_paragon_helper,
            on_open_paragon_overlay=self.toggle_paragon_game_overlay,
            on_price_check_last=self.open_last_item_trade_search,
            on_reset_session=self.session.reset,
        )
        dlg.setModal(False)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._control_center = dlg
        dlg.finished.connect(self._on_control_center_closed)
        dlg.destroyed.connect(self._on_control_center_closed)
        place_helper_on_secondary_monitor(
            dlg,
            prefer_secondary=self.prefer_secondary_monitor,
            role="center",
        )
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _on_control_center_closed(self, *_args) -> None:
        if self._control_center is not None:
            self._control_center = None
            self._rebuild_tray_menu()

    def open_onboarding_wizard(self) -> None:
        existing = self._onboarding_wizard
        if existing is not None:
            try:
                existing.showNormal()
                existing.raise_()
                existing.activateWindow()
                return
            except RuntimeError:
                self._onboarding_wizard = None

        wiz = OnboardingWizardDialog(
            builds_dir=self.builds_dir,
            lang=self.lang,
            game_ocr_language=self.game_ocr_language,
            game_mode=self.game_mode,
            effective_game=self.effective_game,
            dlc_config=self.dlc_config,
            loot_strictness=self.loot_strictness,
            prefer_secondary_monitor=self.prefer_secondary_monitor,
            bridge_port=self.bridge_port,
            scan_hotkey=self.hotkey_spec,
            triage_hotkey=self.triage_hotkey_spec,
            skill_hotkey=self.skill_hotkey_spec,
            paragon_hotkey=self.paragon_hotkey_spec,
            next_skill_hotkey=self.next_skill_hotkey_spec,
            on_set_language=self._set_language,
            on_set_game_ocr_language=self._set_game_ocr_language,
            on_set_game_mode=self._set_game_mode,
            on_toggle_voh=self._toggle_voh,
            on_toggle_loh=self._toggle_loh,
            on_toggle_prefer_secondary=self._toggle_prefer_secondary_monitor,
            on_set_strictness=self._set_strictness,
            on_activate_build=self._set_active_build,
            on_test_demo_card=lambda ev: self.overlay.show_evaluation(
                ev, elapsed_ms=48.0, duration_ms=5200, compact=True
            ),
            on_test_poe2_demo_card=lambda ev: self.overlay.show_poe2_evaluation(
                ev, elapsed_ms=2.4, duration_ms=5200
            ),
            on_finished_onboarding=self._on_onboarding_finished,
        )
        wiz.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._onboarding_wizard = wiz
        wiz.finished.connect(self._on_onboarding_closed)
        wiz.destroyed.connect(self._on_onboarding_closed)
        place_helper_on_secondary_monitor(
            wiz,
            prefer_secondary=self.prefer_secondary_monitor,
            role="center",
        )
        wiz.show()
        wiz.raise_()
        wiz.activateWindow()

    def _on_onboarding_closed(self, *_args) -> None:
        self._onboarding_wizard = None

    def _on_onboarding_finished(self, open_hub: bool) -> None:
        self.settings.onboarding_seen = True
        self.settings.save()
        if open_hub:
            self.open_control_center(initial_page=0)

    def _on_f4_hotkey(self) -> None:
        if self.effective_game == "poe2":
            self.toggle_poe2_gem_helper()
        else:
            self.toggle_skill_helper()

    def _on_f5_hotkey(self) -> None:
        if self.effective_game == "poe2":
            self.toggle_poe2_passive_helper()
        else:
            self.toggle_paragon_helper()

    def _on_f6_hotkey(self) -> None:
        if self.effective_game == "poe2":
            done_st, next_st = self.poe2_gem_helper.mark_next_step_from_hotkey(
                self.active_poe2_build,
                self.lang,
            )
            title = (
                f"[{self.next_skill_hotkey_spec}] PoE 2 Seviye Adımı"
                if self.lang == "tr"
                else f"[{self.next_skill_hotkey_spec}] PoE 2 Leveling Step"
            )
            if done_st is None:
                self.overlay.show_notice(
                    title,
                    "Tüm PoE 2 seviye adımları tamamlandı!"
                    if self.lang == "tr"
                    else "All PoE 2 leveling steps are complete!",
                    duration_ms=2400,
                )
                return
            nxt_part = (
                (
                    f"Sıradaki ({next_st.level_label(self.lang)}): {next_st.title}"
                    if self.lang == "tr"
                    else f"Next ({next_st.level_label(self.lang)}): {next_st.title}"
                )
                if next_st is not None
                else ("Tüm adımlar bitti!" if self.lang == "tr" else "All steps complete!")
            )
            self.overlay.show_notice(title, f"✓ {done_st.title} → {nxt_part}", duration_ms=3200)
            return
        done_step, next_step, combo_txt = self.skill_helper.mark_next_step_from_hotkey(
            self.active_build,
            self.dlc_config,
            self.lang,
        )
        title = tr("notice_skill_f6_title", self.lang, hotkey=self.next_skill_hotkey_spec)
        if done_step is None:
            self.overlay.show_notice(title, tr("notice_skill_f6_done_all", self.lang), duration_ms=2400)
            return
        nxt_part = (
            (f"Sıradaki: {next_step.action_title(self.lang)}" if self.lang == "tr" else f"Next: {next_step.action_title(self.lang)}")
            if next_step is not None
            else tr("skill_all_done_title", self.lang)
        )
        combo_part = f" • {combo_txt}" if combo_txt else ""
        self.overlay.show_notice(
            title,
            f"✓ {done_step.action_title(self.lang)} → {nxt_part}{combo_part}",
            duration_ms=3200,
        )

    def _on_f7_hotkey(self) -> None:
        self.open_last_item_trade_search()

    def open_last_item_trade_search(self) -> None:
        if self.effective_game == "poe2":
            if self._last_scanned_poe2_item is None:
                self.overlay.show_notice(
                    tr("notice_trade_opened", self.lang, hotkey=self.trade_hotkey_spec),
                    tr("notice_no_last_item", self.lang, hotkey=self.trade_hotkey_spec),
                    duration_ms=2600,
                )
                return
            url, kept = build_poe2_trade_url(self._last_scanned_poe2_item, league=self.poe2_league)
            webbrowser.open(url)
            self.overlay.show_notice(
                tr("notice_trade_opened", self.lang, hotkey=self.trade_hotkey_spec),
                (
                    f"{self._last_scanned_poe2_item.name} • {len(kept)} değerli mod filtrelendi ({self.poe2_league})"
                    if self.lang == "tr"
                    else f"{self._last_scanned_poe2_item.name} • {len(kept)} valuable mods kept ({self.poe2_league})"
                ),
                duration_ms=3000,
            )
            return

        if self._last_scanned_d4_item is None:
            self.overlay.show_notice(
                tr("notice_trade_opened", self.lang, hotkey=self.trade_hotkey_spec),
                tr("notice_no_last_item", self.lang, hotkey=self.trade_hotkey_spec),
                duration_ms=2600,
            )
            return
        url = build_d4_trade_url(self._last_scanned_d4_item)
        summary = format_d4_trade_summary(self._last_scanned_d4_item)
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(summary)
        webbrowser.open(url)
        self.overlay.show_notice(
            tr("notice_trade_opened", self.lang, hotkey=self.trade_hotkey_spec),
            f"diablo.trade → {summary}",
            duration_ms=3200,
        )

    def toggle_poe2_gem_helper(self) -> None:
        if self.poe2_gem_helper.isVisible():
            self.poe2_gem_helper.hide()
        else:
            self.poe2_gem_helper.hotkey_label = self.skill_hotkey_spec
            self.poe2_gem_helper.next_step_hotkey_label = self.next_skill_hotkey_spec
            self.poe2_gem_helper.passive_hotkey_label = self.paragon_hotkey_spec
            self.poe2_gem_helper.set_context(self.active_poe2_build, self.lang)
            place_helper_on_secondary_monitor(
                self.poe2_gem_helper,
                prefer_secondary=self.prefer_secondary_monitor,
                saved_layout=self.settings.window_layouts.get("poe2_gem_helper"),
                role="left",
            )
            self.poe2_gem_helper.show()
            self.poe2_gem_helper.raise_()
            self.poe2_gem_helper.activateWindow()

    def toggle_poe2_passive_helper(self) -> None:
        if self.poe2_passive_helper.isVisible():
            self.poe2_passive_helper.hide()
        else:
            self.poe2_passive_helper.hotkey_label = self.paragon_hotkey_spec
            self.poe2_passive_helper.set_context(self.active_poe2_build, self.lang)
            place_helper_on_secondary_monitor(
                self.poe2_passive_helper,
                prefer_secondary=self.prefer_secondary_monitor,
                saved_layout=self.settings.window_layouts.get("poe2_passive_helper"),
                role="right",
            )
            self.poe2_passive_helper.show()
            self.poe2_passive_helper.raise_()
            self.poe2_passive_helper.activateWindow()

    def _poll_foreground_game(self) -> None:
        if self.game_mode == "auto":
            detected = detect_foreground_game()
            if detected in ("d4", "poe2") and detected != self.effective_game:
                self._apply_effective_game(detected, announce=True)
        if self.effective_game == "poe2" and self.poe2_client_log_watch:
            events = self.poe2_log_watcher.poll()
            if events or (self.show_mini_hud and self.poe2_log_watcher.stats.in_map):
                self._refresh_mini_hud()

    def _on_poe2_log_event(self, ev: Poe2LogEvent) -> None:
        tr_mode = self.lang == "tr"
        if ev.kind == "zone_enter" and ev.zone_bonus is not None:
            zb = ev.zone_bonus
            title = (
                f"★ {zb.act} Kalıcı Bonus: {zb.zone}"
                if tr_mode
                else f"★ {zb.act} Permanent Bonus: {zb.zone}"
            )
            self.overlay.show_notice(
                title,
                f"{zb.reward(self.lang)} — {zb.how(self.lang)}",
                duration_ms=7000,
            )
            if self.triage_sound:
                play_triage_chime("KEEP")
        elif ev.kind == "level_up":
            steps = generate_poe2_leveling_order(self.active_poe2_build, lang=self.lang)
            hint = ""
            for st in steps:
                if f"lv.{ev.level}" in st.level_range.lower() or f"lvl {ev.level}" in st.level_range.lower():
                    hint = st.title
                    break
            if not hint and steps:
                idx = min(len(steps) - 1, max(0, ev.level // 10))
                hint = f"{steps[idx].level_range}: {steps[idx].title}"
            self.overlay.show_notice(
                f"PoE 2 — Seviye {ev.level}!" if tr_mode else f"PoE 2 — Level {ev.level}!",
                hint or ("F4 ile güncel Gem & Spirit adımlarını kontrol et." if tr_mode else "Press F4 to check Gem & Spirit milestones."),
                duration_ms=4500,
            )
        elif ev.kind == "trade_whisper":
            loc = f" • {ev.stash_tab} ({ev.stash_pos})" if ev.stash_tab else ""
            self.overlay.show_notice(
                f"💰 PoE 2 Ticaret Fısıltısı — {ev.buyer}" if tr_mode else f"💰 PoE 2 Trade Whisper — {ev.buyer}",
                f"{ev.trade_item} → {ev.trade_price}{loc}",
                duration_ms=9000,
            )
            if self.triage_sound:
                play_triage_chime("KEEP")

    def _toggle_poe2_log_watch(self, enabled: bool) -> None:
        self.poe2_client_log_watch = bool(enabled)
        self.settings.poe2_client_log_watch = self.poe2_client_log_watch
        self.settings.save()

    def _set_poe2_client_log_path(self, raw_path: str) -> None:
        clean = (raw_path or "").strip()
        self.poe2_client_log_path = clean
        self.settings.poe2_client_log_path = clean
        self.settings.save()
        self.poe2_log_watcher.set_log_path(discover_poe2_client_log_path(clean or None))

    def _apply_effective_game(self, game: str, announce: bool = False) -> None:
        self.effective_game = game
        self.settings.last_active_game = game
        self.settings.save()
        if game == "poe2" and self.triage_enabled:
            self._toggle_triage_mode(False)
        self.tray.setIcon(_create_tray_icon(game))
        self._rebuild_tray_menu()
        self._refresh_mini_hud()
        self._refresh_event_tooltip()
        if self._control_center is not None:
            try:
                if self._control_center.effective_game != game:
                    self._control_center.effective_game = game
                    self._control_center.game_mode = self.game_mode
                    self._control_center._build_ui()
            except RuntimeError:
                pass
        if announce:
            g_lbl = "Path of Exile 2" if game == "poe2" else "Diablo IV"
            detail = (
                f"Ctrl+C / Ctrl+Alt+C anlık değerlendirme aktif • [{self.skill_hotkey_spec}] Gem & Spirit • [{self.paragon_hotkey_spec}] Pasif & Atlas"
                if (game == "poe2" and self.lang == "tr")
                else (
                    f"Ctrl+C / Ctrl+Alt+C instant eval ready • [{self.skill_hotkey_spec}] Gems & Spirit • [{self.paragon_hotkey_spec}] Passives & Atlas"
                    if game == "poe2"
                    else f"[{self.hotkey_spec}] Scan • [{self.triage_hotkey_spec}] Auto-Scan • [{self.skill_hotkey_spec}] Skills"
                )
            )
            self.overlay.show_notice(f"SanctumForge → {g_lbl}", detail, duration_ms=2600)

    def _set_game_mode(self, mode: str) -> None:
        if mode not in ("auto", "d4", "poe2"):
            return
        self.game_mode = mode
        self.settings.game_mode = mode
        self.settings.save()
        if mode in ("d4", "poe2") and mode != self.effective_game:
            self._apply_effective_game(mode, announce=True)
        else:
            self._rebuild_tray_menu()

    def _set_active_poe2_build(self, profile: Poe2BuildProfile, refresh_ui: bool = True) -> None:
        self.poe2_builds = discover_poe2_builds(self.poe2_builds_dir)
        self.active_poe2_build = profile
        self.settings.active_poe2_build_id = profile.id
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        if self._control_center is not None:
            try:
                self._control_center.active_poe2_build = self.active_poe2_build
                if refresh_ui and self._control_center.effective_game == "poe2":
                    self._control_center._build_ui()
            except RuntimeError:
                pass
        self.overlay.show_notice(
            "Aktif PoE 2 Build Değiştirildi" if self.lang == "tr" else "Active PoE 2 Build Switched",
            f"{profile.name} ({profile.ascendancy or profile.class_name})",
            duration_ms=2200,
        )

    def _on_poe2_build_deleted(self, deleted_id: str) -> Poe2BuildProfile | None:
        self.poe2_builds = discover_poe2_builds(self.poe2_builds_dir)
        cur_id = self.active_poe2_build.id if self.active_poe2_build is not None else None
        if cur_id == deleted_id or (cur_id and not any(p.id == cur_id for _f, p in self.poe2_builds)):
            self.active_poe2_build = self.poe2_builds[0][1] if self.poe2_builds else None
            self.settings.active_poe2_build_id = self.active_poe2_build.id if self.active_poe2_build else ""
            self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        return self.active_poe2_build

    def _toggle_poe2_watch(self, enabled: bool) -> None:
        self.poe2_clipboard_watch = enabled
        self.poe2_clipboard_watcher.enabled = enabled
        self.settings.poe2_clipboard_watch = enabled
        self.settings.save()
        self._rebuild_tray_menu()

    def _set_poe2_league(self, league: str) -> None:
        self.poe2_league = (league or "Standard").strip() or "Standard"
        self.settings.poe2_league = self.poe2_league
        self.settings.save()
        self._refresh_mini_hud()

    def _set_poe2_character(self, name: str) -> None:
        clean = (name or "Default").strip() or "Default"
        self.poe2_character = clean
        self.settings.poe2_character = clean
        self.settings.save()

    def _set_poe2_oauth_client_id(self, client_id: str) -> None:
        clean = (client_id or "").strip()
        self.poe2_oauth_client_id = clean
        self.settings.poe2_oauth_client_id = clean
        self.settings.save()

    def _register_poe2_oauth_callback(self, cb) -> bool:
        self._poe2_oauth_callback = cb
        return bool(self.local_bridge.is_running)

    def _dispatch_poe2_oauth_callback(self, params: dict[str, str]) -> tuple[bool, str]:
        if self._poe2_oauth_callback is None:
            return False, "No active GGG OAuth sign-in waiting in SanctumForge."
        cb = self._poe2_oauth_callback
        self._poe2_oauth_callback = None
        return cb(params)

    def _on_poe2_clipboard_item(self, raw_text: str) -> None:
        t0 = time.perf_counter()
        item = parse_poe2_clipboard(raw_text)
        self._last_scanned_poe2_item = item
        other_p2 = [
            p for _fp, p in self.poe2_builds
            if self.active_poe2_build is None or p.id != self.active_poe2_build.id
        ]
        eq_ref = None
        if self.active_poe2_build is not None and not item.is_waystone:
            eq_recs = self.poe2_ledger.get_equipped_list(
                self.active_poe2_build.id, item.slot, character=self.poe2_character
            )
            if len(eq_recs) == 1:
                eq_ref = eq_recs[0].item
            elif len(eq_recs) > 1:
                rank_map = {"UPGRADE": 2, "SIDEGRADE": 1, "DOWNGRADE": 0}
                best = max(
                    eq_recs,
                    key=lambda r: (
                        rank_map.get(
                            compare_poe2_items(item, r.item, self.active_poe2_build, lang=self.lang).status,
                            0,
                        ),
                        compare_poe2_items(item, r.item, self.active_poe2_build, lang=self.lang).score_delta,
                    ),
                )
                eq_ref = best.item
        ev = evaluate_poe2_item(
            item,
            build=self.active_poe2_build,
            lang=self.lang,
            league=self.poe2_league,
            other_builds=other_p2 or None,
            equipped_item=eq_ref,
            economy=self.poe2_economy.snapshot,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        t_url, _ = build_poe2_trade_url(item, league=self.poe2_league)
        self.session.record_scan(
            game="poe2",
            item_name=item.name or item.base_type,
            slot=item.slot,
            verdict=ev.verdict,
            headline=ev.headline,
            trade_url=t_url,
            is_trade_alert=ev.trade_alert is not None,
            alt_match_label=ev.alt_match_label,
        )
        if self.triage_sound and ev.verdict in ("KEEP", "CRAFT", "TRADE", "WAYSTONE_DANGER"):
            play_triage_chime("KEEP" if ev.verdict != "WAYSTONE_DANGER" else "ENCHANT")
        dur = 0 if self.overlay_manual_dismiss else max(self.hide_ms, 7500)
        self.overlay.show_poe2_evaluation(ev, elapsed_ms=elapsed_ms, duration_ms=dur)

    def _on_bridge_poe2_imported(self, res: Poe2ImportResult) -> None:
        if not res.success or res.profile is None:
            return
        self._set_active_poe2_build(res.profile)
        self.overlay.show_notice(
            "Tarayıcıdan PoE 2 Build Aktarıldı!" if self.lang == "tr" else "PoE 2 Build Imported from Browser!",
            f"{res.profile.name} ({len(res.profile.slots)} slot)",
            duration_ms=3400,
        )

    def toggle_skill_helper(self) -> None:
        if self.skill_helper.isVisible():
            self.skill_helper.hide()
        else:
            self.skill_helper.set_context(self.active_build, self.dlc_config, self.lang)
            place_helper_on_secondary_monitor(
                self.skill_helper,
                prefer_secondary=self.prefer_secondary_monitor,
                saved_layout=self.settings.window_layouts.get("skill_helper"),
                role="left",
            )
            self.skill_helper.show()
            self.skill_helper.raise_()
            self.skill_helper.activateWindow()

    def toggle_paragon_helper(self) -> None:
        if self.paragon_helper.isVisible():
            self.paragon_helper.hide()
        else:
            self.paragon_helper.set_context(self.active_build, self.lang)
            place_helper_on_secondary_monitor(
                self.paragon_helper,
                prefer_secondary=self.prefer_secondary_monitor,
                saved_layout=self.settings.window_layouts.get("paragon_helper"),
                role="right",
            )
            self.paragon_helper.show()
            self.paragon_helper.raise_()
            self.paragon_helper.activateWindow()

    def toggle_paragon_game_overlay(self) -> None:
        if self.paragon_helper.game_overlay.is_active():
            self.paragon_helper.hide_game_overlay()
        else:
            self.paragon_helper.set_context(self.active_build, self.lang)
            self.paragon_helper.toggle_game_overlay()

    def _save_window_layout(self, key: str, layout: dict[str, int]) -> None:
        self.settings.window_layouts[key] = dict(layout)
        self.settings.save()

    def _set_active_build(self, profile: BuildProfile) -> None:
        self.builds = discover_builds(self.builds_dir)
        self._base_build = profile
        self.active_stage = (
            "leveling" if (is_leveling_build(profile) and "leveling" in profile.stages) else None
        )
        self._resolve_active_build()
        self.settings.active_d4_build_id = profile.id
        self.settings.active_d4_stage = self.active_stage or ""
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        if self._control_center is not None:
            try:
                self._control_center.active_build = self.active_build
                self._control_center.dlc_adaptation = self.dlc_adaptation
            except RuntimeError:
                pass
        self.overlay.show_notice(
            tr("notice_build_switched", self.lang),
            f"{profile.name} ({profile.class_name})",
            duration_ms=2200,
        )

    def _on_d4_build_deleted(self, deleted_id: str) -> BuildProfile | None:
        self.builds = discover_builds(self.builds_dir)
        cur_id = self._base_build.id if self._base_build is not None else None
        if cur_id == deleted_id or (cur_id and not any(p.id == cur_id for _f, p in self.builds)):
            self._base_build = self.builds[0][1] if self.builds else None
            self.active_stage = None
            self._resolve_active_build()
            self.settings.active_d4_build_id = self._base_build.id if self._base_build else ""
            self.settings.active_d4_stage = ""
            self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        return self.active_build

    def _set_stage(self, stage_id: str | None) -> None:
        self.active_stage = stage_id
        self._resolve_active_build()
        self.settings.active_d4_stage = stage_id or ""
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        if self._control_center is not None:
            try:
                self._control_center.active_build = self.active_build
                self._control_center.dlc_adaptation = self.dlc_adaptation
            except RuntimeError:
                pass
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

    def _set_strictness(self, mode: str) -> None:
        clean = mode if mode in ("relaxed", "balanced", "strict") else "balanced"
        self.loot_strictness = clean  # type: ignore[assignment]
        self.settings.loot_strictness = clean
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_mini_hud()
        labels_tr = {"relaxed": "Rahat (Esnek)", "balanced": "Dengeli", "strict": "Sıkı (Endgame)"}
        labels_en = {"relaxed": "Relaxed", "balanced": "Balanced", "strict": "Strict"}
        lbl = (labels_tr if self.lang == "tr" else labels_en)[clean]
        self.overlay.show_notice(
            "Loot Katılığı Güncellendi" if self.lang == "tr" else "Loot Strictness Updated",
            lbl,
            duration_ms=2000,
        )

    def _toggle_overlay_compact(self, enabled: bool) -> None:
        self.overlay_compact_mode = bool(enabled)
        self.overlay.compact_mode = self.overlay_compact_mode
        self.settings.overlay_compact_mode = self.overlay_compact_mode
        self.settings.save()
        self._rebuild_tray_menu()

    def _toggle_overlay_manual_dismiss(self, enabled: bool) -> None:
        self.overlay_manual_dismiss = bool(enabled)
        self.overlay.manual_dismiss = self.overlay_manual_dismiss
        self.settings.overlay_manual_dismiss = self.overlay_manual_dismiss
        self.settings.save()
        self._rebuild_tray_menu()

    def _toggle_prefer_secondary_monitor(self, enabled: bool) -> None:
        self.prefer_secondary_monitor = bool(enabled)
        self.settings.prefer_secondary_monitor = self.prefer_secondary_monitor
        self.settings.save()

    def _toggle_show_mini_hud(self, enabled: bool) -> None:
        self.show_mini_hud = bool(enabled)
        self.settings.show_mini_hud = self.show_mini_hud
        self.settings.save()
        self._rebuild_tray_menu()
        self._refresh_mini_hud()

    def update_hotkeys(self, mapping: dict[str, str]) -> tuple[bool, str]:
        """Validate, persist, and live-rebind global hotkeys without restarting SanctumForge."""
        proposed = {
            "scan": (mapping.get("scan") or self.hotkey_spec).strip().upper(),
            "triage": (mapping.get("triage") or self.triage_hotkey_spec).strip().upper(),
            "skills": (mapping.get("skills") or self.skill_hotkey_spec).strip().upper(),
            "paragon": (mapping.get("paragon") or self.paragon_hotkey_spec).strip().upper(),
            "next_skill": (mapping.get("next_skill") or self.next_skill_hotkey_spec).strip().upper(),
            "trade": (mapping.get("trade") or self.trade_hotkey_spec).strip().upper(),
        }
        parsed_pairs: dict[tuple[int, int], str] = {}
        for role_k, spec in proposed.items():
            try:
                pair = parse_hotkey(spec)
            except ValueError as exc:
                return False, str(exc)
            if pair in parsed_pairs:
                msg = (
                    f"Aynı kısayol ('{spec}') iki farklı aksiyona atanamaz."
                    if self.lang == "tr"
                    else f"Duplicate hotkey '{spec}' assigned to two actions."
                )
                return False, msg
            parsed_pairs[pair] = role_k

        # Stop existing listeners cleanly
        for listener in (
            self.hotkey_listener,
            self.skill_hotkey_listener,
            self.paragon_hotkey_listener,
            self.triage_hotkey_listener,
            self.next_skill_hotkey_listener,
            self.trade_hotkey_listener,
        ):
            listener.stop()

        self.hotkey_spec = proposed["scan"]
        self.triage_hotkey_spec = proposed["triage"]
        self.skill_hotkey_spec = proposed["skills"]
        self.paragon_hotkey_spec = proposed["paragon"]
        self.next_skill_hotkey_spec = proposed["next_skill"]
        self.trade_hotkey_spec = proposed["trade"]

        self.settings.hotkey_scan = self.hotkey_spec
        self.settings.hotkey_triage = self.triage_hotkey_spec
        self.settings.hotkey_skills = self.skill_hotkey_spec
        self.settings.hotkey_paragon = self.paragon_hotkey_spec
        self.settings.hotkey_next_skill = self.next_skill_hotkey_spec
        self.settings.hotkey_trade = self.trade_hotkey_spec
        self.settings.save()

        self.overlay.hotkey_label = self.hotkey_spec
        self.overlay.trade_hotkey_label = self.trade_hotkey_spec
        self.overlay.triage_hotkey_label = self.triage_hotkey_spec
        self.poe2_gem_helper.hotkey_label = self.skill_hotkey_spec
        self.poe2_gem_helper.next_step_hotkey_label = self.next_skill_hotkey_spec
        self.poe2_gem_helper.passive_hotkey_label = self.paragon_hotkey_spec
        self.poe2_passive_helper.hotkey_label = self.paragon_hotkey_spec
        if self.poe2_gem_helper.isVisible():
            self.poe2_gem_helper._apply_chrome()
        if self.poe2_passive_helper.isVisible():
            self.poe2_passive_helper._apply_chrome()

        self.hotkey_listener = Win32HotkeyListener(self.hotkey_spec, self.signals.hotkey_pressed.emit, hotkey_id=1)
        self.skill_hotkey_listener = Win32HotkeyListener(self.skill_hotkey_spec, self.signals.skill_hotkey_pressed.emit, hotkey_id=2)
        self.paragon_hotkey_listener = Win32HotkeyListener(self.paragon_hotkey_spec, self.signals.paragon_hotkey_pressed.emit, hotkey_id=3)
        self.triage_hotkey_listener = Win32HotkeyListener(self.triage_hotkey_spec, self.signals.triage_hotkey_pressed.emit, hotkey_id=4)
        self.next_skill_hotkey_listener = Win32HotkeyListener(self.next_skill_hotkey_spec, self.signals.next_skill_hotkey_pressed.emit, hotkey_id=5)
        self.trade_hotkey_listener = Win32HotkeyListener(self.trade_hotkey_spec, self.signals.trade_hotkey_pressed.emit, hotkey_id=6)

        errors: list[str] = []
        if self._hotkeys_started:
            for listener in (
                self.hotkey_listener,
                self.triage_hotkey_listener,
                self.skill_hotkey_listener,
                self.paragon_hotkey_listener,
                self.next_skill_hotkey_listener,
                self.trade_hotkey_listener,
            ):
                if not listener.start() and listener.error:
                    errors.append(listener.error)

        self._rebuild_tray_menu()
        self._refresh_mini_hud()
        if errors:
            return False, " | ".join(errors)
        return True, (
            "Kısayollar kaydedildi ve aktif edildi!" if self.lang == "tr" else "Hotkeys saved and active!"
        )

    def _toggle_diablo_only(self, checked: bool) -> None:
        self.diablo_only = checked
        self.hover_watcher.diablo_only = checked
        self.poe2_clipboard_watcher.poe2_only = checked
        self._rebuild_tray_menu()

    def _toggle_triage_mode(self, enabled: bool) -> None:
        self.triage_enabled = enabled
        self._last_triage_fp = None
        self._rebuild_tray_menu()
        self._refresh_mini_hud()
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
        self._resolve_active_build()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        if self._control_center is not None:
            try:
                self._control_center.active_build = self.active_build
                self._control_center.dlc_adaptation = self.dlc_adaptation
            except RuntimeError:
                pass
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
        self._resolve_active_build()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        if self._control_center is not None:
            try:
                self._control_center.active_build = self.active_build
                self._control_center.dlc_adaptation = self.dlc_adaptation
            except RuntimeError:
                pass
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
        self._resolve_active_build()
        self._rebuild_tray_menu()
        self._refresh_helpers()
        self._refresh_event_tooltip()
        self.overlay.show_notice(
            tr("notice_lang_title", self.lang),
            tr("notice_lang_body", self.lang),
            duration_ms=2400,
        )

    def _set_game_ocr_language(self, code: str) -> None:
        clean = code if code in ("en", "tr") else "en"
        self.game_ocr_language = clean
        self.settings.game_ocr_language = clean
        self.settings.save()
        with self._scanner_lock:
            self._scanner = None
        self._rebuild_tray_menu()
        if self._control_center is not None:
            try:
                self._control_center.game_ocr_language = clean
            except RuntimeError:
                pass
        if clean == "tr":
            from d4companion.ocr.winrt_backend import is_winrt_language_available

            if is_winrt_language_available("tr-TR"):
                detail = (
                    "Türkçe oyun kartı okuma (WinRT tr-TR) aktif — arayüz dilinden bağımsızdır."
                    if self.lang == "tr"
                    else "Turkish in-game tooltip OCR (WinRT tr-TR) enabled — independent of UI language."
                )
            else:
                detail = (
                    "Türkçe OCR aktif ancak Windows'ta 'Türkçe (tr-TR)' OCR dil paketi görünmüyor! "
                    "Ayarlar → Dil → Türkçe paketini eklemen önerilir."
                    if self.lang == "tr"
                    else "Turkish OCR enabled, but Windows 'tr-TR' OCR pack was not detected in WinRT."
                )
        else:
            detail = (
                "İngilizce oyun kartı okuma (Önerilen — %100 doğruluk) aktif."
                if self.lang == "tr"
                else "English in-game tooltip OCR (Recommended) enabled."
            )
        self.overlay.show_notice(
            "Oyun Dili (OCR) Güncellendi" if self.lang == "tr" else "Game OCR Language Updated",
            detail,
            duration_ms=3400,
        )

    def mark_last_poe2_item_equipped(self) -> bool:
        """Record the last scanned (or clipboard) PoE 2 gear item into Poe2GearLedger without Alt-Tabbing."""
        item = self._last_scanned_poe2_item
        if item is None:
            cb = QGuiApplication.clipboard()
            txt = (cb.text() or "").strip() if cb else ""
            if is_poe2_clipboard_text(txt):
                item = parse_poe2_clipboard(txt)
                self._last_scanned_poe2_item = item

        title = (
            f"[{self.triage_hotkey_spec}] PoE 2 Takılı Ekipman"
            if self.lang == "tr"
            else f"[{self.triage_hotkey_spec}] PoE 2 Equipped Gear"
        )
        if item is None or item.is_waystone or item.slot in ("unknown", "currency", "gem", "tablet", "relic"):
            self.overlay.show_notice(
                title,
                "Önce PoE 2'de takılı bir ekipmanın üzerinde Ctrl+C yap, ardından bu tuşa bas!"
                if self.lang == "tr"
                else "Hover an equipped gear item in PoE 2, press Ctrl+C, then press this hotkey!",
                duration_ms=2800,
            )
            return False

        bid = self.active_poe2_build.id if self.active_poe2_build else "default"
        sub_slot = self.poe2_ledger.set_equipped(bid, item, character=self.poe2_character)
        self.overlay.show_notice(
            title,
            (
                f"✓ Takılı kaydedildi: [{sub_slot}] {item.name} ({self.poe2_character}) — artık yeni düşenlerle ↑ Yükseltme kıyası yapılır!"
                if self.lang == "tr"
                else f"✓ Saved as equipped: [{sub_slot}] {item.name} ({self.poe2_character}) — future drops now show ↑ UPGRADE deltas!"
            ),
            duration_ms=3000,
        )
        return True

    def _on_triage_hotkey(self) -> None:
        if self.effective_game == "poe2":
            self.mark_last_poe2_item_equipped()
            return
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

    def _toggle_debug_captures(self, enabled: bool) -> None:
        self.debug_captures = bool(enabled)
        self.settings.debug_captures = self.debug_captures
        self.settings.save()
        self._rebuild_tray_menu()

    def _toggle_auto_save_failed(self, enabled: bool) -> None:
        self.auto_save_failed_scans = bool(enabled)
        self.settings.auto_save_failed_scans = self.auto_save_failed_scans
        self.settings.save()
        self._rebuild_tray_menu()

    def open_debug_captures_dir(self) -> None:
        _DEFAULT_DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(_DEFAULT_DEBUG_DIR))  # type: ignore[attr-defined]
        else:
            webbrowser.open(_DEFAULT_DEBUG_DIR.as_uri())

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
        parts = [f"{len(res.profile.slots)} slot"]
        if res.profile.skills is not None:
            sk_cnt = len(res.profile.skills.allocations) or len(res.profile.skills.skill_bar)
            if sk_cnt:
                parts.append(f"{sk_cnt} skill")
        if res.profile.paragon is not None and res.profile.paragon.boards:
            parts.append(f"{len(res.profile.paragon.boards)} paragon")
        self.overlay.show_notice(
            tr("notice_bridge_imported", self.lang),
            f"{res.profile.name} ({', '.join(parts)})",
            duration_ms=3600,
        )
        if self._control_center is not None:
            self._control_center.active_build = self.active_build
            self._control_center.dlc_adaptation = self.dlc_adaptation
            self._control_center._refresh_builds_list(select_id=res.profile.id)

    def scan_character_stats_live(self) -> CharacterStatsSnapshot | None:
        """Capture the screen and OCR Diablo IV's 'C' -> Stats & Materials panel."""
        try:
            frame = capture_screen(target_foreground=False)
            scanner = self._get_scanner()
            snap = scan_character_stats_image(frame.image_bgr, scanner.backend)
            if self.debug_captures or (self.auto_save_failed_scans and (snap is None or snap.parsed_field_count == 0)):
                import json
                from datetime import datetime
                import cv2

                _DEFAULT_DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                tag = "stats_ok" if (snap and snap.parsed_field_count > 0) else "stats_fail"
                cv2.imwrite(str(_DEFAULT_DEBUG_DIR / f"{ts}_{tag}_screen.png"), frame.image_bgr)
                diag = {
                    "timestamp": ts,
                    "tag": tag,
                    "parsed": snap.to_dict() if snap else None,
                    "raw_rows": snap.raw_rows if snap else [],
                }
                (_DEFAULT_DEBUG_DIR / f"{ts}_{tag}_diag.json").write_text(
                    json.dumps(diag, indent=2, ensure_ascii=False), encoding="utf-8"
                )
            return snap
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
            if self.effective_game == "poe2":
                b_lbl = self.active_poe2_build.name if self.active_poe2_build else "—"
                tip = (
                    f"SanctumForge — Path of Exile 2\nAktif Build: {b_lbl}\nCtrl+C / Ctrl+Alt+C Anlık Değerlendirme"
                    if self.lang == "tr"
                    else f"SanctumForge — Path of Exile 2\nActive Build: {b_lbl}\nCtrl+C / Ctrl+Alt+C Instant Evaluation"
                )
                self.tray.setToolTip(tip)
                return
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
        if self.effective_game != "poe2":
            threading.Thread(target=self._get_scanner, name="ocr-warmup", daemon=True).start()
        ok = self.hotkey_listener.start()
        self.triage_hotkey_listener.start()
        self.skill_hotkey_listener.start()
        self.paragon_hotkey_listener.start()
        self.next_skill_hotkey_listener.start()
        self.trade_hotkey_listener.start()
        self._hotkeys_started = True
        self.poe2_clipboard_watcher.start()
        if self.bridge_enabled:
            self.local_bridge.start()
        self._refresh_mini_hud()
        if not self.settings.onboarding_seen:
            QTimer.singleShot(350, self.open_onboarding_wizard)
        if ok:
            if self.effective_game == "poe2":
                b_lbl = self.active_poe2_build.name if self.active_poe2_build else "—"
                self.overlay.show_notice(
                    "SanctumForge Hazır (Path of Exile 2)" if self.lang == "tr" else "SanctumForge Ready (Path of Exile 2)",
                    f"[Ctrl+C / Ctrl+Alt+C] Eşya/Waystone • [{self.skill_hotkey_spec}] Gem & Spirit • [{self.paragon_hotkey_spec}] Pasif & Atlas • {b_lbl}"
                    if self.lang == "tr"
                    else f"[Ctrl+C / Ctrl+Alt+C] Eval • [{self.skill_hotkey_spec}] Gems & Spirit • [{self.paragon_hotkey_spec}] Passives & Atlas • {b_lbl}",
                    duration_ms=3800,
                )
            else:
                build_label = self.active_build.name if self.active_build else "—"
                stage_txt = (
                    f" [{self.active_build.stage_label}]"
                    if (self.active_build and self.active_build.stage_label)
                    else ""
                )
                self.overlay.show_notice(
                    "SanctumForge Hazır (Diablo IV)" if self.lang == "tr" else "SanctumForge Ready (Diablo IV)",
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
        # In Path of Exile 2 mode, F2 toggles/evaluates the copied PoE 2 clipboard item instantly (<5 ms)
        if self.effective_game == "poe2" and not is_triage:
            if (
                self.overlay_manual_dismiss
                and self.overlay.isVisible()
                and getattr(self.overlay, "_showing_kind", "") == "poe2_eval"
            ):
                self.overlay.hide()
                return
            cb = QGuiApplication.clipboard()
            txt = (cb.text() or "").strip() if cb else ""
            if is_poe2_clipboard_text(txt):
                self._on_poe2_clipboard_item(txt)
                return
            self.overlay.show_notice(
                "PoE 2 Eşya Metni Bekleniyor" if self.lang == "tr" else "Copy a PoE 2 Item First",
                "PoE 2'de eşyanın üzerine gelip Ctrl+C (veya tam tier için Ctrl+Alt+C) bas!"
                if self.lang == "tr"
                else "Hover an item or Waystone in Path of Exile 2 and press Ctrl+C (or Ctrl+Alt+C for exact tiers)!",
                duration_ms=2600,
            )
            return

        if self.diablo_only and not ignore_fg_gate and not is_diablo_foreground():
            return
        if not self._scan_lock.acquire(blocking=False):
            return
        threading.Thread(
            target=self._scan_worker, args=(is_triage,), name="d4-scan-worker", daemon=True
        ).start()

    def _scan_worker(self, is_triage: bool) -> None:
        frame = None
        try:
            t0 = time.perf_counter()
            frame = capture_screen(target_foreground=True, debug_dir=None)
            scanner = self._get_scanner()

            if is_triage:
                from d4companion.detection import detect_tooltips

                det_quick = detect_tooltips(
                    frame.image_bgr, mode="fullscreen", cursor_pos=frame.cursor_pos, max_tooltips=1
                )
                if not det_quick.found or det_quick.primary is None:
                    if self._last_triage_fp is not None:
                        self._last_triage_fp = None
                        self.signals.scan_completed.emit(
                            ScanResult(found=False, ocr_engine=scanner.backend.name),
                            None,
                            (frame.monitor_left, frame.monitor_top),
                            True,
                            frame.cursor_pos,
                            "",
                        )
                    return
                fp = compute_crop_fingerprint(det_quick.primary.crop)
                if fp == self._last_triage_fp:
                    return
                self._last_triage_fp = fp

            other_builds = [
                prof
                for _p, prof in self.builds
                if self.active_build is None or prof.id != self.active_build.id
            ]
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
                ocr_lang=self.game_ocr_language,
                other_builds=other_builds,
                strictness=self.loot_strictness,
            )
            res.total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            problem_tag = classify_scan_problem(res)
            if self.debug_captures or (self.auto_save_failed_scans and problem_tag is not None):
                save_scan_debug_bundle(
                    _DEFAULT_DEBUG_DIR,
                    frame,
                    res,
                    is_triage=is_triage,
                    problem_tag=problem_tag,
                    build_id=self.active_build.id if self.active_build else None,
                    stage=self.active_stage,
                )

            anchor_rect = None
            crop_fp = ""
            if res.detection and res.detection.tooltips:
                xs1 = [t.box.x1 for t in res.detection.tooltips]
                ys1 = [t.box.y1 for t in res.detection.tooltips]
                xs2 = [t.box.x2 for t in res.detection.tooltips]
                ys2 = [t.box.y2 for t in res.detection.tooltips]
                anchor_rect = (min(xs1), min(ys1), max(xs2), max(ys2))
                if res.detection.primary is not None:
                    crop_fp = compute_crop_fingerprint(res.detection.primary.crop)

            self.signals.scan_completed.emit(
                res,
                anchor_rect,
                (frame.monitor_left, frame.monitor_top),
                is_triage,
                frame.cursor_pos,
                crop_fp,
            )
        except Exception as exc:
            if frame is not None and (self.debug_captures or self.auto_save_failed_scans):
                save_scan_debug_bundle(
                    _DEFAULT_DEBUG_DIR,
                    frame,
                    None,
                    is_triage=is_triage,
                    problem_tag="exception",
                    error=traceback.format_exc(),
                    build_id=self.active_build.id if self.active_build else None,
                    stage=self.active_stage,
                )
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
        cursor_pos: tuple[int, int] | None = None,
        crop_fp: str = "",
    ) -> None:
        if not res.found or not res.items:
            if is_triage:
                if self.overlay.showing_kind == "triage":
                    self.overlay.hide()
                return
            # Manual dismiss mode: pressing F2 off-tooltip cleanly closes the open card!
            if self.overlay_manual_dismiss and self.overlay.showing_kind in (
                "eval_compact",
                "eval_detailed",
                "compare",
            ):
                self.overlay.hide()
                self._last_card_fp = None
                self._last_card_item_key = None
                return
            self.overlay.show_notice(
                tr("notice_no_tooltip_title", self.lang),
                tr("notice_no_tooltip_body", self.lang, hotkey=self.hotkey_spec),
                duration_ms=2000,
            )
            return

        manual_dur = 0 if self.overlay_manual_dismiss else self.hide_ms

        if res.is_compare_view and len(res.evaluations) == 2 and not is_triage:
            if (
                self.overlay_manual_dismiss
                and self.overlay.showing_kind == "compare"
                and crop_fp
                and crop_fp == self._last_card_fp
            ):
                self.overlay.hide()
                self._last_card_fp = None
                self._last_card_item_key = None
                return
            cand_idx = 1 if (res.items[0].is_equipped and not res.items[1].is_equipped) else 0
            self._last_scanned_d4_item = res.items[cand_idx]
            cand_ev = res.evaluations[cand_idx]
            self.session.record_scan(
                game="d4",
                item_name=cand_ev.item_name,
                slot=cand_ev.slot,
                verdict=cand_ev.verdict,
                headline=cand_ev.headline,
                trade_url=build_d4_trade_url(self._last_scanned_d4_item)
                if cand_ev.slot not in ("gem", "unknown", "nightmare_sigil")
                else None,
                is_trade_alert=cand_ev.trade_alert is not None,
                alt_match_label=cand_ev.alt_build_matches[0].build_name if cand_ev.alt_build_matches else "",
            )
            eq_tag = tr("tag_equipped", self.lang)
            new_tag = tr("tag_new_item", self.lang)
            left_tag = eq_tag if res.items[0].is_equipped else new_tag
            right_tag = eq_tag if res.items[1].is_equipped else new_tag
            if left_tag == right_tag:
                left_tag, right_tag = tr("tag_left", self.lang), tr("tag_right", self.lang)
            self._last_card_fp = crop_fp or None
            self._last_card_item_key = (cand_ev.item_name, cand_ev.slot)
            self.overlay.show_compare_evaluation(
                left_ev=res.evaluations[0],
                right_ev=res.evaluations[1],
                comparison=res.comparison,
                elapsed_ms=res.total_ms,
                anchor_rect=anchor_rect,
                monitor_origin=monitor_origin,
                duration_ms=0 if self.overlay_manual_dismiss else max(self.hide_ms, 8000),
                left_tag=left_tag,
                right_tag=right_tag,
            )
            return

        if res.primary_evaluation is not None:
            ev = res.primary_evaluation
            self._last_scanned_d4_item = res.items[0]
            self.town_checklist.record_evaluation(ev)
            self.session.record_scan(
                game="d4",
                item_name=ev.item_name,
                slot=ev.slot,
                verdict=ev.verdict,
                headline=ev.headline,
                trade_url=build_d4_trade_url(res.items[0])
                if ev.slot not in ("gem", "unknown", "nightmare_sigil")
                else None,
                is_trade_alert=ev.trade_alert is not None,
                alt_match_label=ev.alt_build_matches[0].build_name if ev.alt_build_matches else "",
            )
            if is_triage:
                if self.triage_sound:
                    chime_verdict = (
                        "KEEP"
                        if (
                            ev.trade_alert is not None
                            or ev.codex_upgrade is not None
                            or bool(ev.alt_build_matches)
                        )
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
                        duration_ms=2800,
                        cursor_pos=cursor_pos,
                    )
            else:
                item_key = (ev.item_name, ev.slot)
                same_item = bool(
                    self.overlay.showing_kind in ("eval_compact", "eval_detailed")
                    and (
                        (crop_fp and crop_fp == self._last_card_fp)
                        or (self._last_card_item_key is not None and item_key == self._last_card_item_key)
                    )
                )
                if same_item and self.overlay.showing_kind == "eval_compact":
                    # F2 x 2 on the same item -> instant one-shot Detailed View!
                    self.overlay.show_evaluation(
                        ev,
                        elapsed_ms=res.total_ms,
                        anchor_rect=anchor_rect,
                        monitor_origin=monitor_origin,
                        duration_ms=manual_dur,
                        compact=False,
                    )
                elif same_item and self.overlay.showing_kind == "eval_detailed":
                    # 3rd F2 (or 2nd F2 when detailed is default) -> clean manual close!
                    if self.overlay_manual_dismiss:
                        self.overlay.hide()
                        self._last_card_fp = None
                        self._last_card_item_key = None
                    else:
                        self.overlay.show_evaluation(
                            ev,
                            elapsed_ms=res.total_ms,
                            anchor_rect=anchor_rect,
                            monitor_origin=monitor_origin,
                            duration_ms=manual_dur,
                            compact=self.overlay_compact_mode,
                        )
                else:
                    # Fresh item -> show default mode (Compact by default)
                    self._last_card_fp = crop_fp or None
                    self._last_card_item_key = item_key
                    self.overlay.show_evaluation(
                        ev,
                        elapsed_ms=res.total_ms,
                        anchor_rect=anchor_rect,
                        monitor_origin=monitor_origin,
                        duration_ms=manual_dur,
                        compact=self.overlay_compact_mode,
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
        self._game_detect_timer.stop()
        self.poe2_clipboard_watcher.stop()
        self.local_bridge.stop()
        self.hover_watcher.stop()
        self.hotkey_listener.stop()
        self.triage_hotkey_listener.stop()
        self.skill_hotkey_listener.stop()
        self.paragon_hotkey_listener.stop()
        self.next_skill_hotkey_listener.stop()
        self.trade_hotkey_listener.stop()
        if self._control_center is not None:
            try:
                self._control_center.close()
            except RuntimeError:
                pass
            self._control_center = None
        if self._onboarding_wizard is not None:
            try:
                self._onboarding_wizard.close()
            except RuntimeError:
                pass
            self._onboarding_wizard = None
        self.skill_helper.hide()
        self.paragon_helper.hide_game_overlay()
        self.paragon_helper.hide()
        self.poe2_gem_helper.hide()
        self.poe2_passive_helper.hide()
        self.overlay.hide()
        self.mini_hud.hide()
        self.tray.hide()
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    enable_dpi_awareness()
    parser = argparse.ArgumentParser(
        prog="sanctumforge",
        description="SanctumForge — Dual-Mode Read-Only Build Companion for Diablo IV & Path of Exile 2.",
    )
    parser.add_argument("--game", choices=("auto", "d4", "poe2"), default=None, help="Game mode (auto, d4, or poe2).")
    parser.add_argument("--build", type=Path, default=None, help="Path to active YAML/JSON build profile.")
    parser.add_argument("--stage", default=None, help="Optional build stage (e.g. starter, ancestral, endgame).")
    parser.add_argument("--builds-dir", type=Path, default=_DEFAULT_BUILDS_DIR, help="Directory of Diablo IV build profiles.")
    parser.add_argument("--poe2-builds-dir", type=Path, default=_DEFAULT_POE2_BUILDS_DIR, help="Directory of PoE 2 build profiles.")
    parser.add_argument("--poe2-league", default=None, help="PoE 2 Trade league override (e.g. Standard, Dawn of the Hunt).")
    parser.add_argument("--engine", choices=("winrt", "rapidocr"), default="winrt", help="OCR backend (default: winrt).")
    parser.add_argument("--hotkey", default="F2", help="Global scan hotkey (default: F2).")
    parser.add_argument("--triage-hotkey", default="F3", help="Global Auto-Scan (Town Triage) toggle hotkey (default: F3).")
    parser.add_argument("--skill-hotkey", default="F4", help="Global Skill Tree Helper toggle hotkey (default: F4).")
    parser.add_argument("--paragon-hotkey", default="F5", help="Global Paragon Helper toggle hotkey (default: F5).")
    parser.add_argument("--next-skill-hotkey", default="F6", help="Global Mark Next Skill Point Done hotkey (default: F6).")
    parser.add_argument("--trade-hotkey", default="F7", help="Global 1-Click Trade Price-Check hotkey (default: F7).")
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
            card.adjustSize()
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
        poe2_builds_dir=args.poe2_builds_dir,
        initial_build_path=args.build,
        initial_stage=args.stage,
        initial_game_mode=args.game,
        engine=args.engine,
        hotkey=args.hotkey,
        triage_hotkey=args.triage_hotkey,
        skill_hotkey=args.skill_hotkey,
        paragon_hotkey=args.paragon_hotkey,
        next_skill_hotkey=args.next_skill_hotkey,
        trade_hotkey=args.trade_hotkey,
        diablo_only=not args.any_window,
        hide_ms=args.hide_ms,
        debug_captures=args.debug_captures,
        dlc_config=cli_dlc,
        lang=args.lang,
    )
    if args.poe2_league:
        controller._set_poe2_league(args.poe2_league)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
