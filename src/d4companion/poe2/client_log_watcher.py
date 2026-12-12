from __future__ import annotations

"""Passive Path of Exile 2 `Client.txt` Live Log Watcher.

100% Read-Only & GGG ToS-safe (tails only newly appended lines of `logs/Client.txt`):
1. **Permanent Campaign Bonus Zone Coach (Acts 1–4):** Instantly reminds you of optional
   permanent Spirit (+30), Resistance (+10%), Life (+20), and Weapon Set Passive Points (+2)
   the exact second you step into that zone — never miss a permanent character bonus!
2. **Automatic Level-Up Milestone Sync:** Detects `Your character is now level N` and maps
   it directly to your active build's `leveling_order` step.
3. **Endgame Map Clear Timer & Maps/Hour Tracker:** Automatically timestamps Map ↔ Hideout
   transitions so your Mini HUD & Dashboard track live map timer, avg clear time & maps/hr.
4. **Incoming Trade Whisper Alert:** Parses `Hi, I would like to buy your ...` trade whispers
   into a crisp non-intrusive notification (Buyer, Item, Price, Stash Tab & Position).
"""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal


@dataclass(frozen=True)
class Poe2ZoneBonus:
    zone: str
    act: str
    kind: Literal["spirit", "resistance", "passive", "life", "choice"]
    reward_en: str
    reward_tr: str
    how_en: str
    how_tr: str

    def reward(self, lang: str = "en") -> str:
        return self.reward_tr if lang == "tr" else self.reward_en

    def how(self, lang: str = "en") -> str:
        return self.how_tr if lang == "tr" else self.how_en


