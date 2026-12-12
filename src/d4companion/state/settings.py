from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from d4companion.data import DlcConfig
from d4companion.paths import get_runtime_root

_DEFAULT_SETTINGS_PATH = get_runtime_root() / "user_settings.json"


@dataclass
class UserSettings:
    language: str = "en"  # "en" | "tr" (UI / Coach language)
    game_ocr_language: str = "en"  # "en" | "tr" (Diablo IV in-game text OCR language — independent of UI!)
    game_mode: str = "auto"  # "auto" | "d4" | "poe2"
    last_active_game: str = "d4"  # "d4" | "poe2"
    active_d4_build_id: str = ""
    active_d4_stage: str = ""
    active_poe2_build_id: str = ""
    vessel_of_hatred: bool = False
    lord_of_hatred: bool = False
    loot_strictness: str = "balanced"  # "relaxed" | "balanced" | "strict"
    overlay_compact_mode: bool = True
    overlay_manual_dismiss: bool = True
    prefer_secondary_monitor: bool = True
    show_mini_hud: bool = False
    hotkey_scan: str = "F2"
    hotkey_triage: str = "F3"
    hotkey_skills: str = "F4"
    hotkey_paragon: str = "F5"
    hotkey_next_skill: str = "F6"
    hotkey_trade: str = "F7"
    torment_tier: int = 1
    onboarding_seen: bool = False
    active_character: str = "Default"
    poe2_character: str = "Default"
    poe2_clipboard_watch: bool = True
    poe2_league: str = "Standard"
    poe2_oauth_client_id: str = ""
    poe2_client_log_path: str = ""
    poe2_client_log_watch: bool = True
    triage_full_card: bool = False
    event_alerts: bool = True
    bridge_enabled: bool = True
    bridge_port: int = 18444
    debug_captures: bool = False
    auto_save_failed_scans: bool = True
    window_layouts: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def dlc_config(self) -> DlcConfig:
        return DlcConfig(
            vessel_of_hatred=self.vessel_of_hatred,
            lord_of_hatred=self.lord_of_hatred,
        )

    def save(self, path: Path | None = None) -> None:
        target = path or getattr(self, "_path", None) or _DEFAULT_SETTINGS_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> UserSettings:
        target = path or _DEFAULT_SETTINGS_PATH
        if not target.exists():
            obj = cls()
            obj._path = path  # type: ignore[attr-defined]
            return obj
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                obj = cls()
                obj._path = path  # type: ignore[attr-defined]
                return obj
            lang = str(raw.get("language", "en")).strip().lower()
            if lang not in ("en", "tr"):
                lang = "en"
            ocr_lang = str(raw.get("game_ocr_language", "en")).strip().lower()
            if ocr_lang not in ("en", "tr"):
                ocr_lang = "en"
            gmode = str(raw.get("game_mode", "auto")).strip().lower()
            if gmode not in ("auto", "d4", "poe2"):
                gmode = "auto"
            last_g = str(raw.get("last_active_game", "d4")).strip().lower()
            if last_g not in ("d4", "poe2"):
                last_g = "d4"
            strictness = str(raw.get("loot_strictness", "balanced")).strip().lower()
            if strictness not in ("relaxed", "balanced", "strict"):
                strictness = "balanced"
            raw_layouts = raw.get("window_layouts")
            clean_layouts: dict[str, dict[str, int]] = {}
            if isinstance(raw_layouts, dict):
                for wk, wv in raw_layouts.items():
                    if isinstance(wv, dict):
                        clean_entry: dict[str, int] = {}
                        for fk, fv in wv.items():
                            try:
                                clean_entry[str(fk)] = int(fv)
                            except (TypeError, ValueError):
                                continue
                        if clean_entry:
                            clean_layouts[str(wk)] = clean_entry

            obj = cls(
                language=lang,
                game_ocr_language=ocr_lang,
                game_mode=gmode,
                last_active_game=last_g,
                active_d4_build_id=str(raw.get("active_d4_build_id", "")).strip(),
                active_d4_stage=str(raw.get("active_d4_stage", "")).strip(),
                active_poe2_build_id=str(raw.get("active_poe2_build_id", "")).strip(),
                vessel_of_hatred=bool(raw.get("vessel_of_hatred", False)),
                lord_of_hatred=bool(raw.get("lord_of_hatred", False)),
                loot_strictness=strictness,
                overlay_compact_mode=bool(raw.get("overlay_compact_mode", True)),
                overlay_manual_dismiss=bool(raw.get("overlay_manual_dismiss", True)),
                prefer_secondary_monitor=bool(raw.get("prefer_secondary_monitor", True)),
                show_mini_hud=bool(raw.get("show_mini_hud", False)),
                hotkey_scan=str(raw.get("hotkey_scan", "F2")).strip() or "F2",
                hotkey_triage=str(raw.get("hotkey_triage", "F3")).strip() or "F3",
                hotkey_skills=str(raw.get("hotkey_skills", "F4")).strip() or "F4",
                hotkey_paragon=str(raw.get("hotkey_paragon", "F5")).strip() or "F5",
                hotkey_next_skill=str(raw.get("hotkey_next_skill", "F6")).strip() or "F6",
                hotkey_trade=str(raw.get("hotkey_trade", "F7")).strip() or "F7",
                torment_tier=max(0, min(4, int(raw.get("torment_tier", 1)))),
                onboarding_seen=bool(raw.get("onboarding_seen", False)),
                active_character=str(raw.get("active_character", "Default")).strip() or "Default",
                poe2_character=str(raw.get("poe2_character", "Default")).strip() or "Default",
                poe2_clipboard_watch=bool(raw.get("poe2_clipboard_watch", True)),
                poe2_league=str(raw.get("poe2_league", "Standard")).strip() or "Standard",
                poe2_oauth_client_id=str(raw.get("poe2_oauth_client_id", "")).strip(),
                poe2_client_log_path=str(raw.get("poe2_client_log_path", "")).strip(),
                poe2_client_log_watch=bool(raw.get("poe2_client_log_watch", True)),
                triage_full_card=bool(raw.get("triage_full_card", False)),
                event_alerts=bool(raw.get("event_alerts", True)),
                bridge_enabled=bool(raw.get("bridge_enabled", True)),
                bridge_port=int(raw.get("bridge_port", 18444)),
                debug_captures=bool(raw.get("debug_captures", False)),
                auto_save_failed_scans=bool(raw.get("auto_save_failed_scans", True)),
                window_layouts=clean_layouts,
            )
            obj._path = path  # type: ignore[attr-defined]
            return obj
        except Exception:
            obj = cls()
            obj._path = path  # type: ignore[attr-defined]
            return obj
