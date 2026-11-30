from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from d4companion.builds import BuildProfile, load_build_profile
from d4companion.live import Win32HotkeyListener, capture_screen, is_diablo_foreground
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.pipeline import ScanResult, TooltipScanner

_DEFAULT_BUILDS_DIR = Path(__file__).resolve().parents[3] / "builds"
_DEFAULT_DEBUG_DIR = Path(__file__).resolve().parents[3] / "debug-captures"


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
    for path in sorted(list(builds_dir.glob("*.yaml")) + list(builds_dir.glob("*.yml")) + list(builds_dir.glob("*.json"))):
        try:
            profiles.append((path, load_build_profile(path)))
        except Exception:
            continue
    return profiles


class _ScanSignals(QObject):
    hotkey_pressed = Signal()
    scan_completed = Signal(object, object, object)  # (ScanResult, anchor_rect, monitor_origin)
    notice_ready = Signal(str, str)


class CompanionController:
    """Coordinates hotkey listening, background scan worker, overlay card, and system tray."""

    def __init__(
        self,
        app: QApplication,
        builds_dir: Path = _DEFAULT_BUILDS_DIR,
        initial_build_path: Path | None = None,
        engine: str = "winrt",
        hotkey: str = "F2",
        diablo_only: bool = True,
        hide_ms: int = 6500,
        debug_captures: bool = False,
    ) -> None:
        self.app = app
        self.builds_dir = builds_dir
        self.engine_name = engine
        self.hotkey_spec = hotkey
        self.diablo_only = diablo_only
        self.hide_ms = hide_ms
        self.debug_captures = debug_captures

        self._scan_lock = threading.Lock()
        self._scanner_lock = threading.Lock()
        self._scanner: TooltipScanner | None = None

        self.builds = discover_builds(builds_dir)
        self.active_build: BuildProfile | None = None
        if initial_build_path is not None:
            self.active_build = load_build_profile(initial_build_path)
        elif self.builds:
            self.active_build = self.builds[0][1]

        self.signals = _ScanSignals()
        self.overlay = OverlayCard(hotkey_label=hotkey)

        self.signals.hotkey_pressed.connect(self.trigger_scan)
        self.signals.scan_completed.connect(self._on_scan_completed)
        self.signals.notice_ready.connect(self._on_notice)

        self.tray = self._setup_tray()
        self.hotkey_listener = Win32HotkeyListener(
            hotkey_spec=hotkey,
            on_trigger=self.signals.hotkey_pressed.emit,
        )

    def _get_scanner(self) -> TooltipScanner:
        with self._scanner_lock:
            if self._scanner is None or self._scanner.backend.name != (
                "winrt" if self.engine_name == "winrt" else "rapidocr_d4"
            ):
                self._scanner = TooltipScanner(engine=self.engine_name)
            return self._scanner

    def _setup_tray(self) -> QSystemTrayIcon:
        tray = QSystemTrayIcon(_create_tray_icon(), self.app)
        tray.setToolTip("Diablo IV Build Companion")
        menu = QMenu()

        act_scan = QAction(f"Scan Now ({self.hotkey_spec})", menu)
        act_scan.triggered.connect(lambda: self.trigger_scan(ignore_fg_gate=True))
        menu.addAction(act_scan)

        act_hide = QAction("Hide Overlay", menu)
        act_hide.triggered.connect(self.overlay.hide)
        menu.addAction(act_hide)
        menu.addSeparator()

        # Build switcher submenu
        self._build_menu = menu.addMenu("Active Build")
        self._rebuild_build_menu()

        # OCR engine submenu
        eng_menu = menu.addMenu("OCR Engine")
        eng_group = QActionGroup(eng_menu)
        eng_group.setExclusive(True)
        for key, label in (("winrt", "WinRT (Fast ~75ms)"), ("rapidocr", "RapidOCR D4 ONNX (100% Accuracy)")):
            act = QAction(label, eng_menu, checkable=True)
            act.setChecked(self.engine_name == key)
            act.triggered.connect(lambda checked, k=key: self._set_engine(k))
            eng_group.addAction(act)
            eng_menu.addAction(act)

        menu.addSeparator()

        act_fg = QAction("Only Scan When Diablo IV Focused", menu, checkable=True)
        act_fg.setChecked(self.diablo_only)
        act_fg.toggled.connect(lambda checked: setattr(self, "diablo_only", checked))
        menu.addAction(act_fg)

        act_dbg = QAction("Save Debug Captures", menu, checkable=True)
        act_dbg.setChecked(self.debug_captures)
        act_dbg.toggled.connect(lambda checked: setattr(self, "debug_captures", checked))
        menu.addAction(act_dbg)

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
            act.setChecked(self.active_build is not None and self.active_build.id == prof.id)
            act.triggered.connect(lambda checked, p=prof: self._set_active_build(p))
            group.addAction(act)
            self._build_menu.addAction(act)
        self._build_menu.addSeparator()
        act_reload = QAction("Reload Builds", self._build_menu)
        act_reload.triggered.connect(self._rebuild_build_menu)
        self._build_menu.addAction(act_reload)

    def _set_active_build(self, profile: BuildProfile) -> None:
        self.active_build = profile
        self.overlay.show_notice("Active Build Switched", f"{profile.name} ({profile.class_name})", duration_ms=2000)

    def _set_engine(self, engine: str) -> None:
        self.engine_name = engine
        self.overlay.show_notice("OCR Engine Switched", f"Now using: {engine}", duration_ms=1800)

    def start(self) -> None:
        # Warm up OCR engine in background so the very first live hotkey press is instant
        threading.Thread(target=self._get_scanner, name="ocr-warmup", daemon=True).start()
        ok = self.hotkey_listener.start()
        if ok:
            build_label = self.active_build.name if self.active_build else "No build loaded"
            self.overlay.show_notice(
                "Diablo IV Build Companion Ready",
                f"Hover an item and press [{self.hotkey_spec}]. Active build: {build_label}",
                duration_ms=3000,
            )
        else:
            self.overlay.show_notice(
                "Hotkey Registration Failed",
                self.hotkey_listener.error or f"Could not bind {self.hotkey_spec}. Use tray menu to scan.",
                duration_ms=4500,
            )

    def trigger_scan(self, ignore_fg_gate: bool = False) -> None:
        if self.diablo_only and not ignore_fg_gate and not is_diablo_foreground():
            return
        if not self._scan_lock.acquire(blocking=False):
            return
        threading.Thread(target=self._scan_worker, name="d4-scan-worker", daemon=True).start()

    def _scan_worker(self) -> None:
        try:
            t0 = time.perf_counter()
            frame = capture_screen(
                target_foreground=True,
                debug_dir=_DEFAULT_DEBUG_DIR if self.debug_captures else None,
            )
            scanner = self._get_scanner()
            res = scanner.scan_image(
                frame.image_bgr,
                mode="fullscreen",
                cursor_pos=frame.cursor_pos,
                max_tooltips=2,
                build=self.active_build,
            )
            res.total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            anchor_rect = None
            if res.detection and res.detection.primary is not None:
                b = res.detection.primary.box
                anchor_rect = (b.x1, b.y1, b.x2, b.y2)

            self.signals.scan_completed.emit(res, anchor_rect, (frame.monitor_left, frame.monitor_top))
        except Exception as exc:
            self.signals.notice_ready.emit("Scan Error", str(exc))
        finally:
            self._scan_lock.release()

    def _on_scan_completed(
        self,
        res: ScanResult,
        anchor_rect: tuple[int, int, int, int] | None,
        monitor_origin: tuple[int, int],
    ) -> None:
        if not res.found or not res.items:
            self.overlay.show_notice(
                "No Tooltip Detected",
                "Hover over an item tooltip in Diablo IV and press " + self.hotkey_spec,
                duration_ms=2000,
            )
            return

        if res.primary_evaluation is not None:
            self.overlay.show_evaluation(
                res.primary_evaluation,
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
        self.hotkey_listener.stop()
        self.overlay.hide()
        self.tray.hide()
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="d4companion-overlay",
        description="Diablo IV Build Companion live capture & click-through in-game overlay.",
    )
    parser.add_argument("--build", type=Path, default=None, help="Path to active YAML/JSON build profile.")
    parser.add_argument("--builds-dir", type=Path, default=_DEFAULT_BUILDS_DIR, help="Directory of build profiles.")
    parser.add_argument("--engine", choices=("winrt", "rapidocr"), default="winrt", help="OCR backend (default: winrt).")
    parser.add_argument("--hotkey", default="F2", help="Global scan hotkey (default: F2, e.g. Alt+Q).")
    parser.add_argument("--any-window", action="store_true", help="Allow scanning even when Diablo IV is not focused.")
    parser.add_argument("--hide-ms", type=int, default=6500, help="Overlay auto-hide timeout in ms (default: 6500).")
    parser.add_argument("--debug-captures", action="store_true", help="Save captured screenshots to debug-captures/.")
    parser.add_argument("--preview", type=Path, default=None, help="Preview the overlay using a screenshot file and exit after timeout.")
    parser.add_argument("--snapshot", type=Path, default=None, help="Render --preview overlay card to a PNG image and exit immediately.")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    if args.preview is not None:
        build = load_build_profile(args.build) if args.build else (discover_builds(args.builds_dir)[0][1] if discover_builds(args.builds_dir) else None)
        scanner = TooltipScanner(engine=args.engine, build=build)
        res = scanner.scan_file(args.preview, mode="auto")
        if not res.found or res.primary_evaluation is None:
            print(f"ERROR: {res.error or 'Could not preview image.'}", file=sys.stderr)
            return 1
        card = OverlayCard(hotkey_label=args.hotkey)
        if args.snapshot is not None:
            card.show_evaluation(res.primary_evaluation, elapsed_ms=res.total_ms, duration_ms=0)
            app.processEvents()
            args.snapshot.parent.mkdir(parents=True, exist_ok=True)
            card.grab().save(str(args.snapshot))
            card.hide()
            return 0
        card.show_evaluation(res.primary_evaluation, elapsed_ms=res.total_ms, duration_ms=args.hide_ms)
        card._hide_timer.timeout.connect(app.quit)
        return app.exec()

    controller = CompanionController(
        app=app,
        builds_dir=args.builds_dir,
        initial_build_path=args.build,
        engine=args.engine,
        hotkey=args.hotkey,
        diablo_only=not args.any_window,
        hide_ms=args.hide_ms,
        debug_captures=args.debug_captures,
    )
    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
