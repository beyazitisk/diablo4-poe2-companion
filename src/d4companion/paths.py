from __future__ import annotations

import sys
from pathlib import Path


APP_NAME = "SanctumForge"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """Directory containing bundled read-only assets (models/, builds/, data/)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def get_runtime_root() -> Path:
    """Writable directory for user data (character_gear.json, debug-captures/, imported builds/)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_builds_dir() -> Path:
    rt = get_runtime_root() / "builds"
    if rt.exists():
        return rt
    return get_bundle_root() / "builds"


def get_poe2_builds_dir() -> Path:
    rt = get_runtime_root() / "builds" / "poe2"
    if rt.exists():
        return rt
    bd = get_bundle_root() / "builds" / "poe2"
    if bd.exists():
        return bd
    rt.mkdir(parents=True, exist_ok=True)
    return rt


def get_poe2_game_planner_dir() -> Path:
    """Official Path of Exile 2 in-game Build Planner directory."""
    return Path.home() / "Documents" / "My Games" / "Path of Exile 2" / "BuildPlanner"


def get_models_dir() -> Path:
    rt = get_runtime_root() / "models"
    if rt.exists():
        return rt
    return get_bundle_root() / "models"
