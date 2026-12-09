from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from d4companion.builds import (
    AffixPriority,
    BuildProfile,
    ParagonBoardSpec,
    ParagonBuildSpec,
    SlotRules,
    evaluate_item,
)
from d4companion.data import DlcConfig
from d4companion.models import Affix, Item
from d4companion.overlay.app import CompanionController
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.monitor_utils import compute_secondary_position
from d4companion.overlay.overlay_window import MiniHudStrip, OverlayCard
from d4companion.overlay.paragon_helper import ParagonHelperWindow
from d4companion.pipeline import ScanResult
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings


def _sample_build() -> BuildProfile:
    return BuildProfile(
        id="rogue_ux_test",
        name="Shadow Rogue UX",
        class_name="Rogue",
        min_item_power=750,
        slots={
            "helm": SlotRules(
                slot="helm",
                min_rarity="rare",
                min_matches_keep=2,
                affixes=[
                    AffixPriority("dexterity", "core", display_name="Dexterity"),
                    AffixPriority("maximum_life", "core", display_name="Maximum Life"),
                    AffixPriority("cooldown_reduction", "high", display_name="Cooldown Reduction"),
                ],
                recommended_tempers=["Maximum Life"],
            ),
            "ring": SlotRules(
                slot="ring",
                min_rarity="rare",
                min_matches_keep=2,
                affixes=[
                    AffixPriority("dexterity", "core", display_name="Dexterity"),
                    AffixPriority("vulnerable_damage", "core", display_name="Vulnerable Damage"),
                ],
            ),
        },
        paragon=ParagonBuildSpec(
            boards=[
                ParagonBoardSpec(
                    index=1,
                    board_id="Paragon_Rogue_00",
                    name="Start",
                    rotation=0,
                    glyph="Exploit",
                    allocated_indices=[304, 136, 10],
                    socket_index=136,
                    gate_indices=[10],
                ),
                ParagonBoardSpec(
                    index=2,
                    board_id="Paragon_Rogue_01",
                    name="Eldritch Bounty",
                    rotation=90,
                    glyph="Combat",
                    allocated_indices=[430, 120, 10],
                    socket_index=120,
                    gate_indices=[10, 430],
                ),
            ],
            glyph_priority=["Exploit", "Combat"],
        ),
    )


def test_secondary_monitor_geometry_and_settings_persistence(tmp_path: Path) -> None:
    # 1. Monitor 2 positioning math keeps helpers squarely inside Monitor 2 (e.g. X=1920..3840)
    sec_rect = QRect(1920, 0, 1920, 1040)
    cx, cy = compute_secondary_position(sec_rect, 1180, 720, role="center")
    assert 1920 <= cx < 3840 - 1180
    assert 0 <= cy < 1040 - 720

    lx, _ly = compute_secondary_position(sec_rect, 460, 760, role="left")
    rx, _ry = compute_secondary_position(sec_rect, 500, 800, role="right")
    assert lx == 1920 + 18
    assert rx > lx

    # 2. UserSettings persists all 5 UX fields + custom hotkeys cleanly
    sp = tmp_path / "user_settings.json"
    st = UserSettings(
        prefer_secondary_monitor=True,
        overlay_manual_dismiss=True,
        show_mini_hud=True,
        hotkey_scan="Alt+Q",
        hotkey_triage="Alt+W",
        hotkey_skills="Alt+E",
        hotkey_paragon="Alt+R",
        hotkey_next_skill="Alt+D",
        hotkey_trade="Alt+F",
    )
    st.save(sp)
    reloaded = UserSettings.load(sp)
    assert reloaded.prefer_secondary_monitor is True
    assert reloaded.overlay_manual_dismiss is True
    assert reloaded.show_mini_hud is True
    assert reloaded.hotkey_scan == "Alt+Q"
    assert reloaded.hotkey_triage == "Alt+W"
    assert reloaded.hotkey_trade == "Alt+F"


