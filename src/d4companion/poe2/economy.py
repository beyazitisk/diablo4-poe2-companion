from __future__ import annotations

"""Live Path of Exile 2 Economy Engine (official poe.ninja PoE 2 public API + disk cache).

100% read-only, respectful rate-limited public JSON consumption:
- Active leagues: `GET https://poe.ninja/poe2/api/economy/leagues`
- Live exchange rates: `GET https://poe.ninja/poe2/api/economy/exchange/current/overview?league=...&type=...`
- Caches snapshots to `%LOCALAPPDATA%\\SanctumForge\\poe2_economy_cache.json` (30-min TTL)
  and ships a curated offline fallback baseline so lookups stay <1 ms even offline.
"""

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from d4companion.paths import get_runtime_root

POE_NINJA_LEAGUES_URL = "https://poe.ninja/poe2/api/economy/leagues"
POE_NINJA_EXCHANGE_URL = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
POE_NINJA_USER_AGENT = "SanctumForge/1.2.0 (https://github.com/beyazitisk/diablo4-poe2-companion)"

DEFAULT_ECONOMY_CATEGORIES: tuple[str, ...] = (
    "Currency",
    "Fragments",
    "Delirium",
    "Ritual",
    "Essences",
    "SoulCores",
    "Runes",
    "Breach",
    "Abyss",
    "UncutGems",
)

# Curated fallback baseline (Exalted Orb = 1.0) used ONLY when offline / before first live refresh
_FALLBACK_PRICES_EX: dict[str, tuple[float, str]] = {
    "Mirror of Kalandra": (48000.0, "Currency"),
    "Divine Orb": (60.0, "Currency"),
    "Perfect Jeweller's Orb": (180.0, "Currency"),
    "Greater Jeweller's Orb": (24.0, "Currency"),
    "Orb of Annulment": (14.0, "Currency"),
    "Orb of Chance": (6.0, "Currency"),
    "Chaos Orb": (2.5, "Currency"),
    "Exalted Orb": (1.0, "Currency"),
    "Vaal Orb": (1.2, "Currency"),
    "Gemcutter's Prism": (2.0, "Currency"),
    "Regal Orb": (0.35, "Currency"),
    "Orb of Alchemy": (0.45, "Currency"),
    "Artificer's Orb": (0.6, "Currency"),
    "Lesser Jeweller's Orb": (0.25, "Currency"),
    "Glassblower's Bauble": (0.8, "Currency"),
    "Omen of Whittling": (450.0, "Ritual"),
    "Omen of Dextral Erasure": (520.0, "Ritual"),
    "Omen of Sinistral Erasure": (520.0, "Ritual"),
    "Omen of Dextral Annulment": (260.0, "Ritual"),
    "Omen of Sinistral Annulment": (260.0, "Ritual"),
    "Omen of Dextral Exaltation": (12.0, "Ritual"),
    "Omen of Sinistral Exaltation": (12.0, "Ritual"),
    "Omen of Greater Exaltation": (8.0, "Ritual"),
    "Omen of Abyssal Echoes": (55.0, "Ritual"),
    "Distilled Isolation": (240.0, "Delirium"),
    "Distilled Suffering": (110.0, "Delirium"),
    "Distilled Fear": (45.0, "Delirium"),
    "Distilled Despair": (12.0, "Delirium"),
    "Distilled Disgust": (8.0, "Delirium"),
    "Audience with the King": (180.0, "Fragments"),
    "Breachstone": (65.0, "Fragments"),
    "Simulacrum": (95.0, "Fragments"),
    "Soul Core of Azcapa": (25.0, "SoulCores"),
}

HttpGetFn = Callable[[str, dict[str, str]], bytes]