# Complete Act 1–4 permanent campaign bonus lookup (lowercase zone -> Poe2ZoneBonus)
POE2_ZONE_BONUSES: dict[str, Poe2ZoneBonus] = {
    "clearfell": Poe2ZoneBonus(
        zone="Clearfell",
        act="Act 1",
        kind="resistance",
        reward_en="+10% Permanent Cold Resistance",
        reward_tr="+%10 Kalıcı Cold Resistance",
        how_en="Defeat Beira of the Rotten Pack & consume Head of the Winter Wolf.",
        how_tr="Beira of the Rotten Pack boss'unu kes ve Head of the Winter Wolf'u kullan.",
    ),
    "hunting grounds": Poe2ZoneBonus(
        zone="Hunting Grounds",
        act="Act 1",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Defeat The Crowbell & use Book of Specialisation.",
        how_tr="The Crowbell boss'unu kes ve Book of Specialisation'ı kullan.",
    ),
    "freythorn": Poe2ZoneBonus(
        zone="Freythorn",
        act="Act 1",
        kind="spirit",
        reward_en="+30 Permanent Spirit + Uncut Spirit Gem",
        reward_tr="+30 Kalıcı Spirit + Uncut Spirit Gem",
        how_en="Complete 3 Ritual Altars, defeat The King in the Mists & consume Gembloom Skull.",
        how_tr="3 Ritual Altar'ı bitir, The King in the Mists'i kes ve Gembloom Skull'u kullan.",
    ),
    "ogham farmlands": Poe2ZoneBonus(
        zone="Ogham Farmlands",
        act="Act 1",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Loot Una's Lute from the ruined shack and return it to Una in Clearfell Encampment.",
        how_tr="Harabe kulübeden Una's Lute'u al ve Clearfell Encampment'ta Una'ya teslim et.",
    ),
    "ogham manor": Poe2ZoneBonus(
        zone="Ogham Manor",
        act="Act 1",
        kind="life",
        reward_en="+20 Permanent Maximum Life",
        reward_tr="+20 Kalıcı Maksimum Can",
        how_en="Activate the 1st-floor altar, defeat Candlemass & consume Candlemass's Essence.",
        how_tr="1. kattaki sunağı aç, Candlemass'ı kes ve Candlemass's Essence'ı kullan.",
    ),
    "keth": Poe2ZoneBonus(
        zone="Keth",
        act="Act 2",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Defeat Kabala, Constrictor Queen (also drops Kabala Clan Relic).",
        how_tr="Kabala, Constrictor Queen boss'unu kes (Kabala Clan Relic de buradan düşer).",
    ),
    "deshar": Poe2ZoneBonus(
        zone="Deshar",
        act="Act 2",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Find the Final Letter on the fallen Faridun corpse and deliver it to Shambrin.",
        how_tr="Final Letter görev eşyasını bulup kampta Shambrin'e teslim et.",
    ),
    "the spires of deshar": Poe2ZoneBonus(
        zone="The Spires of Deshar",
        act="Act 2",
        kind="resistance",
        reward_en="+10% Permanent Lightning Resistance",
        reward_tr="+%10 Kalıcı Lightning Resistance",
        how_en="Click the Sisters of Garukhan Shrine inside the zone.",
        how_tr="Bölgedeki Sisters of Garukhan Shrine sunağına tıkla.",
    ),
    "valley of the titans": Poe2ZoneBonus(
        zone="Valley of the Titans",
        act="Act 2",
        kind="choice",
        reward_en="Swappable Charm Bonus (+30% Charges OR +30% Duration)",
        reward_tr="Değiştirilebilir Charm Bonusu (+%30 Dolum veya +%30 Süre)",
        how_en="Place Kabala Clan Relic + Sun Clan Relic into the altar next to the Waypoint.",
        how_tr="Waypoint yanındaki sunağa Kabala + Sun Clan Relic'lerini yerleştir.",
    ),
    "jungle ruins": Poe2ZoneBonus(
        zone="Jungle Ruins",
        act="Act 3",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Defeat Mighty Silverfist (optional gorilla boss).",
        how_tr="Mighty Silverfist opsiyonel boss'unu kes.",
    ),
    "the venom crypts": Poe2ZoneBonus(
        zone="The Venom Crypts",
        act="Act 3",
        kind="choice",
        reward_en="Permanent Venom Draught (Stun / Ailment / +25% Mana Regen)",
        reward_tr="Kalıcı Venom Draught Seçimi (Stun / Ailment / +%25 Mana Regen)",
        how_en="Loot Corpse-snake Venom and bring it to Servi in Ziggurat Encampment.",
        how_tr="Corpse-snake Venom'u alıp Ziggurat Encampment'ta Servi'ye götür (kalıcı seçim!).",
    ),
    "the azak bog": Poe2ZoneBonus(
        zone="The Azak Bog",
        act="Act 3",
        kind="spirit",
        reward_en="+30 Permanent Spirit",
        reward_tr="+30 Kalıcı Spirit",
        how_en="Defeat Ignagduk, the Bog Witch & consume Gemrot Skull.",
        how_tr="Ignagduk, the Bog Witch boss'unu kes ve Gemrot Skull'u kullan.",
    ),
    "jiquani's machinarium": Poe2ZoneBonus(
        zone="Jiquani's Machinarium",
        act="Act 3",
        kind="resistance",
        reward_en="+10% Permanent Fire Resistance",
        reward_tr="+%10 Kalıcı Fire Resistance",
        how_en="Insert a Small Soul Core at the Stone Altar, defeat Blackjaw & use Flame Core.",
        how_tr="Taş sunağa Small Soul Core koy, Blackjaw'ı kes ve Flame Core'u kullan.",
    ),
    "aggorat": Poe2ZoneBonus(
        zone="Aggorat",
        act="Act 3",
        kind="passive",
        reward_en="+2 Weapon Set Passive Skill Points",
        reward_tr="+2 Kalıcı Pasif Yetenek Puanı",
        how_en="Loot Sacrificial Heart from Vaal mobs and sacrifice it at the Blood Altar.",
        how_tr="Vaal yaratıklarından Sacrificial Heart düşürüp Blood Altar'da feda et.",
    ),
}

_TOWN_OR_HIDEOUT_HINTS: tuple[str, ...] = (
    "hideout",
    "encampment",
    "caravan",
    "ziggurat refuge",
    "refuge",
    "kingsmarch",
    "the ardura caravan",
    "clearfell encampment",
    "ziggurat encampment",
)

_ZONE_ENTER_RE = re.compile(
    r"\[INFO Client \d+\]\s*:\s*You have entered\s+(.+?)\.?\s*$",
    re.I,
)
_LEVEL_UP_RE = re.compile(
    r"\[INFO Client \d+\]\s*:\s*(?:Your character|(?P<char>[^\s(]+)\s*\([^)]+\))\s+is now level\s+(?P<lvl>\d+)",
    re.I,
)
_TRADE_WHISPER_RE = re.compile(
    r"\[INFO Client \d+\]\s*@(?:From\s+)?(?P<buyer>[^:\s][^:]{0,40}?):\s*"
    r"Hi,\s*I\s+(?:would\s+like|'d\s+like)\s+to\s+buy\s+your\s+(?P<item>.+?)\s+"
    r"listed\s+for\s+(?P<price>.+?)\s+in\s+(?P<league>[^(]+?)"
    r"(?:\s*\(stash tab \"(?P<tab>[^\"]+)\";\s*position:\s*left\s*(?P<x>\d+),\s*top\s*(?P<y>\d+)\))?\s*$",
    re.I,
)