def test_f2_manual_toggle_detail_cycle_and_f3_cursor_badge(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    assert app is not None

    bdir = tmp_path / "builds"
    bdir.mkdir()
    ctrl = CompanionController(
        app=app,
        builds_dir=bdir,
        lang="tr",
        ledger_path=tmp_path / "gear.json",
        settings_path=tmp_path / "settings.json",
    )
    build = _sample_build()
    ctrl._base_build = build
    ctrl._resolve_active_build()
    assert ctrl.overlay_manual_dismiss is True

    helm = Item(
        name="SHADOW HOOD",
        rarity="legendary",
        slot="helm",
        item_type="Legendary Helm",
        item_power=850,
        affixes=[
            Affix("dexterity", "Dexterity", "+95 Dexterity", value=95.0),
            Affix("maximum_life", "Maximum Life", "+1050 Maximum Life", value=1050.0),
        ],
    )
    ring = Item(
        name="JUNK BAND",
        rarity="legendary",
        slot="ring",
        item_type="Legendary Ring",
        item_power=850,
        affixes=[Affix("life_on_hit", "Life On Hit", "+100 Life On Hit", value=100.0)],
    )
    ev_helm = evaluate_item(helm, ctrl.active_build, lang="tr")
    ev_ring = evaluate_item(ring, ctrl.active_build, lang="tr")
    res_helm = ScanResult(found=True, items=[helm], evaluations=[ev_helm], total_ms=48.0)
    res_ring = ScanResult(found=True, items=[ring], evaluations=[ev_ring], total_ms=42.0)

    # 1st F2 on Helm -> Compact card stays open (timer NOT active!)
    ctrl._on_scan_completed(res_helm, (500, 200, 820, 600), (0, 0), False, (520, 220), "fp_helm")
    assert ctrl.overlay.isVisible() is True
    assert ctrl.overlay.showing_kind == "eval_compact"
    assert ctrl.overlay._hide_timer.isActive() is False

    # 2nd F2 on SAME Helm -> instant Detailed View!
    ctrl._on_scan_completed(res_helm, (500, 200, 820, 600), (0, 0), False, (520, 220), "fp_helm")
    assert ctrl.overlay.isVisible() is True
    assert ctrl.overlay.showing_kind == "eval_detailed"
    assert ctrl.overlay._hide_timer.isActive() is False

    # 3rd F2 on SAME Helm -> cleanly closes!
    ctrl._on_scan_completed(res_helm, (500, 200, 820, 600), (0, 0), False, (520, 220), "fp_helm")
    assert ctrl.overlay.isVisible() is False

    # 1st F2 on Helm -> open Compact -> F2 on DIFFERENT Ring -> switches to Ring Compact!
    ctrl._on_scan_completed(res_helm, (500, 200, 820, 600), (0, 0), False, (520, 220), "fp_helm")
    assert ctrl.overlay.showing_kind == "eval_compact"
    ctrl._on_scan_completed(res_ring, (500, 200, 820, 600), (0, 0), False, (520, 220), "fp_ring")
    assert ctrl.overlay.isVisible() is True
    assert ctrl.overlay.showing_kind == "eval_compact"
    assert "JUNK BAND" in ctrl.overlay._body.text()

    # F2 off-tooltip (found=False) while card is open -> cleanly dismisses without notice spam!
    ctrl._on_scan_completed(ScanResult(found=False), None, (0, 0), False, (100, 100), "")
    assert ctrl.overlay.isVisible() is False

    # F3 Town Triage ultra-minimal cursor badge -> renders 1-line badge & hides cleanly when cursor leaves tooltip
    ctrl.triage_sound = False
    ctrl._on_scan_completed(res_helm, (500, 200, 820, 600), (0, 0), True, (610, 310), "fp_helm")
    assert ctrl.overlay.isVisible() is True
    assert ctrl.overlay.showing_kind == "triage"
    assert "SHADOW HOOD" in ctrl.overlay._body.text()
    ctrl._on_scan_completed(ScanResult(found=False), None, (0, 0), True, (100, 100), "")
    assert ctrl.overlay.isVisible() is False

    ctrl.tray.hide()
    ctrl.mini_hud.close()
    ctrl.overlay.close()
    ctrl.skill_helper.close()
    ctrl.paragon_helper.close()


def test_paragon_next_and_align_live_hotkeys_and_mini_hud(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    assert app is not None
    build = _sample_build()

    # 1. Paragon 1-click "Next Board & Align" advances board, syncs F5, and launches 2-point calibrator
    helper = ParagonHelperWindow(progress=ProgressStore(tmp_path / "prog.json"), lang="tr")
    helper.set_context(build, "tr")
    helper.toggle_game_overlay()
    ov = helper.game_overlay
    assert ov.board_index == 0
    assert ov._btn_next_align.isEnabled() is True
    assert ov.advance_and_calibrate() is True
    assert ov.board_index == 1
    assert helper._board_idx == 1
    assert ov.calibrator.isVisible() is True
    assert ov._btn_next_align.isEnabled() is False  # On last board
    ov.calibrator.cancel()
    helper.close()

    # 2. Live Hotkey Rebinding + duplicate rejection + Mini HUD Strip
    bdir = tmp_path / "builds"
    bdir.mkdir()
    ctrl = CompanionController(
        app=app,
        builds_dir=bdir,
        lang="tr",
        ledger_path=tmp_path / "gear2.json",
        settings_path=tmp_path / "settings2.json",
    )
    ctrl._base_build = build
    ctrl._resolve_active_build()

    # Reject duplicates
    ok_dup, msg_dup = ctrl.update_hotkeys({"scan": "F8", "triage": "F8"})
    assert ok_dup is False and "F8" in msg_dup

    # Reject invalid hotkey
    ok_bad, _ = ctrl.update_hotkeys({"scan": "NOT_A_KEY"})
    assert ok_bad is False

    # Accept valid rebinding and propagate to Overlay + Settings + Mini HUD
    ok_good, _ = ctrl.update_hotkeys({"scan": "Alt+Q", "triage": "Alt+W", "trade": "Alt+F"})
    assert ok_good is True
    assert ctrl.hotkey_spec == "ALT+Q"
    assert ctrl.overlay.hotkey_label == "ALT+Q"
    assert ctrl.settings.hotkey_scan == "ALT+Q"

    ctrl._toggle_show_mini_hud(True)
    assert ctrl.mini_hud.isVisible() is True
    hud_html = ctrl.mini_hud.format_status_html(
        hotkey_scan=ctrl.hotkey_spec,
        hotkey_triage=ctrl.triage_hotkey_spec,
        hotkey_skills=ctrl.skill_hotkey_spec,
        hotkey_paragon=ctrl.paragon_hotkey_spec,
        triage_enabled=True,
        strictness="balanced",
        build_name=build.name,
        lang="tr",
    )
    assert "[ALT+Q]" in hud_html and "AÇIK" in hud_html and "Dengeli" in hud_html

    # 3. Control Center Settings hotkey editor invokes callback cleanly
    applied: list[dict[str, str]] = []
    cc = ControlCenterDialog(
        builds_dir=bdir,
        active_build=build,
        dlc_config=DlcConfig(False, False),
        progress=ProgressStore(tmp_path / "p2.json"),
        ledger=GearLedger(tmp_path / "g2.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        scan_hotkey="ALT+Q",
        on_update_hotkeys=lambda m: (applied.append(m) or True, "OK"),
    )
    assert hasattr(cc, "_hotkey_inputs") and len(cc._hotkey_inputs) == 6
    cc._hotkey_inputs["scan"].setCurrentText("F9")
    cc._on_apply_hotkeys_click()
    assert applied and applied[0]["scan"] == "F9"
    cc.close()

    ctrl.tray.hide()
    ctrl.mini_hud.close()
    ctrl.overlay.close()
    ctrl.skill_helper.close()
    ctrl.paragon_helper.close()
