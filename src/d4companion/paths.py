from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "SanctumForge"

_LEGACY_DATA_FILES: tuple[str, ...] = (
    "user_settings.json",
    "character_gear.json",
    "poe2_gear.json",
    "character_progress.json",
    "codex_rolls.json",
)
_LEGACY_DATA_DIRS: tuple[str, ...] = (
    ".cache",
    "debug-captures",
)
_BUILDS_SEEDED_MARKER = ".builds_initialized"
_MIGRATED_TARGETS: set[Path] = set()


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_root() -> Path:
    """Directory containing bundled read-only assets (models/, starter builds/, data/)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def _default_persistent_user_dir() -> Path:
    """Persistent per-user data directory outside dist/ so rebuilding never wipes player data."""
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        return Path(local_app) / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg:
        return Path(xdg) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


def migrate_legacy_user_data(
    target_root: Path,
    legacy_exe_dir: Path | None = None,
    bundle_root: Path | None = None,
) -> bool:
    """One-time safe migration of player configs, progress, gear, and saved builds into target_root.

    Never overwrites existing files in target_root. Once `builds/.builds_initialized` exists,
    starter builds from `_internal/builds` are never re-copied (so deleted builds stay deleted).
    """
    target_root.mkdir(parents=True, exist_ok=True)
    migrated_any = False

    src_exe_dir = legacy_exe_dir
    if src_exe_dir is None and is_frozen():
        src_exe_dir = Path(sys.executable).resolve().parent
    src_bundle = bundle_root if bundle_root is not None else get_bundle_root()

    if src_exe_dir is not None and src_exe_dir.resolve() != target_root.resolve():
        for fname in _LEGACY_DATA_FILES:
            src = src_exe_dir / fname
            dst = target_root / fname
            if src.is_file() and not dst.exists():
                try:
                    shutil.copy2(src, dst)
                    migrated_any = True
                except Exception:
                    pass
        for dname in _LEGACY_DATA_DIRS:
            src_d = src_exe_dir / dname
            dst_d = target_root / dname
            if src_d.is_dir() and not dst_d.exists():
                try:
                    shutil.copytree(src_d, dst_d, dirs_exist_ok=True)
                    migrated_any = True
                except Exception:
                    pass

    # Migrate or seed persistent builds/ directory ONCE (immune to future PyInstaller rebuilds!)
    builds_dst = target_root / "builds"
    marker = builds_dst / _BUILDS_SEEDED_MARKER
    if not marker.exists():
        builds_dst.mkdir(parents=True, exist_ok=True)
        # Prefer legacy runtime builds/, then legacy _internal/builds/
        candidate_sources: list[Path] = []
        if src_exe_dir is not None and src_exe_dir.resolve() != target_root.resolve():
            candidate_sources.append(src_exe_dir / "builds")
        if src_bundle.resolve() != target_root.resolve():
            candidate_sources.append(src_bundle / "builds")

        for src_builds in candidate_sources:
            if src_builds.is_dir():
                try:
                    for item in src_builds.iterdir():
                        dst_item = builds_dst / item.name
                        if item.is_dir():
                            if not dst_item.exists():
                                shutil.copytree(item, dst_item, dirs_exist_ok=True)
                                migrated_any = True
                        elif item.is_file() and not dst_item.exists():
                            shutil.copy2(item, dst_item)
                            migrated_any = True
                except Exception:
                    pass
                break
        try:
            marker.write_text("seeded\n", encoding="utf-8")
        except Exception:
            pass

    return migrated_any


def get_runtime_root() -> Path:
    """Writable directory for persistent player data (settings, gear, progress, builds, debug-captures).

    - Frozen `.exe`: `%LOCALAPPDATA%\\SanctumForge` (outside `dist/`, so rebuilding NEVER wipes data!).
    - Override: `SANCTUMFORGE_DATA_DIR` environment variable if set.
    - Source / pytest: repository root.
    """
    env_override = os.environ.get("SANCTUMFORGE_DATA_DIR", "").strip()
    if env_override:
        target = Path(env_override).expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)
        return target

    if is_frozen():
        target = _default_persistent_user_dir()
        if target not in _MIGRATED_TARGETS:
            _MIGRATED_TARGETS.add(target)
            migrate_legacy_user_data(target)
        return target

    return Path(__file__).resolve().parents[2]


def get_builds_dir() -> Path:
    """Persistent writable directory for Diablo IV build profiles."""
    if is_frozen() or os.environ.get("SANCTUMFORGE_DATA_DIR", "").strip():
        rt = get_runtime_root() / "builds"
        rt.mkdir(parents=True, exist_ok=True)
        return rt
    rt = get_runtime_root() / "builds"
    if rt.exists():
        return rt
    return get_bundle_root() / "builds"


def get_poe2_builds_dir() -> Path:
    """Persistent writable directory for Path of Exile 2 build profiles."""
    if is_frozen() or os.environ.get("SANCTUMFORGE_DATA_DIR", "").strip():
        rt = get_runtime_root() / "builds" / "poe2"
        rt.mkdir(parents=True, exist_ok=True)
        return rt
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


def get_poe2_filters_dir() -> Path:
    """Official Path of Exile 2 local Item Filter directory (`Documents\\My Games\\Path of Exile 2`)."""
    return Path.home() / "Documents" / "My Games" / "Path of Exile 2"


def get_models_dir() -> Path:
    rt = get_runtime_root() / "models"
    if rt.exists():
        return rt
    return get_bundle_root() / "models"
