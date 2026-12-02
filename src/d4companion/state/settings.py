from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from d4companion.data import DlcConfig
from d4companion.paths import get_runtime_root

_DEFAULT_SETTINGS_PATH = get_runtime_root() / "user_settings.json"


@dataclass
class UserSettings:
    language: str = "en"  # "en" | "tr"
    vessel_of_hatred: bool = False
    lord_of_hatred: bool = False
    torment_tier: int = 1
    onboarding_seen: bool = False

    @property
    def dlc_config(self) -> DlcConfig:
        return DlcConfig(
            vessel_of_hatred=self.vessel_of_hatred,
            lord_of_hatred=self.lord_of_hatred,
        )

    def save(self, path: Path | None = None) -> None:
        target = path or _DEFAULT_SETTINGS_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> UserSettings:
        target = path or _DEFAULT_SETTINGS_PATH
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return cls()
            lang = str(raw.get("language", "en")).strip().lower()
            if lang not in ("en", "tr"):
                lang = "en"
            return cls(
                language=lang,
                vessel_of_hatred=bool(raw.get("vessel_of_hatred", False)),
                lord_of_hatred=bool(raw.get("lord_of_hatred", False)),
                torment_tier=max(0, min(4, int(raw.get("torment_tier", 1)))),
                onboarding_seen=bool(raw.get("onboarding_seen", False)),
            )
        except Exception:
            return cls()
