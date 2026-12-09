from __future__ import annotations

import json
import re
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from d4companion.builds.schema import ParagonBoardSpec
from d4companion.paths import get_bundle_root

PARAGON_GRID_SIZE = 21

_LAYOUTS_CACHE: dict[str, dict[str, Any]] | None = None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def load_paragon_layouts() -> dict[str, dict[str, Any]]:
    """Load bundled offline 21x21 Diablo IV Paragon board layouts (all 80 boards)."""
    global _LAYOUTS_CACHE
    if _LAYOUTS_CACHE is not None:
        return _LAYOUTS_CACHE

    candidates = [
        Path(__file__).resolve().parents[1] / "data" / "paragon_layouts.json",
        get_bundle_root() / "d4companion" / "data" / "paragon_layouts.json",
        get_bundle_root() / "src" / "d4companion" / "data" / "paragon_layouts.json",
    ]
    for p in candidates:
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    _LAYOUTS_CACHE = raw
                    return raw
            except Exception:
                pass
    _LAYOUTS_CACHE = {}
    return _LAYOUTS_CACHE


def lookup_paragon_board_layout(
    board_id: str = "",
    board_name: str = "",
    class_name: str = "",
) -> dict[str, Any] | None:
    """Resolve full 441-tile Diablo IV Paragon board layout by board_id or (class_name, board_name)."""
    layouts = load_paragon_layouts()
    if not layouts:
        return None

    if board_id and board_id in layouts:
        return layouts[board_id]

    cls_low = (class_name or "").strip().lower()
    target_name = _norm(board_name)
    if target_name in ("start", "starter board", "starting board"):
        target_name = "starting board"

    # Prefer class-matched board first
    if target_name:
        if cls_low:
            for bid, meta in layouts.items():
                if cls_low in bid.lower() and _norm(str(meta.get("name") or "")) == target_name:
                    return meta
        for _bid, meta in layouts.items():
            if _norm(str(meta.get("name") or "")) == target_name:
                return meta

    # Fallback: board_id slug match (e.g. "druid-thunderstruck")
    if board_id:
        bid_norm = _norm(board_id)
        for bid, meta in layouts.items():
            mname = _norm(str(meta.get("name") or ""))
            if mname and (bid_norm == mname or bid_norm.endswith(f" {mname}")):
                if not cls_low or cls_low in bid.lower():
                    return meta
    return None