@dataclass(frozen=True)
class Poe2LogEvent:
    kind: Literal["zone_enter", "level_up", "trade_whisper"]
    timestamp: float
    zone_name: str = ""
    zone_bonus: Poe2ZoneBonus | None = None
    is_hideout_or_town: bool = False
    level: int = 0
    character_name: str = ""
    buyer: str = ""
    trade_item: str = ""
    trade_price: str = ""
    trade_league: str = ""
    stash_tab: str = ""
    stash_pos: str = ""
    raw_line: str = ""


@dataclass(frozen=True)
class Poe2CompletedMapRun:
    zone_name: str
    duration_seconds: float
    completed_at: float


@dataclass
class Poe2MapSessionStats:
    current_zone: str = ""
    in_map: bool = False
    map_started_at: float = 0.0
    character_level: int = 0
    completed_runs: list[Poe2CompletedMapRun] = field(default_factory=list)
    trade_whispers_count: int = 0
    session_started_at: float = field(default_factory=time.time)

    @property
    def current_map_elapsed(self) -> float:
        if not self.in_map or self.map_started_at <= 0:
            return 0.0
        return max(0.0, time.time() - self.map_started_at)

    @property
    def maps_completed(self) -> int:
        return len(self.completed_runs)

    @property
    def avg_map_seconds(self) -> float:
        if not self.completed_runs:
            return 0.0
        return sum(r.duration_seconds for r in self.completed_runs) / len(self.completed_runs)

    @property
    def maps_per_hour(self) -> float:
        if not self.completed_runs:
            return 0.0
        elapsed_hr = max(1.0 / 60.0, (time.time() - self.session_started_at) / 3600.0)
        return round(len(self.completed_runs) / elapsed_hr, 1)


def lookup_poe2_zone_bonus(zone_name: str) -> Poe2ZoneBonus | None:
    low = (zone_name or "").strip().lower()
    if not low:
        return None
    if low in POE2_ZONE_BONUSES:
        return POE2_ZONE_BONUSES[low]
    # Handle "The Clearfell" vs "Clearfell" or "(Cruel)" suffix cleanly
    clean = re.sub(r"\s*\([^)]*\)\s*$", "", low).strip()
    if clean in POE2_ZONE_BONUSES:
        return POE2_ZONE_BONUSES[clean]
    if clean.startswith("the ") and clean[4:] in POE2_ZONE_BONUSES:
        return POE2_ZONE_BONUSES[clean[4:]]
    if f"the {clean}" in POE2_ZONE_BONUSES:
        return POE2_ZONE_BONUSES[f"the {clean}"]
    return None


def is_poe2_town_or_hideout(zone_name: str) -> bool:
    low = (zone_name or "").strip().lower()
    return any(tok in low for tok in _TOWN_OR_HIDEOUT_HINTS)


def parse_poe2_log_line(line: str, *, now: float | None = None) -> Poe2LogEvent | None:
    """Parse a single `Client.txt` line into a structured `Poe2LogEvent` (or None if irrelevant)."""
    ts = now if now is not None else time.time()
    txt = (line or "").strip()
    if not txt:
        return None

    m_z = _ZONE_ENTER_RE.search(txt)
    if m_z:
        zname = m_z.group(1).strip().rstrip(".")
        return Poe2LogEvent(
            kind="zone_enter",
            timestamp=ts,
            zone_name=zname,
            zone_bonus=lookup_poe2_zone_bonus(zname),
            is_hideout_or_town=is_poe2_town_or_hideout(zname),
            raw_line=txt,
        )

    m_l = _LEVEL_UP_RE.search(txt)
    if m_l:
        return Poe2LogEvent(
            kind="level_up",
            timestamp=ts,
            level=int(m_l.group("lvl")),
            character_name=(m_l.group("char") or "").strip(),
            raw_line=txt,
        )

    m_t = _TRADE_WHISPER_RE.search(txt)
    if m_t:
        tab = (m_t.group("tab") or "").strip()
        px = m_t.group("x")
        py = m_t.group("y")
        pos = f"left {px}, top {py}" if (px and py) else ""
        return Poe2LogEvent(
            kind="trade_whisper",
            timestamp=ts,
            buyer=m_t.group("buyer").strip(),
            trade_item=m_t.group("item").strip(),
            trade_price=m_t.group("price").strip(),
            trade_league=m_t.group("league").strip(),
            stash_tab=tab,
            stash_pos=pos,
            raw_line=txt,
        )
    return None


