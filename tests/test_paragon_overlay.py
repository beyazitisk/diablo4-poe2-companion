from __future__ import annotations

import os
from pathlib import Path

from d4companion.builds import (
    BuildProfile,
    ParagonBoardSpec,
    ParagonBuildSpec,
    build_paragon_board_view,
    lookup_paragon_board_layout,
    rotate_index_to_xy,
)


def _sample_paragon_profile() -> BuildProfile:
    # Build a realistic 2-board Druid profile matching bundled paragon_layouts.json
    # Starting board path from Start (10,14 -> idx 304) up through Socket (10,6 -> idx 136) to Top Gate (10,0 -> idx 10)
    start_alloc = [y * 21 + 10 for y in range(0, 15)] + [12 * 21 + 9, 12 * 21 + 11, 6 * 21 + 9, 6 * 21 + 11]
    # Thunderstruck board (rotated 90° CW): path from Bottom gate to Socket, Legendary & Top gate
    thunder_alloc = [y * 21 + 10 for y in range(5, 21)] + [15 * 21 + x for x in range(5, 11)]
    return BuildProfile(
        id="druid_paragon_test",
        name="Lightning Storm Druid",
        class_name="Druid",
        paragon=ParagonBuildSpec(
            boards=[
                ParagonBoardSpec(
                    index=1,
                    board_id="Paragon_Druid_00",
                    name="Starting Board",
                    rotation=0,
                    glyph="Spirit",
                    glyph_target_level=46,
                    allocated_indices=start_alloc,
                    socket_index=136,
                    gate_indices=[10],
                ),
                ParagonBoardSpec(
                    index=2,
                    board_id="Paragon_Druid_01",
                    name="Thunderstruck",
                    rotation=90,
                    glyph="Fulminate",
                    glyph_target_level=46,
                    legendary_node="Thunderstruck",
                    allocated_indices=thunder_alloc,
                    socket_index=120,
                    legendary_index=320,
                    gate_indices=[10, 210, 230, 430],
                ),
            ],
            glyph_priority=["Spirit", "Fulminate"],
        ),
    )


def test_bundled_paragon_layouts_cover_all_classes_and_resolve_by_name_or_id() -> None:
    rogue_start = lookup_paragon_board_layout("Paragon_Rogue_00", "Start", "Rogue")
    assert rogue_start is not None
    assert len(rogue_start["layout"]) == 441
    assert rogue_start["start"] == 304
    assert rogue_start["socket"] == 136
    assert 10 in rogue_start["gates"]

    # Mobalytics slug/name lookup without Maxroll board_id
    druid_thunder = lookup_paragon_board_layout("druid-thunderstruck", "Thunderstruck", "Druid")
    assert druid_thunder is not None
    assert druid_thunder["legendary_name"] == "Thunderstruck"
    assert len(druid_thunder["layout"]) == 441
    assert druid_thunder["layout"].count(".") < 350


def test_build_paragon_board_view_builds_silhouette_edges_and_ctrl_click_waypoints() -> None:
    prof = _sample_paragon_profile()
    assert prof.paragon is not None

    vm0 = build_paragon_board_view(prof.paragon.boards[0], class_name="Druid", lang="tr")
    assert vm0.has_real_layout is True
    assert len(vm0.tiles) >= 75  # Real Druid Starting Board silhouette loaded
    assert vm0.start_xy == (10, 14)
    assert vm0.entry_xy == (10, 14)
    assert (10, 0) in vm0.exit_gates
    assert len(vm0.edges) >= 15
    assert vm0.waypoints
    # Socket and Exit Gate must both appear as numbered Ctrl+Click waypoints
    kinds = {wp.kind for wp in vm0.waypoints}
    assert "socket" in kinds
    assert "exit_gate" in kinds
    # Hover tooltip describes Socket cleanly in Turkish
    tip = vm0.describe_tile(10, 6, lang="tr")
    assert "Glyph Yuvası" in tip and "Spirit" in tip

    # Rotation check on Board 2 (90° CW)
    vm1 = build_paragon_board_view(prof.paragon.boards[1], class_name="Druid", lang="en")
    assert vm1.socket_xy == rotate_index_to_xy(120, 90)
    assert vm1.legendary_xy == rotate_index_to_xy(320, 90)


def test_paragon_helper_and_transparent_game_overlay_sync_lock_scale_and_paint(tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from d4companion.overlay.paragon_game_overlay import draw_paragon_board
    from d4companion.overlay.paragon_helper import ParagonHelperWindow
    from d4companion.state import ProgressStore

    app = QApplication.instance() or QApplication([])
    assert app is not None

    saved_overlay_layouts: list[dict[str, int]] = []
    progress = ProgressStore(tmp_path / "progress.json")
    helper = ParagonHelperWindow(
        progress=progress,
        lang="tr",
        on_game_overlay_layout_changed=lambda lo: saved_overlay_layouts.append(dict(lo)),
    )
    prof = _sample_paragon_profile()
    helper.set_context(prof, "tr")

    # F5 Panel renders board silhouette, Ctrl+Click route card, and enables Game Overlay button
    assert helper._btn_project_overlay.isEnabled() is True
    assert not helper._route_card.isHidden()
    assert "#1" in helper._route_lbl.text()

    # Launch Transparent Game Overlay & verify bidirectional sync
    helper.toggle_game_overlay()
    assert helper.game_overlay.is_active() is True
    assert helper.game_overlay.board_index == 0
    assert helper.game_overlay.is_locked is False

    # Switch board on Game Overlay toolbar -> F5 helper syncs immediately
    helper.game_overlay._next_board()
    assert helper.game_overlay.board_index == 1
    assert helper._board_idx == 1
    assert "Thunderstruck" in helper._board_pos_lbl.text()

    # Scale zoom & Lock toggle (click-through mode)
    old_sz = helper.game_overlay.canvas.width()
    helper.game_overlay._adjust_scale(32)
    assert helper.game_overlay.canvas.width() == old_sz + 32
    helper.game_overlay.toggle_lock()
    assert helper.game_overlay.is_locked is True

    # Layout persistence roundtrip
    exported = helper.game_overlay.export_layout()
    assert exported["size"] == old_sz + 32
    helper.game_overlay.apply_saved_layout(exported)

    # Render both Panel Mode and Locked Transparent Overlay Mode into QImage with zero painter errors
    vm = build_paragon_board_view(prof.paragon.boards[1], class_name="Druid", lang="tr")
    for ov_mode, is_locked in ((False, True), (True, False), (True, True)):
        img = QImage(420, 420, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        draw_paragon_board(p, img.rect().toRectF(), vm, overlay_mode=ov_mode, locked=is_locked, show_waypoints=True, lang="tr")
        p.end()

    helper.hide_game_overlay()
    assert helper.game_overlay.is_active() is False
    helper.close()
