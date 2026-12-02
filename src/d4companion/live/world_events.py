from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class WorldEventStatus:
    helltide_active: bool
    helltide_minutes: int  # minutes remaining if active, or minutes until next start
    legion_minutes: int | None = None
    world_boss_minutes: int | None = None
    world_boss_name: str | None = None
    source: str = "local_clock"

    def format_short(self, lang: str = "en") -> str:
        if lang == "tr":
            ht = (
                f"Helltide AKTİF ({self.helltide_minutes} dk kaldı)"
                if self.helltide_active
                else f"Sonraki Helltide {self.helltide_minutes} dk sonra"
            )
            parts = [ht]
            if self.world_boss_minutes is not None:
                wb = self.world_boss_name or "World Boss"
                parts.append(f"{wb}: ~{self.world_boss_minutes} dk")
            if self.legion_minutes is not None:
                parts.append(f"Legion: ~{self.legion_minutes} dk")
            return " • ".join(parts)

        ht = (
            f"Helltide ACTIVE ({self.helltide_minutes}m left)"
            if self.helltide_active
            else f"Next Helltide in {self.helltide_minutes}m"
        )
        parts = [ht]
        if self.world_boss_minutes is not None:
            wb = self.world_boss_name or "World Boss"
            parts.append(f"{wb}: ~{self.world_boss_minutes}m")
        if self.legion_minutes is not None:
            parts.append(f"Legion: ~{self.legion_minutes}m")
        return " • ".join(parts)


def compute_helltide_status(now_utc: datetime | None = None) -> tuple[bool, int]:
    """Deterministic Diablo IV Helltide timer: active :00..:55 every hour, 5-minute reset :55..:00."""
    now = now_utc or datetime.now(timezone.utc)
    minute = now.minute
    if minute < 55:
        return True, 55 - minute
    return False, 60 - minute


def fetch_world_event_status(
    allow_network: bool = True,
    timeout_s: float = 2.5,
    now_utc: datetime | None = None,
) -> WorldEventStatus:
    """Return Helltide / World Boss / Legion timers (deterministic Helltide + optional public API)."""
    now = now_utc or datetime.now(timezone.utc)
    ht_active, ht_mins = compute_helltide_status(now)

    # Deterministic fallback estimates (Legion spawns every 25 minutes on a fixed cadence)
    epoch_min = int(now.timestamp() // 60)
    est_legion = 25 - (epoch_min % 25)
    est_boss = 210 - (epoch_min % 210)  # World Boss ~3.5 hours cadence

    if not allow_network:
        return WorldEventStatus(
            helltide_active=ht_active,
            helltide_minutes=ht_mins,
            legion_minutes=est_legion,
            world_boss_minutes=est_boss,
            source="local_clock",
        )

    # Try lightweight public community schedule API (gracefully ignores errors/timeouts, never blocks)
    try:
        req = urllib.request.Request(
            "https://helltides.com/api/schedule",
            headers={"User-Agent": "D4BuildCompanion/0.2", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        wb_mins = est_boss
        wb_name: str | None = None
        leg_mins = est_legion
        now_ts = now.timestamp()

        if isinstance(data, dict):
            wbs = data.get("world_boss") or []
            if isinstance(wbs, list) and wbs:
                ts0 = wbs[0].get("timestamp")
                if isinstance(ts0, (int, float)) and ts0 > now_ts:
                    wb_mins = max(1, int((ts0 - now_ts) // 60))
                wb_name = str(wbs[0].get("boss") or wbs[0].get("name") or "") or None
            legs = data.get("legion") or []
            if isinstance(legs, list) and legs:
                ts1 = legs[0].get("timestamp")
                if isinstance(ts1, (int, float)) and ts1 > now_ts:
                    leg_mins = max(1, int((ts1 - now_ts) // 60))
        return WorldEventStatus(
            helltide_active=ht_active,
            helltide_minutes=ht_mins,
            legion_minutes=leg_mins,
            world_boss_minutes=wb_mins,
            world_boss_name=wb_name,
            source="public_api",
        )
    except Exception:
        return WorldEventStatus(
            helltide_active=ht_active,
            helltide_minutes=ht_mins,
            legion_minutes=est_legion,
            world_boss_minutes=est_boss,
            source="local_clock",
        )