def _norm_key(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", (name or "").strip().lower()).strip()
    return s


@dataclass(frozen=True)
class Poe2PriceEntry:
    name: str
    category: str
    exalted_value: float
    divine_value: float
    change_7d_pct: float | None = None
    volume_exalted: float = 0.0
    is_live: bool = False

    def format_price(self, lang: str = "en") -> str:
        if self.divine_value >= 1.0:
            base = f"{self.divine_value:.2f} Div ({self.exalted_value:,.0f} Ex)"
        elif self.exalted_value >= 10.0:
            base = f"{self.exalted_value:.1f} Ex ({self.divine_value:.2f} Div)"
        elif self.exalted_value >= 1.0:
            base = f"{self.exalted_value:.2f} Ex"
        else:
            base = f"{self.exalted_value:.2f} Ex"
        trend = ""
        if self.change_7d_pct is not None and abs(self.change_7d_pct) >= 0.5:
            sign = "+" if self.change_7d_pct > 0 else ""
            unit = "7g" if lang == "tr" else "7d"
            trend = f" • {sign}{self.change_7d_pct:.1f}% ({unit})"
        src = "poe.ninja" if self.is_live else ("tahmini" if lang == "tr" else "est.")
        return f"≈ {base}{trend} [{src}]"


@dataclass
class Poe2EconomySnapshot:
    league: str = "Standard"
    fetched_at: float = 0.0
    divine_in_exalted: float = 60.0
    chaos_in_exalted: float = 2.5
    leagues: list[str] = field(default_factory=list)
    entries: dict[str, Poe2PriceEntry] = field(default_factory=dict)  # normalized_name -> Poe2PriceEntry
    is_live: bool = False

    def lookup(self, item_name: str, *, gem_level: int | None = None) -> Poe2PriceEntry | None:
        raw = (item_name or "").strip()
        if not raw:
            return None
        candidates: list[str] = []
        if gem_level is not None and "uncut" in raw.lower():
            candidates.append(f"{raw} (Level {gem_level})")
        candidates.append(raw)
        # Handle PoE 2 "Distilled X" <-> "Liquid X" naming seamlessly
        if raw.lower().startswith("distilled "):
            tail = raw[10:].strip()
            candidates.append(f"Liquid {tail}")
            candidates.append(f"Diluted Liquid {tail}")
            candidates.append(f"Concentrated Liquid {tail}")
        elif "liquid " in raw.lower():
            tail = raw.lower().split("liquid ", 1)[1].strip()
            candidates.append(f"Distilled {tail}")

        fallback_hit: Poe2PriceEntry | None = None
        for cand in candidates:
            nk = _norm_key(cand)
            if nk in self.entries:
                hit = self.entries[nk]
                if hit.is_live:
                    return hit
                if fallback_hit is None:
                    fallback_hit = hit
        if fallback_hit is not None:
            return fallback_hit
        # Partial exact-prefix match for stacked / leveled names
        nk0 = _norm_key(raw)
        if len(nk0) >= 6:
            for k, entry in self.entries.items():
                if k == nk0 or (k.startswith(nk0 + " ") and "diluted" not in k):
                    return entry
        return None

    def exalted_to_divine(self, exalted: float) -> float:
        rate = self.divine_in_exalted if self.divine_in_exalted > 0 else 60.0
        return round(exalted / rate, 3)

    def top_entries(self, category: str | None = None, limit: int = 20) -> list[Poe2PriceEntry]:
        items = list(self.entries.values())
        if self.is_live:
            live_only = [e for e in items if e.is_live]
            if live_only:
                items = live_only
        if category and category.lower() != "all":
            cat_low = category.lower()
            items = [e for e in items if e.category.lower() == cat_low]
        items.sort(key=lambda e: (-e.exalted_value, e.name))
        return items[:limit]


def _default_http_get(url: str, headers: dict[str, str]) -> bytes:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read()


def build_offline_baseline_snapshot(league: str = "Standard") -> Poe2EconomySnapshot:
    div_rate = _FALLBACK_PRICES_EX["Divine Orb"][0]
    entries: dict[str, Poe2PriceEntry] = {}
    for name, (ex_val, cat) in _FALLBACK_PRICES_EX.items():
        entries[_norm_key(name)] = Poe2PriceEntry(
            name=name,
            category=cat,
            exalted_value=ex_val,
            divine_value=round(ex_val / div_rate, 4),
            change_7d_pct=None,
            volume_exalted=0.0,
            is_live=False,
        )
    return Poe2EconomySnapshot(
        league=league or "Standard",
        fetched_at=0.0,
        divine_in_exalted=div_rate,
        chaos_in_exalted=_FALLBACK_PRICES_EX["Chaos Orb"][0],
        leagues=[league] if league else ["Standard"],
        entries=entries,
        is_live=False,
    )


class Poe2EconomyStore:
    """Disk-cached live PoE 2 economy store backed by official poe.ninja public JSON endpoints."""

    def __init__(
        self,
        cache_path: Path | None = None,
        *,
        ttl_seconds: float = 1800.0,
        http_get: HttpGetFn | None = None,
    ) -> None:
        self.cache_path = cache_path if cache_path is not None else (get_runtime_root() / "poe2_economy_cache.json")
        self.ttl_seconds = float(ttl_seconds)
        self._http_get: HttpGetFn = http_get or _default_http_get
        self._snapshot: Poe2EconomySnapshot = self._load_cache() or build_offline_baseline_snapshot()

    @property
    def snapshot(self) -> Poe2EconomySnapshot:
        return self._snapshot

    def _headers(self) -> dict[str, str]:
        return {"User-Agent": POE_NINJA_USER_AGENT, "Accept": "application/json"}

    def _load_cache(self) -> Poe2EconomySnapshot | None:
        if not self.cache_path.exists():
            return None
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return None
            entries: dict[str, Poe2PriceEntry] = {}
            for k, v in (raw.get("entries") or {}).items():
                if isinstance(v, dict) and v.get("name"):
                    entries[str(k)] = Poe2PriceEntry(
                        name=str(v["name"]),
                        category=str(v.get("category") or "Currency"),
                        exalted_value=float(v.get("exalted_value") or 0.0),
                        divine_value=float(v.get("divine_value") or 0.0),
                        change_7d_pct=float(v["change_7d_pct"]) if v.get("change_7d_pct") is not None else None,
                        volume_exalted=float(v.get("volume_exalted") or 0.0),
                        is_live=bool(v.get("is_live", False)),
                    )
            if not entries:
                return None
            return Poe2EconomySnapshot(
                league=str(raw.get("league") or "Standard"),
                fetched_at=float(raw.get("fetched_at") or 0.0),
                divine_in_exalted=float(raw.get("divine_in_exalted") or 60.0),
                chaos_in_exalted=float(raw.get("chaos_in_exalted") or 2.5),
                leagues=[str(x) for x in (raw.get("leagues") or [])],
                entries=entries,
                is_live=bool(raw.get("is_live", False)),
            )
        except Exception:
            return None

    def _save_cache(self, snap: Poe2EconomySnapshot) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "league": snap.league,
                "fetched_at": snap.fetched_at,
                "divine_in_exalted": snap.divine_in_exalted,
                "chaos_in_exalted": snap.chaos_in_exalted,
                "leagues": snap.leagues,
                "is_live": snap.is_live,
                "entries": {k: asdict(v) for k, v in snap.entries.items()},
            }
            self.cache_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def is_fresh(self, league: str | None = None) -> bool:
        if not self._snapshot.is_live or self._snapshot.fetched_at <= 0:
            return False
        if league and league.strip().lower() != self._snapshot.league.strip().lower():
            return False
        return (time.time() - self._snapshot.fetched_at) < self.ttl_seconds

    def fetch_leagues(self) -> list[str]:
        raw = self._http_get(POE_NINJA_LEAGUES_URL, self._headers())
        data = json.loads(raw.decode("utf-8", errors="replace"))
        out: list[str] = []
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, dict):
                    nm = str(entry.get("name") or entry.get("id") or "").strip()
                    if nm and nm not in out:
                        out.append(nm)
        return out

    def refresh(
        self,
        league: str | None = None,
        *,
        categories: tuple[str, ...] = DEFAULT_ECONOMY_CATEGORIES,
        force: bool = False,
    ) -> Poe2EconomySnapshot:
        """Fetch live PoE 2 prices from poe.ninja. Auto-falls back to active challenge league if Standard is empty."""
        req_league = (league or self._snapshot.league or "").strip()
        if not force and req_league and self.is_fresh(req_league):
            return self._snapshot

        leagues: list[str] = []
        try:
            leagues = self.fetch_leagues()
        except Exception:
            leagues = list(self._snapshot.leagues)

        # Pick effective league: if requested league is missing or "Standard" has empty trade volume, prefer active challenge league
        candidates: list[str] = []
        if req_league:
            candidates.append(req_league)
        for lg in leagues:
            if lg not in candidates and not lg.lower().startswith("hc "):
                candidates.append(lg)
        if not candidates:
            candidates.append("Standard")

        merged_entries: dict[str, Poe2PriceEntry] = dict(build_offline_baseline_snapshot(candidates[0]).entries)
        divine_in_ex = 60.0
        chaos_in_ex = 2.5
        effective_league = candidates[0]
        live_count = 0

        for cand_league in candidates[:2]:
            cat_hits = 0
            temp_entries: dict[str, Poe2PriceEntry] = {}
            temp_div = 0.0
            temp_chaos = 0.0
            q_league = urllib.parse.quote(cand_league, safe="")

            for cat in categories:
                url = f"{POE_NINJA_EXCHANGE_URL}?league={q_league}&type={urllib.parse.quote(cat, safe='')}"
                try:
                    raw = self._http_get(url, self._headers())
                    doc = json.loads(raw.decode("utf-8", errors="replace"))
                except Exception:
                    continue
                if not isinstance(doc, dict):
                    continue
                core = doc.get("core") if isinstance(doc.get("core"), dict) else {}
                rates = core.get("rates") if isinstance(core.get("rates"), dict) else {}
                div_per_ex = float(rates.get("divine") or 0.0)
                chaos_per_ex = float(rates.get("chaos") or 0.0)
                if div_per_ex > 0 and temp_div <= 0:
                    temp_div = round(1.0 / div_per_ex, 2)
                if chaos_per_ex > 0 and temp_chaos <= 0:
                    temp_chaos = round(1.0 / chaos_per_ex, 2)

                id_to_meta: dict[str, dict[str, Any]] = {}
                for it in doc.get("items") or []:
                    if isinstance(it, dict) and it.get("id"):
                        id_to_meta[str(it["id"])] = it
                for it in (core.get("items") or []):
                    if isinstance(it, dict) and it.get("id") and str(it["id"]) not in id_to_meta:
                        id_to_meta[str(it["id"])] = it

                eff_div_rate = temp_div if temp_div > 0 else 60.0
                for ln in doc.get("lines") or []:
                    if not isinstance(ln, dict):
                        continue
                    iid = str(ln.get("id") or "")
                    meta = id_to_meta.get(iid)
                    if not meta:
                        continue
                    nm = str(meta.get("name") or "").strip()
                    if not nm:
                        continue
                    ex_val = float(ln.get("primaryValue") or 0.0)
                    if ex_val <= 0:
                        continue
                    spark = ln.get("sparkline") if isinstance(ln.get("sparkline"), dict) else {}
                    chg = spark.get("totalChange")
                    chg_f = float(chg) if chg is not None else None
                    vol = float(ln.get("volumePrimaryValue") or 0.0)
                    temp_entries[_norm_key(nm)] = Poe2PriceEntry(
                        name=nm,
                        category=cat,
                        exalted_value=round(ex_val, 3),
                        divine_value=round(ex_val / eff_div_rate, 4),
                        change_7d_pct=round(chg_f, 2) if chg_f is not None else None,
                        volume_exalted=round(vol, 1),
                        is_live=True,
                    )
                    cat_hits += 1
                # If Currency itself returned 0 lines on Standard, immediately try active challenge league
                if cat == "Currency" and cat_hits == 0:
                    break

            if cat_hits > 0:
                effective_league = cand_league
                if temp_div > 0:
                    divine_in_ex = temp_div
                    temp_entries[_norm_key("Divine Orb")] = Poe2PriceEntry(
                        name="Divine Orb",
                        category="Currency",
                        exalted_value=divine_in_ex,
                        divine_value=1.0,
                        is_live=True,
                    )
                if temp_chaos > 0:
                    chaos_in_ex = temp_chaos
                # Recompute divine_value accurately with final divine_in_ex
                for nk, ent in temp_entries.items():
                    merged_entries[nk] = Poe2PriceEntry(
                        name=ent.name,
                        category=ent.category,
                        exalted_value=ent.exalted_value,
                        divine_value=round(ent.exalted_value / divine_in_ex, 4),
                        change_7d_pct=ent.change_7d_pct,
                        volume_exalted=ent.volume_exalted,
                        is_live=True,
                    )
                live_count = cat_hits
                break

        snap = Poe2EconomySnapshot(
            league=effective_league,
            fetched_at=time.time() if live_count > 0 else self._snapshot.fetched_at,
            divine_in_exalted=divine_in_ex,
            chaos_in_exalted=chaos_in_ex,
            leagues=leagues or [effective_league],
            entries=merged_entries,
            is_live=live_count > 0,
        )
        self._snapshot = snap
        if live_count > 0:
            self._save_cache(snap)
        return snap

    def lookup_price(self, item_name: str, *, gem_level: int | None = None) -> Poe2PriceEntry | None:
        return self._snapshot.lookup(item_name, gem_level=gem_level)