def rotate_index_to_xy(index: int, rotation_deg: int) -> tuple[int, int]:
    """Convert unrotated flat 21x21 index (0..440) into rotated display (x, y) clockwise (0/90/180/270)."""
    x = index % PARAGON_GRID_SIZE
    y = index // PARAGON_GRID_SIZE
    steps = (int(rotation_deg) // 90) % 4
    for _ in range(steps):
        x, y = (PARAGON_GRID_SIZE - 1) - y, x
    return x, y


def gate_direction_for_xy(x: int, y: int) -> str | None:
    """Identify which edge of the 21x21 board a gate tile sits on."""
    if y == 0:
        return "top"
    if y == PARAGON_GRID_SIZE - 1:
        return "bottom"
    if x == 0:
        return "left"
    if x == PARAGON_GRID_SIZE - 1:
        return "right"
    return None


def direction_label(direction: str | None, lang: str = "en") -> str:
    if lang == "tr":
        return {
            "top": "Üst ▲",
            "bottom": "Alt ▼",
            "left": "Sol ◀",
            "right": "Sağ ▶",
        }.get(direction or "", "")
    return {
        "top": "Top ▲",
        "bottom": "Bottom ▼",
        "left": "Left ◀",
        "right": "Right ▶",
    }.get(direction or "", "")


@dataclass(frozen=True)
class ParagonWaypoint:
    order: int
    x: int
    y: int
    kind: str  # start | entry_gate | socket | rare | legendary | exit_gate | branch
    label: str
    direction: str | None = None


@dataclass
class ParagonBoardViewModel:
    """Rich rotated 21x21 model shared by both F5 Interactive Map and Transparent In-Game Overlay."""

    board: ParagonBoardSpec
    tiles: dict[tuple[int, int], str] = field(default_factory=dict)  # (x,y) -> N/M/R/L/S/G/T
    allocated: set[tuple[int, int]] = field(default_factory=set)
    edges: list[tuple[tuple[int, int], tuple[int, int]]] = field(default_factory=list)
    socket_xy: tuple[int, int] | None = None
    legendary_xy: tuple[int, int] | None = None
    legendary_name: str | None = None
    start_xy: tuple[int, int] | None = None
    rare_names_xy: dict[tuple[int, int], str] = field(default_factory=dict)
    gate_dirs: dict[tuple[int, int], str] = field(default_factory=dict)
    entry_xy: tuple[int, int] | None = None
    exit_gates: list[tuple[int, int]] = field(default_factory=list)
    waypoints: list[ParagonWaypoint] = field(default_factory=list)
    waypoint_by_xy: dict[tuple[int, int], ParagonWaypoint] = field(default_factory=dict)
    has_real_layout: bool = False

    def describe_tile(self, x: int, y: int, lang: str = "en") -> str:
        """Human-readable tooltip description for hovering a tile in the F5 interactive map."""
        coord = (x, y)
        tile_code = self.tiles.get(coord)
        is_alloc = coord in self.allocated
        wp = self.waypoint_by_xy.get(coord)
        parts: list[str] = []

        if coord == self.socket_xy:
            gname = self.board.glyph or ("Glyph" if lang == "en" else "Glyph Yuvası")
            parts.append(
                f"Glyph Yuvası: {gname}" if lang == "tr" else f"Glyph Socket: {gname}"
            )
        elif coord == self.legendary_xy:
            lname = self.legendary_name or self.board.legendary_node or "Legendary"
            parts.append(f"Efsanevi: {lname}" if lang == "tr" else f"Legendary: {lname}")
        elif coord in self.rare_names_xy:
            parts.append(
                f"Nadir: {self.rare_names_xy[coord]}" if lang == "tr" else f"Rare: {self.rare_names_xy[coord]}"
            )
        elif coord in self.gate_dirs:
            dl = direction_label(self.gate_dirs[coord], lang)
            role = (
                ("Giriş Kapısı" if coord == self.entry_xy else "Çıkış / Bağlantı Kapısı")
                if lang == "tr"
                else ("Entry Gate" if coord == self.entry_xy else "Exit / Attachment Gate")
            )
            parts.append(f"{role} ({dl})")
        elif coord == self.start_xy:
            parts.append("Başlangıç Düğümü" if lang == "tr" else "Starting Node")
        elif tile_code == "M":
            parts.append("Sihirli Düğüm (Magic)" if lang == "tr" else "Magic Node")
        elif tile_code == "N":
            parts.append("Normal Düğüm" if lang == "tr" else "Normal Node")
        elif is_alloc:
            parts.append("Seçili Yol Düğümü" if lang == "tr" else "Allocated Path Node")

        if not parts:
            return ""

        status = (
            ("✓ BU DÜĞÜMÜ AL" if is_alloc else "Alınmayacak")
            if lang == "tr"
            else ("✓ ALLOCATE" if is_alloc else "Not allocated")
        )
        parts.append(f"{status}  •  ({x + 1}, {y + 1})")
        if wp is not None:
            parts.append(
                f"Ctrl+Tık Hedefi #{wp.order}: {wp.label}"
                if lang == "tr"
                else f"Ctrl+Click Target #{wp.order}: {wp.label}"
            )
        return "\n".join(parts)


def _shortest_path_to_frontier(
    start_set: set[tuple[int, int]],
    target: tuple[int, int],
    allowed: set[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Return shortest orthogonal path inside `allowed` from any node in `start_set` to `target`."""
    if target in start_set:
        return [target]
    if target not in allowed or not start_set:
        return []
    q: deque[tuple[int, int]] = deque(start_set)
    parent: dict[tuple[int, int], tuple[int, int] | None] = {p: None for p in start_set}
    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            nxt = (nx, ny)
            if nxt in allowed and nxt not in parent:
                parent[nxt] = (cx, cy)
                if nxt == target:
                    path: list[tuple[int, int]] = []
                    cur: tuple[int, int] | None = target
                    while cur is not None:
                        path.append(cur)
                        cur = parent[cur]
                    return path
                q.append(nxt)
    return []


def _bfs_distances(
    origin: tuple[int, int],
    allowed: set[tuple[int, int]],
) -> dict[tuple[int, int], int]:
    if origin not in allowed:
        return {}
    dist: dict[tuple[int, int], int] = {origin: 0}
    q: deque[tuple[int, int]] = deque([origin])
    while q:
        cx, cy = q.popleft()
        d = dist[(cx, cy)]
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            nxt = (nx, ny)
            if nxt in allowed and nxt not in dist:
                dist[nxt] = d + 1
                q.append(nxt)
    return dist


def build_paragon_board_view(
    board: ParagonBoardSpec,
    class_name: str = "",
    lang: str = "en",
    max_waypoints: int = 10,
) -> ParagonBoardViewModel:
    """Build complete rotated board silhouette, connected path edges, and optimal Ctrl+Click waypoints."""
    rot = int(board.rotation or 0) % 360
    meta = lookup_paragon_board_layout(board.board_id, board.name, class_name)

    vm = ParagonBoardViewModel(board=board)
    vm.legendary_name = board.legendary_node

    # 1. Populate full real Diablo IV board silhouette from bundled layout (if available)
    if meta and isinstance(meta.get("layout"), str) and len(meta["layout"]) == 441:
        vm.has_real_layout = True
        layout_str: str = meta["layout"]
        for idx, ch in enumerate(layout_str):
            if ch == ".":
                continue
            xy = rotate_index_to_xy(idx, rot)
            vm.tiles[xy] = ch
            if ch == "S":
                vm.socket_xy = xy
            elif ch == "L":
                vm.legendary_xy = xy
            elif ch == "T":
                vm.start_xy = xy
            elif ch == "G":
                gd = gate_direction_for_xy(xy[0], xy[1])
                if gd:
                    vm.gate_dirs[xy] = gd
        if meta.get("legendary_name") and not vm.legendary_name:
            vm.legendary_name = str(meta["legendary_name"])
        for ridx_str, rname in (meta.get("rares") or {}).items():
            try:
                rxy = rotate_index_to_xy(int(ridx_str), rot)
                vm.rare_names_xy[rxy] = str(rname)
                vm.tiles.setdefault(rxy, "R")
            except (TypeError, ValueError):
                continue

    # 2. Merge explicit spec indices (covers custom / non-cached boards too)
    if board.socket_index is not None:
        sxy = rotate_index_to_xy(board.socket_index, rot)
        vm.socket_xy = sxy
        vm.tiles.setdefault(sxy, "S")
    if board.legendary_index is not None:
        lxy = rotate_index_to_xy(board.legendary_index, rot)
        vm.legendary_xy = lxy
        vm.tiles.setdefault(lxy, "L")
    for ridx in board.rare_indices:
        rxy = rotate_index_to_xy(ridx, rot)
        vm.tiles.setdefault(rxy, "R")
    for gidx in board.gate_indices:
        gxy = rotate_index_to_xy(gidx, rot)
        vm.tiles.setdefault(gxy, "G")
        gd = gate_direction_for_xy(gxy[0], gxy[1])
        if gd:
            vm.gate_dirs[gxy] = gd

    # 3. Allocated nodes & orthogonal path edges
    for aidx in board.allocated_indices:
        axy = rotate_index_to_xy(aidx, rot)
        vm.allocated.add(axy)
        vm.tiles.setdefault(axy, "N")

    # On Starting Boards, the free origin Start node (T) is always active even when omitted from allocated_indices
    if vm.start_xy is not None and vm.allocated:
        sx, sy = vm.start_xy
        if any((sx + dx, sy + dy) in vm.allocated for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            vm.allocated.add(vm.start_xy)

    seen_edges: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for x, y in vm.allocated:
        for nx, ny in ((x + 1, y), (x, y + 1)):
            if (nx, ny) in vm.allocated:
                edge = ((x, y), (nx, ny))
                if edge not in seen_edges:
                    seen_edges.add(edge)
                    vm.edges.append(edge)

    # 4. Identify Entry Point & Exit Gates
    alloc_gates = [gxy for gxy in vm.gate_dirs if gxy in vm.allocated]
    if vm.start_xy is not None:
        vm.entry_xy = vm.start_xy
        vm.exit_gates = list(alloc_gates)
    elif alloc_gates:
        # Prefer bottom -> left -> right -> top as natural entry gate on attached boards
        entry_prio = {"bottom": 0, "left": 1, "right": 2, "top": 3}
        alloc_gates_sorted = sorted(alloc_gates, key=lambda g: entry_prio.get(vm.gate_dirs.get(g, ""), 9))
        vm.entry_xy = alloc_gates_sorted[0]
        vm.exit_gates = alloc_gates_sorted[1:]
    elif vm.allocated:
        # Fallback: lowest-y (bottom-most) allocated tile
        vm.entry_xy = max(vm.allocated, key=lambda p: (p[1], -abs(p[0] - 10)))

    # 5. Compute Optimal Numbered Ctrl+Click Waypoints
    if vm.allocated and vm.entry_xy is not None:
        dist_map = _bfs_distances(vm.entry_xy, vm.allocated)
        covered: set[tuple[int, int]] = {vm.entry_xy}
        ordered_targets: list[tuple[tuple[int, int], str, str, str | None]] = []

        # Collect priority landmarks inside allocated nodes
        landmarks: list[tuple[int, tuple[int, int], str, str, str | None]] = []
        if vm.socket_xy and vm.socket_xy in vm.allocated:
            g_lbl = (
                f"Glyph: {board.glyph}" if board.glyph else ("Glyph Yuvası" if lang == "tr" else "Glyph Socket")
            )
            landmarks.append((dist_map.get(vm.socket_xy, 50), vm.socket_xy, "socket", g_lbl, None))

        if vm.legendary_xy and vm.legendary_xy in vm.allocated:
            l_lbl = (
                f"Efsanevi: {vm.legendary_name or 'Legendary'}"
                if lang == "tr"
                else f"Legendary: {vm.legendary_name or 'Legendary'}"
            )
            landmarks.append((dist_map.get(vm.legendary_xy, 60), vm.legendary_xy, "legendary", l_lbl, None))

        for rxy, rname in vm.rare_names_xy.items():
            if rxy in vm.allocated:
                r_lbl = f"Nadir: {rname}" if lang == "tr" else f"Rare: {rname}"
                landmarks.append((dist_map.get(rxy, 55), rxy, "rare", r_lbl, None))

        # Sort core landmarks by distance from entry so path flows smoothly across the board
        landmarks.sort(key=lambda t: (t[0], t[1][1], t[1][0]))

        for _d, xy, kind, lbl, ddir in landmarks:
            path = _shortest_path_to_frontier(covered, xy, vm.allocated)
            covered.update(path or [xy])
            ordered_targets.append((xy, kind, lbl, ddir))

        # Add Exit Gate(s) right after major landmarks
        for gxy in vm.exit_gates:
            gd = vm.gate_dirs.get(gxy)
            dl = direction_label(gd, lang)
            g_lbl = f"Çıkış Kapısı ({dl})" if lang == "tr" else f"Exit Gate ({dl})"
            path = _shortest_path_to_frontier(covered, gxy, vm.allocated)
            covered.update(path or [gxy])
            ordered_targets.append((gxy, "exit_gate", g_lbl, gd))

        # Cover significant remaining branch tips (e.g. Glyph stat clusters / off-path Magic clusters)
        while len(ordered_targets) < max_waypoints:
            uncovered = vm.allocated - covered
            if len(uncovered) < 2:
                break
            # Find degree-1 tips (or farthest uncovered tile from covered frontier)
            tips = [
                p
                for p in uncovered
                if sum(1 for n in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)) if n in vm.allocated)
                <= 1
            ]
            pool = tips or list(uncovered)
            # Pick the uncovered tip whose shortest path from covered covers the MOST uncovered nodes!
            best_pt: tuple[int, int] | None = None
            best_gain = 0
            best_path: list[tuple[int, int]] = []
            for cand in pool:
                p = _shortest_path_to_frontier(covered, cand, vm.allocated)
                gain = sum(1 for node in p if node in uncovered)
                if gain > best_gain:
                    best_gain = gain
                    best_pt = cand
                    best_path = p
            if best_pt is None or best_gain < 2:
                break
            covered.update(best_path)
            # Label branch nicely if inside Glyph 4-tile radius
            if vm.socket_xy and abs(best_pt[0] - vm.socket_xy[0]) <= 4 and abs(best_pt[1] - vm.socket_xy[1]) <= 4:
                b_lbl = "Glyph Alanı Düğümü" if lang == "tr" else "Glyph Radius Cluster"
            else:
                b_lbl = f"Yan Dal ({best_pt[0] + 1},{best_pt[1] + 1})" if lang == "tr" else f"Side Branch ({best_pt[0] + 1},{best_pt[1] + 1})"
            ordered_targets.append((best_pt, "branch", b_lbl, None))

        # Deduplicate while preserving order & assign 1-based numbers
        seen_wp: set[tuple[int, int]] = set()
        for xy, kind, lbl, ddir in ordered_targets:
            if xy in seen_wp:
                continue
            seen_wp.add(xy)
            wp = ParagonWaypoint(
                order=len(vm.waypoints) + 1,
                x=xy[0],
                y=xy[1],
                kind=kind,
                label=lbl,
                direction=ddir,
            )
            vm.waypoints.append(wp)
            vm.waypoint_by_xy[xy] = wp

    return vm
