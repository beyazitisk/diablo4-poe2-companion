from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from d4companion.paths import get_runtime_root

_DEFAULT_CODEX_PATH = get_runtime_root() / "codex_rolls.json"


def _normalize_aspect_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


@dataclass(frozen=True)
class CodexUpgradeInfo:
    aspect_name: str
    is_upgrade: bool
    is_first_record: bool
    previous_best: float | None
    new_value: float
    delta: float

    def format_message(self, lang: str = "en") -> str:
        if self.is_first_record:
            if lang == "tr":
                return f"Codex Yeni Kayıt ({self.aspect_name}: {self.new_value:g}) — Demirci'de (Blacksmith → Salvage) parçalayarak Codex'e ekle."
            return f"New Codex Record ({self.aspect_name}: {self.new_value:g}) — Salvage at Blacksmith to record in Codex."
        if self.is_upgrade and self.previous_best is not None:
            if lang == "tr":
                return (
                    f"CODEX YÜKSELTME! {self.aspect_name}: {self.previous_best:g} → {self.new_value:g} "
                    f"(+{self.delta:g} artış) — Demirci'de (Blacksmith → Salvage) parçala!"
                )
            return (
                f"CODEX UPGRADE! {self.aspect_name}: {self.previous_best:g} → {self.new_value:g} "
                f"(+{self.delta:g}) — Salvage at Blacksmith to upgrade Codex!"
            )
        if lang == "tr":
            return f"Codex mevcut en iyi ({self.previous_best:g}) bu rolden ({self.new_value:g}) daha yüksek veya eşit."
        return f"Current Codex best ({self.previous_best:g}) is already >= this roll ({self.new_value:g})."


class CodexTracker:
    """Tracks highest seen/salvaged Aspect roll values locally so upgrades are flagged immediately."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or _DEFAULT_CODEX_PATH
        self._rolls: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._rolls = dict(raw.get("aspects") or {})
        except Exception:
            pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"version": 1, "aspects": self._rolls}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def get_best(self, aspect_name: str) -> float | None:
        key = _normalize_aspect_key(aspect_name)
        entry = self._rolls.get(key)
        if not isinstance(entry, dict) or entry.get("best_value") is None:
            return None
        return float(entry["best_value"])

    def check_and_record(
        self,
        aspect_name: str,
        value: float | None,
        record_if_higher: bool = True,
    ) -> CodexUpgradeInfo | None:
        if not aspect_name or value is None:
            return None
        val = float(value)
        key = _normalize_aspect_key(aspect_name)
        prev = self.get_best(aspect_name)

        if prev is None:
            if record_if_higher:
                self._rolls[key] = {"name": aspect_name, "best_value": val}
                self._save()
            return CodexUpgradeInfo(
                aspect_name=aspect_name,
                is_upgrade=True,
                is_first_record=True,
                previous_best=None,
                new_value=val,
                delta=0.0,
            )

        if val > prev + 1e-6:
            delta = round(val - prev, 2)
            if record_if_higher:
                self._rolls[key] = {"name": aspect_name, "best_value": val}
                self._save()
            return CodexUpgradeInfo(
                aspect_name=aspect_name,
                is_upgrade=True,
                is_first_record=False,
                previous_best=prev,
                new_value=val,
                delta=delta,
            )

        return CodexUpgradeInfo(
            aspect_name=aspect_name,
            is_upgrade=False,
            is_first_record=False,
            previous_best=prev,
            new_value=val,
            delta=round(val - prev, 2),
        )

    def clear(self) -> None:
        self._rolls.clear()
        self._save()
