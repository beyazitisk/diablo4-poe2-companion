from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from d4companion.builds import BuildProfile, audit_character, load_build_profile
from d4companion.data import DlcConfig
from d4companion.live import (
    HoverIdleWatcher,
    Win32HotkeyListener,
    capture_screen,
    compute_crop_fingerprint,
    fetch_world_event_status,
    is_diablo_foreground,
    play_triage_chime,
)
from d4companion.overlay.audit_dialog import AuditDialog
from d4companion.overlay.beginner_hub import BeginnerHubDialog
from d4companion.overlay.build_manager import BuildManagerDialog
from d4companion.overlay.import_dialog import ImportBuildDialog
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.overlay.paragon_helper import ParagonHelperWindow
from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
from d4companion.paths import get_builds_dir, get_runtime_root
from d4companion.pipeline import ScanResult, TooltipScanner
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings

_DEFAULT_BUILDS_DIR = get_builds_dir()
_DEFAULT_DEBUG_DIR = get_runtime_root() / "debug-captures"


def _create_tray_icon() -> QIcon:
    """Programmatically draw a crisp dark crimson/gold Diablo-themed D4 tray icon."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#1a1412"))
    painter.setPen(QPen(QColor("#c89b3c"), 4))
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
    skill_hotkey_pressed = Signal()
    paragon_hotkey_pressed = Signal()
    triage_triggered = Signal()
    scan_completed = Signal(object, object, object, bool)  # (ScanResult, anchor_rect, monitor_origin, is_triage)
    notice_ready = Signal(str, str)


class CompanionController:
    """Coordinates hotkeys (F2/F4/F5), scanner, GearLedger, Skill/Paragon helpers, DLC config, TR/EN & Tray."""

    def __init__(
        self,
        app: QApplication,
        builds_dir: Path = _DEFAULT_BUILDS_DIR,
        initial_build_path: Path | None = None,
        initial_stage: str | None = None,
        engine: str = "winrt",
        hotkey: str = "F2",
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

        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self.lang = self.settings.language

        self._scan_lock = threading.Lock()
        self._scanner_lock = threading.Lock()
        self._scanner: TooltipScanner | None = None
        self._last_triage_fp: str | None = None

        self.ledger = GearLedger(ledger_path) if ledger_path is not None else GearLedger()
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
        self.signals.skill_hotkey_pressed.connect(self.toggle_skill_helper)
        self.signals.paragon_hotkey_pressed.connect(self.toggle_paragon_helper)
        self.signals.triage_triggered.connect(lambda: self.trigger_scan(is_triage=True))
        self.signals.scan_completed.connect(self._on_scan_completed)
        self.signals.notice_ready.connect(self._on_notice)

        self.tray = self._setup_tray()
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
        self.hover_watcher = HoverIdleWatcher(
            on_idle_hover=self.signals.triage_triggered.emit,
            idle_ms=420,
            diablo_only=diablo_only,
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
                self._scanner = TooltipScanner(engine=self.engine_name, ledger=self.ledger)
            return self._scanner

    def _setup_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(_create_tray_icon(), self.app)
        tray.setToolTip("Diablo IV Build Companion")
        menu = QMenu()

        act_scan = QAction(f"Scan Item Now ({self.hotkey_spec})", menu)
        act_scan.triggered.connect(lambda: self.trigger_scan(ignore_fg_gate=True, is_triage=False))
        menu.addAction(act_scan)

        act_skill = QAction(f"Skill Tree Helper ({self.skill_hotkey_spec})...", menu)
        act_skill.triggered.connect(self.toggle_skill_helper)
        menu.addAction(act_skill)

        act_paragon = QAction(f"Paragon & Glyph Helper ({self.paragon_hotkey_spec})...", menu)
        act_paragon.triggered.connect(self.toggle_paragon_helper)
        menu.addAction(act_paragon)

        act_hub = QAction("Beginner Hub / No-DLC Guide / Glossary...", menu)
        act_hub.triggered.connect(lambda: self._open_beginner_hub(initial_tab=1))
        menu.addAction(act_hub)

        act_town = QAction("Town Return Checklist (By NPC)...", menu)
        act_town.triggered.connect(lambda: self._open_beginner_hub(initial_tab=5))
        menu.addAction(act_town)

        act_audit = QAction("Audit My Build (Farm & Obols)...", menu)
        act_audit.triggered.connect(self._open_audit_dialog)
        menu.addAction(act_audit)

        act_mgr = QAction("Build Manager & Website Importer...", menu)
        act_mgr.triggered.connect(self._open_build_manager)
        menu.addAction(act_mgr)

        act_events = QAction("World Events (Helltide / Boss / Legion)", menu)
        act_events.triggered.connect(self._show_world_events_notice)
        menu.addAction(act_events)

        act_hide = QAction("Hide Overlay", menu)
        act_hide.triggered.connect(self.overlay.hide)
        menu.addAction(act_hide)
        menu.addSeparator()

        # Build switcher submenu
        self._build_menu = menu.addMenu("Active Build")
        self._rebuild_build_menu()

        # Progression Stage submenu
        self._stage_menu = menu.addMenu("Build Stage")
        self._rebuild_stage_menu()

        # Granular DLC Ownership submenu
        dlc_menu = menu.addMenu("DLC Ownership (Base Game / Expansions)")
        self._act_voh = QAction("Vessel of Hatred (Runewords / Mercs / Undercity)", dlc_menu, checkable=True)
        self._act_voh.setChecked(self.dlc_config.vessel_of_hatred)
        self._act_voh.toggled.connect(self._toggle_voh)
        dlc_menu.addAction(self._act_voh)

        self._act_loh = QAction("Lord of Hatred (Talisman / Charms / Horadric Cube)", dlc_menu, checkable=True)
        self._act_loh.setChecked(self.dlc_config.lord_of_hatred)
        self._act_loh.toggled.connect(self._toggle_loh)
        dlc_menu.addAction(self._act_loh)

        dlc_menu.addSeparator()
        act_nodlc_guide = QAction("Open No-DLC Alternatives Guide...", dlc_menu)
        act_nodlc_guide.triggered.connect(lambda: self._open_beginner_hub(initial_tab=1))
        dlc_menu.addAction(act_nodlc_guide)

        # Coach Language submenu (OCR stays English!)
        lang_menu = menu.addMenu("Coach Language (TR / EN)")
        lang_group = QActionGroup(lang_menu)
        lang_group.setExclusive(True)
        for code, lbl in (("en", "English"), ("tr", "Türkçe (OCR stays English)")):
            act_l = QAction(lbl, lang_menu, checkable=True)
            act_l.setChecked(self.lang == code)
            act_l.triggered.connect(lambda checked, c=code: self._set_language(c))
            lang_group.addAction(act_l)
            lang_menu.addAction(act_l)

        # OCR engine submenu
        eng_menu = menu.addMenu("OCR Engine")
        eng_group = QActionGroup(eng_menu)
        eng_group.setExclusive(True)
        for key, label in (
            ("winrt", "WinRT (Fast ~75ms)"),
            ("rapidocr", "RapidOCR D4 ONNX (100% Accuracy)"),
        ):
            act = QAction(label, eng_menu, checkable=True)
            act.setChecked(self.engine_name == key)
            act.triggered.connect(lambda checked, k=key: self._set_engine(k))
            eng_group.addAction(act)
            eng_menu.addAction(act)

        menu.addSeparator()

        # Opt-in Fast Town Triage mode
        act_triage = QAction("Town Triage Mode (Hover Auto-Scan)", menu, checkable=True)
        act_triage.setChecked(False)
        act_triage.toggled.connect(self._toggle_triage_mode)
        menu.addAction(act_triage)

        act_chime = QAction("Triage Audio Ping on Keep/Enchant", menu, checkable=True)
        act_chime.setChecked(self.triage_sound)
        act_chime.toggled.connect(lambda checked: setattr(self, "triage_sound", checked))
        menu.addAction(act_chime)

        menu.addSeparator()

        act_fg = QAction("Only Scan When Diablo IV Focused", menu, checkable=True)
        act_fg.setChecked(self.diablo_only)
        act_fg.toggled.connect(self._toggle_diablo_only)
        menu.addAction(act_fg)

        act_dbg = QAction("Save Debug Captures", menu, checkable=True)
        act_dbg.setChecked(self.debug_captures)
        act_dbg.toggled.connect(lambda checked: setattr(self, "debug_captures", checked))
        menu.addAction(act_dbg)

        act_reset_gear = QAction("Reset Saved Equipped Gear", menu)
        act_reset_gear.triggered.connect(self._reset_equipped_gear)
        menu.addAction(act_reset_gear)

        menu.addSeparator()

        act_quit = QAction("Quit", menu)
        act_quit.triggered.connect(self.shutdown)
        menu.addAction(act_quit)

        tray.setContextMenu(menu)
        tray.show()
        return tray

    def _rebuild_build_menu(self) -> None:
        self._build_menu.clear()
        self.builds = discover_builds(self.builds_dir)
        group = QActionGroup(self._build_menu)
        group.setExclusive(True)
        for _path, prof in self.builds:
            act = QAction(f"{prof.name} ({prof.class_name})", self._build_menu, checkable=True)
            act.setChecked(self._base_build is not None and self._base_build.id == prof.id)
            act.triggered.connect(lambda checked, p=prof: self._set_active_build(p))
            group.addAction(act)
            self._build_menu.addAction(act)
        self._build_menu.addSeparator()

        act_import = QAction("Import Build (URL or Paste)...", self._build_menu)
        act_import.triggered.connect(self._open_import_dialog)
        self._build_menu.addAction(act_import)

        act_reload = QAction("Reload Builds", self._build_menu)
        act_reload.triggered.connect(self._rebuild_build_menu)
        self._build_menu.addAction(act_reload)

    def _rebuild_stage_menu(self) -> None:
        self._stage_menu.clear()
        group = QActionGroup(self._stage_menu)
        group.setExclusive(True)

        act_def = QAction("Default (Base Profile)", self._stage_menu, checkable=True)
        act_def.setChecked(self.active_stage is None)
        act_def.triggered.connect(lambda checked: self._set_stage(None))
        group.addAction(act_def)
        self._stage_menu.addAction(act_def)

        if self._base_build is not None and self._base_build.stages:
            self._stage_menu.addSeparator()
            for stage_id, st in self._base_build.stages.items():
                act = QAction(st.label, self._stage_menu, checkable=True)
                act.setChecked(self.active_stage == stage_id)
                act.triggered.connect(lambda checked, sid=stage_id: self._set_stage(sid))
                group.addAction(act)
                self._stage_menu.addAction(act)

    def _set_active_build(self, profile: BuildProfile) -> None:
        self._base_build = profile
        self.active_stage = None
        self._resolve_active_build()
        self._rebuild_stage_menu()
        self._refresh_helpers()
        self.overlay.show_notice(
            "Active Build Switched", f"{profile.name} ({profile.class_name})", duration_ms=2200
        )

    def _set_stage(self, stage_id: str | None) -> None:
        self.active_stage = stage_id
        self._resolve_active_build()
        label = self.active_build.stage_label if self.active_build else "Default"
        self.overlay.show_notice(
            "Build Stage Switched",
            f"Active stage: {label or 'Default (Base Profile)'}",
            duration_ms=2200,
        )

    def _set_engine(self, engine: str) -> None:
        self.engine_name = engine
        self.overlay.show_notice("OCR Engine Switched", f"Now using: {engine}", duration_ms=1800)

    def _refresh_helpers(self) -> None:
        if self.skill_helper.isVisible():
            self.skill_helper.set_context(self.active_build, self.dlc_config, self.lang)
        if self.paragon_helper.isVisible():
            self.paragon_helper.set_context(self.active_build, self.lang)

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

    def _open_beginner_hub(self, initial_tab: int = 0) -> None:
        dlg = BeginnerHubDialog(
            build=self.active_build,
            dlc_config=self.dlc_config,
            progress=self.progress,
            ledger=self.ledger,
            town_checklist=self.town_checklist,
            lang=self.lang,
            torment_tier=self.settings.torment_tier,
            initial_tab=initial_tab,
        )
        dlg.exec()

    def _refresh_event_tooltip(self) -> None:
        try:
            st = fetch_world_event_status(allow_network=False)
            self.tray.setToolTip(f"Diablo IV Build Companion\n{st.format_short(lang=self.lang)}")
        except Exception:
            pass

    def _show_world_events_notice(self) -> None:
        def _worker() -> None:
            st = fetch_world_event_status(allow_network=True, timeout_s=2.5)
            title = "Diablo IV Dünya Etkinlikleri" if self.lang == "tr" else "Diablo IV World Events"
            self.signals.notice_ready.emit(title, st.format_short(lang=self.lang))

        threading.Thread(target=_worker, name="world-events-fetch", daemon=True).start()

    def _toggle_voh(self, enabled: bool) -> None:
        self.settings.vessel_of_hatred = enabled
        self.settings.save()
        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self._refresh_helpers()
        self.overlay.show_notice(
            "DLC Ayarı Güncellendi" if self.lang == "tr" else "DLC Setting Updated",
            self.dlc_config.label(self.lang),
            duration_ms=2600,
        )

    def _toggle_loh(self, enabled: bool) -> None:
        self.settings.lord_of_hatred = enabled
        self.settings.save()
        self.dlc_config = self.settings.dlc_config
        self.owns_dlc = self.dlc_config.any_dlc
        self._refresh_helpers()
        self.overlay.show_notice(
            "DLC Ayarı Güncellendi" if self.lang == "tr" else "DLC Setting Updated",
            self.dlc_config.label(self.lang),
            duration_ms=2600,
        )

    def _set_language(self, code: str) -> None:
        self.lang = code
        self.overlay.lang = code
        self.settings.language = code
        self.settings.save()
        self._refresh_helpers()
        self._refresh_event_tooltip()
        self.overlay.show_notice(
            "Koç Dili: Türkçe" if code == "tr" else "Coach Language: English",
            "Overlay rehberliği artık Türkçe (oyun OCR İngilizce kalır)."
            if code == "tr"
            else "Overlay coaching switched to English.",
            duration_ms=2400,
        )

    def _toggle_diablo_only(self, checked: bool) -> None:
        self.diablo_only = checked
        self.hover_watcher.diablo_only = checked

    def _toggle_triage_mode(self, enabled: bool) -> None:
        self.triage_enabled = enabled
        self._last_triage_fp = None
        if enabled:
            self.hover_watcher.start()
            self.overlay.show_notice(
                "Town Triage Mode ON",
                "Hover over items in your bag (~0.4s pause) for instant badges + ping on keeps.",
                duration_ms=2800,
            )
        else:
            self.hover_watcher.stop()
            self.overlay.show_notice("Town Triage Mode OFF", f"Back to manual [{self.hotkey_spec}] scans.", duration_ms=2000)

    def _reset_equipped_gear(self) -> None:
        if self.active_build is not None:
            self.ledger.clear_build(self.active_build.id)
            self.overlay.show_notice(
                "Equipped Gear Ledger Cleared",
                f"Cleared saved equipped slots for {self.active_build.name}.",
                duration_ms=2200,
            )

    def _open_audit_dialog(self) -> None:
        if self.active_build is None:
            self.overlay.show_notice("No Active Build", "Load or import a build profile first.", duration_ms=2400)
            return
        report = audit_character(self.active_build, self.ledger, dlc_config=self.dlc_config, lang=self.lang)
        dlg = AuditDialog(report, on_reset_ledger=self._reset_equipped_gear)
        dlg.exec()

    def _open_build_manager(self) -> None:
        dlg = BuildManagerDialog(
            builds_dir=self.builds_dir,
            active_build_id=self._base_build.id if self._base_build else None,
            on_activate_build=self._on_manager_activate_build,
        )
        dlg.exec()
        self._rebuild_build_menu()
        self._rebuild_stage_menu()

    def _on_manager_activate_build(self, prof: BuildProfile) -> None:
        self._base_build = prof
        self.active_stage = None
        self._resolve_active_build()
        self._rebuild_build_menu()
        self._rebuild_stage_menu()
        self._refresh_helpers()
        self.overlay.show_notice(
            "Active Build Updated",
            f"{prof.name} ({prof.class_name}, {len(prof.slots)} slots)",
            duration_ms=2600,
        )

    def _open_import_dialog(self) -> None:
        dlg = ImportBuildDialog(self.builds_dir)
        if dlg.exec() and dlg.result_import and dlg.result_import.profile:
            prof = dlg.result_import.profile
            self._base_build = prof
            self.active_stage = None
            self._resolve_active_build()
            self._rebuild_build_menu()
            self._rebuild_stage_menu()
            self._refresh_helpers()
            warn_txt = f" ({len(dlg.result_import.warnings)} warning(s))" if dlg.result_import.warnings else ""
            self.overlay.show_notice(
                "Build Imported & Activated",
                f"{prof.name} ({len(prof.slots)} slots){warn_txt}",
                duration_ms=3200,
            )

    def start(self) -> None:
        threading.Thread(target=self._get_scanner, name="ocr-warmup", daemon=True).start()
        ok = self.hotkey_listener.start()
        self.skill_hotkey_listener.start()
        self.paragon_hotkey_listener.start()
        if ok:
            build_label = self.active_build.name if self.active_build else "No build loaded"
            stage_txt = f" [{self.active_build.stage_label}]" if (self.active_build and self.active_build.stage_label) else ""
            if self.lang == "tr":
                msg = (
                    f"[{self.hotkey_spec}] Tara • [{self.skill_hotkey_spec}] Skill Tree • "
                    f"[{self.paragon_hotkey_spec}] Paragon • {build_label}{stage_txt} ({self.dlc_config.label('tr')})"
                )
            else:
                msg = (
                    f"[{self.hotkey_spec}] Scan • [{self.skill_hotkey_spec}] Skills • "
                    f"[{self.paragon_hotkey_spec}] Paragon • {build_label}{stage_txt} ({self.dlc_config.label('en')})"
                )
            self.overlay.show_notice("Diablo IV Build Companion Ready", msg, duration_ms=3400)
        else:
            self.overlay.show_notice(
                "Hotkey Registration Failed",
                self.hotkey_listener.error or f"Could not bind {self.hotkey_spec}. Use tray menu to scan.",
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

            # Fast deduplication in Triage mode before running OCR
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
                dlc_config=self.dlc_config,
                lang=self.lang,
            )
            res.total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            anchor_rect = None
            if res.detection and res.detection.tooltips:
                # Use union bounding box of all detected tooltips so Compare View never covers either tooltip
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
                self.signals.notice_ready.emit("Scan Error", str(exc))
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
                    "No Tooltip Detected",
                    "Hover over an item tooltip in Diablo IV and press " + self.hotkey_spec,
                    duration_ms=2000,
                )
            return

        # Compare View (2 tooltips detected side-by-side)
        if res.is_compare_view and len(res.evaluations) == 2 and not is_triage:
            left_tag = "EQUIPPED" if res.items[0].is_equipped else "NEW ITEM"
            right_tag = "EQUIPPED" if res.items[1].is_equipped else "NEW ITEM"
            if left_tag == right_tag:
                left_tag, right_tag = "Left Tooltip", "Right Tooltip"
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
                    play_triage_chime(ev.verdict)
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
                f"{item.name} ({item.rarity.title()})",
                f"No build profile selected. Parsed {len(item.affixes)} affixes in {res.total_ms:.0f} ms.",
                duration_ms=self.hide_ms,
            )

    def _on_notice(self, title: str, detail: str) -> None:
        self.overlay.show_notice(title, detail, duration_ms=3000)

    def shutdown(self) -> None:
        self._event_timer.stop()
        self.hover_watcher.stop()
        self.hotkey_listener.stop()
        self.skill_hotkey_listener.stop()
        self.paragon_hotkey_listener.stop()
        self.skill_helper.hide()
        self.paragon_helper.hide()
        self.overlay.hide()
        self.tray.hide()
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion-overlay",
        description="Diablo IV Build Companion live capture & click-through in-game overlay.",
    )
    parser.add_argument("--build", type=Path, default=None, help="Path to active YAML/JSON build profile.")
    parser.add_argument("--stage", default=None, help="Optional build stage (e.g. starter, ancestral, endgame).")
    parser.add_argument("--builds-dir", type=Path, default=_DEFAULT_BUILDS_DIR, help="Directory of build profiles.")
    parser.add_argument("--engine", choices=("winrt", "rapidocr"), default="winrt", help="OCR backend (default: winrt).")
    parser.add_argument("--hotkey", default="F2", help="Global scan hotkey (default: F2, e.g. Alt+Q).")
    parser.add_argument("--skill-hotkey", default="F4", help="Global Skill Tree Helper toggle hotkey (default: F4).")
    parser.add_argument("--paragon-hotkey", default="F5", help="Global Paragon Helper toggle hotkey (default: F5).")
    parser.add_argument("--any-window", action="store_true", help="Allow scanning even when Diablo IV is not focused.")
    parser.add_argument("--hide-ms", type=int, default=6500, help="Overlay auto-hide timeout in ms (default: 6500).")
    parser.add_argument("--debug-captures", action="store_true", help="Save captured screenshots to debug-captures/.")
    parser.add_argument("--voh", action="store_true", help="Enable Vessel of Hatred DLC features.")
    parser.add_argument("--loh", action="store_true", help="Enable Lord of Hatred DLC features.")
    parser.add_argument(
        "--owns-dlc",
        action="store_true",
        help="Enable all expansion DLC recommendations (Vessel of Hatred + Lord of Hatred).",
    )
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
            left_tag = "EQUIPPED" if res.items[0].is_equipped else "NEW ITEM"
            right_tag = "EQUIPPED" if res.items[1].is_equipped else "NEW ITEM"
            if left_tag == right_tag:
                left_tag, right_tag = "Left Tooltip", "Right Tooltip"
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