def discover_poe2_client_log_path(custom_path: str | Path | None = None) -> Path | None:
    """Locate Path of Exile 2's `logs/Client.txt` across Steam & Standalone Windows installs."""
    if custom_path:
        p = Path(custom_path)
        if p.is_file():
            return p

    rel_candidates = (
        "Program Files (x86)/Steam/steamapps/common/Path of Exile 2/logs/Client.txt",
        "SteamLibrary/steamapps/common/Path of Exile 2/logs/Client.txt",
        "Steam/steamapps/common/Path of Exile 2/logs/Client.txt",
        "Games/Steam/steamapps/common/Path of Exile 2/logs/Client.txt",
        "Program Files (x86)/Grinding Gear Games/Path of Exile 2/logs/Client.txt",
        "Program Files/Grinding Gear Games/Path of Exile 2/logs/Client.txt",
    )
    for drive in ("C:", "D:", "E:", "F:", "G:"):
        for rel in rel_candidates:
            cand = Path(f"{drive}/{rel}")
            try:
                if cand.is_file():
                    return cand
            except OSError:
                continue
    return None


class Poe2ClientLogWatcher:
    """Non-blocking incremental tailer for PoE 2 `logs/Client.txt` (read-only, zero CPU idle)."""

    def __init__(
        self,
        log_path: Path | None = None,
        *,
        on_event: Callable[[Poe2LogEvent], None] | None = None,
        start_at_end: bool = True,
    ) -> None:
        self.log_path: Path | None = log_path
        self.on_event = on_event
        self.stats = Poe2MapSessionStats()
        self._offset: int = 0
        self._initialized: bool = False
        self._start_at_end = start_at_end
        if self.log_path is not None:
            self._init_offset()

    def set_log_path(self, path: Path | None) -> None:
        self.log_path = path
        self._initialized = False
        self._offset = 0
        if self.log_path is not None:
            self._init_offset()

    def _init_offset(self) -> None:
        if self.log_path is None or not self.log_path.is_file():
            return
        try:
            self._offset = self.log_path.stat().st_size if self._start_at_end else 0
            self._initialized = True
        except OSError:
            pass

    def poll(self, *, now: float | None = None) -> list[Poe2LogEvent]:
        """Read only newly appended lines since last poll, update map/level stats, and return events."""
        if self.log_path is None:
            self.log_path = discover_poe2_client_log_path()
            if self.log_path is None:
                return []
        if not self.log_path.is_file():
            return []
        if not self._initialized:
            self._init_offset()
            if self._start_at_end:
                return []

        events: list[Poe2LogEvent] = []
        try:
            size = self.log_path.stat().st_size
            if size < self._offset:
                # File rotated / truncated on PoE 2 restart
                self._offset = 0
            if size == self._offset:
                return []
            with self.log_path.open("rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(min(262144, size - self._offset))
                self._offset = fh.tell()
        except OSError:
            return []

        ts = now if now is not None else time.time()
        for raw_ln in chunk.decode("utf-8", errors="replace").splitlines():
            ev = parse_poe2_log_line(raw_ln, now=ts)
            if ev is None:
                continue
            self._apply_event(ev)
            events.append(ev)
            if self.on_event is not None:
                try:
                    self.on_event(ev)
                except Exception:
                    pass
        return events

    def _apply_event(self, ev: Poe2LogEvent) -> None:
        if ev.kind == "level_up":
            self.stats.character_level = max(self.stats.character_level, ev.level)
        elif ev.kind == "trade_whisper":
            self.stats.trade_whispers_count += 1
        elif ev.kind == "zone_enter":
            prev_zone = self.stats.current_zone
            # Complete previous map run if leaving a combat zone for a different zone/hideout
            if self.stats.in_map and prev_zone and prev_zone.lower() != ev.zone_name.lower():
                dur = max(1.0, ev.timestamp - self.stats.map_started_at)
                if dur >= 10.0:
                    self.stats.completed_runs.append(
                        Poe2CompletedMapRun(
                            zone_name=prev_zone,
                            duration_seconds=round(dur, 1),
                            completed_at=ev.timestamp,
                        )
                    )
                    if len(self.stats.completed_runs) > 50:
                        self.stats.completed_runs = self.stats.completed_runs[-50:]
            self.stats.current_zone = ev.zone_name
            if ev.is_hideout_or_town:
                self.stats.in_map = False
                self.stats.map_started_at = 0.0
            else:
                if not self.stats.in_map or prev_zone.lower() != ev.zone_name.lower():
                    self.stats.in_map = True
                    self.stats.map_started_at = ev.timestamp

    def reset_session(self) -> None:
        self.stats = Poe2MapSessionStats(
            current_zone=self.stats.current_zone,
            character_level=self.stats.character_level,
        )
