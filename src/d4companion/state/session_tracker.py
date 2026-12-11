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

    def reset(self, game: str | None = None) -> None:
        if game in ("d4", "poe2"):
            self._game_stats[game] = {
                "started_at": time.monotonic(),
                "total_scanned": 0,
                "by_verdict": {},
                "trade_alerts_count": 0,
                "alt_matches_count": 0,
            }
            self.notable_drops = [d for d in self.notable_drops if d.game != game]
            self._recompute_totals()
            return
        self.started_at: float = time.monotonic()
        self.total_scanned: int = 0
        self.by_verdict: dict[str, int] = {}
        self.trade_alerts_count: int = 0
        self.alt_matches_count: int = 0
        self.notable_drops: list[SessionDropEntry] = []
        self._game_stats: dict[str, dict] = {}

    def _recompute_totals(self) -> None:
        self.total_scanned = sum(int(g.get("total_scanned", 0)) for g in self._game_stats.values())
        self.trade_alerts_count = sum(int(g.get("trade_alerts_count", 0)) for g in self._game_stats.values())
        self.alt_matches_count = sum(int(g.get("alt_matches_count", 0)) for g in self._game_stats.values())
        merged: dict[str, int] = {}
        for g in self._game_stats.values():
            for k, v in (g.get("by_verdict") or {}).items():
                merged[k] = merged.get(k, 0) + int(v)
        self.by_verdict = merged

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
        g_key = "poe2" if (game or "").lower() == "poe2" else "d4"
        gs = self._game_stats.setdefault(
            g_key,
            {
                "started_at": time.monotonic(),
                "total_scanned": 0,
                "by_verdict": {},
                "trade_alerts_count": 0,
                "alt_matches_count": 0,
            },
        )
        self.total_scanned += 1
        gs["total_scanned"] += 1
        v = verdict.upper()
        self.by_verdict[v] = self.by_verdict.get(v, 0) + 1
        gs["by_verdict"][v] = gs["by_verdict"].get(v, 0) + 1
        if is_trade_alert:
            self.trade_alerts_count += 1
            gs["trade_alerts_count"] += 1
        if alt_match_label:
            self.alt_matches_count += 1
            gs["alt_matches_count"] += 1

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
                    game=g_key,
                    item_name=item_name or "Unknown Item",
                    slot=slot,
                    verdict=v,
                    headline=headline,
                    trade_url=trade_url,
                    is_trade_alert=is_trade_alert,
                    alt_match_label=alt_match_label,
                ),
            )
            if len(self.notable_drops) > self.max_notable * 2:
                self.notable_drops = self.notable_drops[: self.max_notable * 2]

    def summary_for_game(self, game: str) -> dict[str, float | int]:
        g_key = "poe2" if (game or "").lower() == "poe2" else "d4"
        gs = self._game_stats.get(g_key)
        if not gs:
            return {
                "total_scanned": 0,
                "kept_count": 0,
                "salvaged_count": 0,
                "keep_rate_pct": 0.0,
                "items_per_hour": 0.0,
                "trade_alerts_count": 0,
                "alt_matches_count": 0,
            }
        tot = int(gs["total_scanned"])
        bv: dict[str, int] = gs["by_verdict"]
        kept = sum(bv.get(k, 0) for k in ("KEEP", "ENCHANT", "ASPECT", "CRAFT", "TRADE"))
        salv = sum(bv.get(k, 0) for k in ("SALVAGE", "DISENCHANT", "SALVAGE_BENCH", "VENDOR"))
        rate = round((kept / float(tot)) * 100.0, 1) if tot > 0 else 0.0
        hours = max(1.0 / 60.0, (time.monotonic() - float(gs["started_at"])) / 3600.0)
        iph = round(tot / hours, 1) if tot > 0 else 0.0
        return {
            "total_scanned": tot,
            "kept_count": kept,
            "salvaged_count": salv,
            "keep_rate_pct": rate,
            "items_per_hour": iph,
            "trade_alerts_count": int(gs["trade_alerts_count"]),
            "alt_matches_count": int(gs["alt_matches_count"]),
        }

    def notable_drops_for_game(self, game: str) -> list[SessionDropEntry]:
        g_key = "poe2" if (game or "").lower() == "poe2" else "d4"
        return [d for d in self.notable_drops if d.game == g_key][: self.max_notable]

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
