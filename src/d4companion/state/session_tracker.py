from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SessionDropEntry:
    timestamp: str
    game: str  # "d4" | "poe2"
    item_name: str
    slot: str
    verdict: str
    headline: str
    trade_url: str | None = None
    is_trade_alert: bool = False
    alt_match_label: str = ""


class SessionTracker:
    """Lightweight in-memory session farm & loot statistics tracker (D4 + PoE 2)."""

    def __init__(self, max_notable: int = 25) -> None:
        self.max_notable = max_notable
        self.reset()

    def reset(self) -> None:
        self.started_at: float = time.monotonic()
        self.total_scanned: int = 0
        self.by_verdict: dict[str, int] = {}
        self.trade_alerts_count: int = 0
        self.alt_matches_count: int = 0
        self.notable_drops: list[SessionDropEntry] = []

    def record_scan(
        self,
        *,
        game: str,
        item_name: str,
        slot: str,
        verdict: str,
        headline: str,
        trade_url: str | None = None,
        is_trade_alert: bool = False,
        alt_match_label: str = "",
    ) -> None:
        self.total_scanned += 1
        v = verdict.upper()
        self.by_verdict[v] = self.by_verdict.get(v, 0) + 1
        if is_trade_alert:
            self.trade_alerts_count += 1
        if alt_match_label:
            self.alt_matches_count += 1

        is_notable = (
            v in ("KEEP", "ENCHANT", "ASPECT", "CRAFT", "TRADE", "WAYSTONE_DANGER")
            or is_trade_alert
            or bool(alt_match_label)
        )
        if is_notable:
            self.notable_drops.insert(
                0,
                SessionDropEntry(
                    timestamp=datetime.now().strftime("%H:%M:%S"),
                    game=game,
                    item_name=item_name or "Unknown Item",
                    slot=slot,
                    verdict=v,
                    headline=headline,
                    trade_url=trade_url,
                    is_trade_alert=is_trade_alert,
                    alt_match_label=alt_match_label,
                ),
            )
            if len(self.notable_drops) > self.max_notable:
                self.notable_drops = self.notable_drops[: self.max_notable]

    @property
    def kept_count(self) -> int:
        return sum(self.by_verdict.get(k, 0) for k in ("KEEP", "ENCHANT", "ASPECT", "CRAFT", "TRADE"))

    @property
    def salvaged_count(self) -> int:
        return sum(self.by_verdict.get(k, 0) for k in ("SALVAGE", "DISENCHANT", "SALVAGE_BENCH", "VENDOR"))

    @property
    def keep_rate_pct(self) -> float:
        if self.total_scanned <= 0:
            return 0.0
        return round((self.kept_count / float(self.total_scanned)) * 100.0, 1)

    @property
    def elapsed_minutes(self) -> float:
        return max(0.01, (time.monotonic() - self.started_at) / 60.0)

    @property
    def items_per_hour(self) -> float:
        if self.total_scanned <= 0:
            return 0.0
        # Avoid absurd spikes during first 30 seconds by clamping divisor to >= 1 min
        hours = max(1.0 / 60.0, (time.monotonic() - self.started_at) / 3600.0)
        return round(self.total_scanned / hours, 1)
