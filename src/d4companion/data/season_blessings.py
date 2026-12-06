from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from d4companion.builds.schema import ActivityNodeAlloc, ActivityTreeSpec

if TYPE_CHECKING:
    from d4companion.builds.schema import BuildProfile

_BLESSINGS_PATH = Path(__file__).resolve().parent / "season_blessings.yaml"

_FALLBACK_DATA: dict[str, Any] = {
    "season_name_en": "Season 16: Tyrael's Gambit",
    "season_name_tr": "Sezon 16: Tyrael's Gambit",
    "respec_tip_en": "Tip: You can respec Smoldering Ashes anytime for a small Gold cost once Reputation is maxed.",
    "respec_tip_tr": "İpucu: İtibar (Reputation) dolunca Smoldering Ashes puanlarını Altın ile ücretsiz gibi sıfırlayabilirsin.",
    "blessings": {
        "tyraels_blessing": {
            "name": "Urn of Tyrael's Blessing",
            "max_ranks": 4,
            "effect_en": "Boosts the amount of Seasonal Reputation earned from all sources.",
            "effect_tr": "Tüm kaynaklardan kazanılan Sezonluk İtibar (Reputation) miktarını artırır.",
            "why_leveling_en": "Max FIRST (4/4): Fastest way to unlock Seasonal Ranks and Smoldering Ashes.",
            "why_leveling_tr": "ÖNCE BUNU FULLA (4/4): Sezon Rütbelerini ve yeni Smoldering Ashes puanlarını en hızlı bu açar.",
            "why_endgame_en": "Max FIRST (4/4) until Reputation board is capped, then respec Ashes.",
            "why_endgame_tr": "Sezon İtibar tablosu bitene kadar İLK (4/4) fulla, bitince puanları aktar.",
        },
        "masterworking": {
            "name": "Urn of Masterworking",
            "max_ranks": 4,
            "effect_en": "Boosts the chance to drop additional Obducite.",
            "effect_tr": "Ekstra Obducite düşme şansını artırır.",
            "why_leveling_en": "4th while leveling: Invest once Nightmare Dungeons & Hordes unlock.",
            "why_leveling_tr": "Seviye atlarken 4. sıra: Nightmare Dungeon & Hordes açılınca yatır.",
            "why_endgame_en": "2nd Priority (4/4): Obducite is the #1 Endgame Masterworking bottleneck.",
            "why_endgame_tr": "2. Öncelik (4/4): Endgame Masterworking için en büyük darboğaz Obducite'tir.",
        },
        "glyphs": {
            "name": "Urn of Glyphs",
            "max_ranks": 4,
            "effect_en": "Grants a chance to earn an extra upgrade when improving Glyphs.",
            "effect_tr": "Pit'te Glyph yükseltirken fazladan seviye kazanma şansı verir.",
            "why_leveling_en": "5th while leveling: Prioritize after Lv 60 once Pit Glyph leveling starts.",
            "why_leveling_tr": "Seviye atlarken 5. sıra: Lv 60 sonrası Pit'te Glyph kasmaya başlayınca önceliklenir.",
            "why_endgame_en": "3rd Priority (4/4): Accelerates Paragon Glyph scaling (Lv 15 → 46 → 100).",
            "why_endgame_tr": "3. Öncelik (4/4): Paragon Glyph yükseltmelerini (Sv 15 → 46 → 100) hızlandırır.",
        },
        "ancestral_whispers": {
            "name": "Urn of Ancestral Whispers",
            "max_ranks": 4,
            "effect_en": "Boosts the chance for an Ancestral Cache to appear when turning in Whispers.",
            "effect_tr": "Tree of Whispers teslimlerinde Ancestral Sandık çıkma şansını artırır.",
            "why_leveling_en": "3rd while leveling: Extra Whisper caches for XP, Gold, and early Ancestrals.",
            "why_leveling_tr": "Seviye atlarken 3. sıra: Whisper teslimlerinden ekstra XP, Altın ve Ancestral sandık verir.",
            "why_endgame_en": "4th Priority (4/4): Passive Greater Affix Ancestrals, Boss Keys, and Gold.",
            "why_endgame_tr": "4. Öncelik (4/4): Pasif Greater Affix Ancestral, Boss anahtarı ve Altın kaynağı.",
        },
        "reclamation": {
            "name": "Urn of Reclamation",
            "max_ranks": 4,
            "effect_en": "Boosts the chance of rare materials from salvage.",
            "effect_tr": "Eşya parçalarken (Salvage) nadir materyal çıkma şansını artırır.",
            "why_leveling_en": "2nd while leveling: Solves early Veiled Crystal & Forgotten Soul shortages.",
            "why_leveling_tr": "Seviye atlarken 2. sıra: Erken seviyede Temper & Aspect materyal kıtlığını çözer.",
            "why_endgame_en": "5th Priority (4/4): Lowest priority once your endgame salvage stockpile is healthy.",
            "why_endgame_tr": "5. Öncelik (4/4): Endgame materyal stoğun oturunca en son öncelik olur.",
        },
    },
    "profiles": {
        "leveling": {
            "id": "Season16_Blessings_Leveling",
            "label_en": "Season Blessings — Leveling Priority (Lv 1–60)",
            "label_tr": "Sezon Lütufları — Seviye Atlama Sırası (Sv 1–60)",
            "order": ["tyraels_blessing", "reclamation", "ancestral_whispers", "masterworking", "glyphs"],
        },
        "endgame": {
            "id": "Season16_Blessings_Endgame",
            "label_en": "Season Blessings — Endgame Priority (Torment 1–4)",
            "label_tr": "Sezon Lütufları — Endgame Sırası (Torment 1–4)",
            "order": ["tyraels_blessing", "masterworking", "glyphs", "ancestral_whispers", "reclamation"],
        },
    },
}


@dataclass(frozen=True)
class SeasonBlessingEntry:
    order: int
    key: str
    name: str
    max_ranks: int
    effect: str
    reason: str


@dataclass(frozen=True)
class SeasonBlessingsProfile:
    id: str
    mode: str  # "leveling" | "endgame"
    season_name: str
    label: str
    respec_tip: str
    entries: list[SeasonBlessingEntry] = field(default_factory=list)

    @property
    def total_ashes(self) -> int:
        return sum(e.max_ranks for e in self.entries)

    def to_activity_tree(self) -> ActivityTreeSpec:
        nodes = [
            ActivityNodeAlloc(
                order=e.order,
                name=e.name,
                points=e.max_ranks,
                max_points=e.max_ranks,
                description=f"{e.effect} — {e.reason}",
            )
            for e in self.entries
        ]
        return ActivityTreeSpec(
            id=self.id,
            name=self.label,
            category="blessings",
            total_points=self.total_ashes,
            nodes=nodes,
        )


@lru_cache(maxsize=1)
def _load_raw_catalog() -> dict[str, Any]:
    if _BLESSINGS_PATH.exists():
        try:
            loaded = yaml.safe_load(_BLESSINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("blessings") and loaded.get("profiles"):
                return loaded
        except Exception:
            pass
    return _FALLBACK_DATA


def get_season_blessings_profiles(lang: str = "en") -> dict[str, SeasonBlessingsProfile]:
    """Return both Leveling and Endgame Season 16 Smoldering Ashes Blessing priority profiles."""
    raw = _load_raw_catalog()
    is_tr = lang == "tr"
    season_name = str(raw.get("season_name_tr" if is_tr else "season_name_en") or "Season 16")
    respec_tip = str(raw.get("respec_tip_tr" if is_tr else "respec_tip_en") or "")
    blessings_map = raw.get("blessings") or {}
    profiles_map = raw.get("profiles") or {}

    out: dict[str, SeasonBlessingsProfile] = {}
    for mode in ("leveling", "endgame"):
        p_raw = profiles_map.get(mode) or {}
        entries: list[SeasonBlessingEntry] = []
        for idx, bkey in enumerate(p_raw.get("order") or [], start=1):
            b = blessings_map.get(bkey) or {}
            if not b:
                continue
            eff = str(b.get("effect_tr" if is_tr else "effect_en") or "")
            why_key = f"why_{mode}_{'tr' if is_tr else 'en'}"
            reason = str(b.get(why_key) or "")
            entries.append(
                SeasonBlessingEntry(
                    order=idx,
                    key=str(bkey),
                    name=str(b.get("name") or bkey),
                    max_ranks=int(b.get("max_ranks") or 4),
                    effect=eff,
                    reason=reason,
                )
            )
        out[mode] = SeasonBlessingsProfile(
            id=str(p_raw.get("id") or f"Season16_Blessings_{mode.title()}"),
            mode=mode,
            season_name=season_name,
            label=str(p_raw.get("label_tr" if is_tr else "label_en") or f"Season Blessings ({mode})"),
            respec_tip=respec_tip,
            entries=entries,
        )
    return out


def is_leveling_build(build: BuildProfile | None) -> bool:
    if build is None:
        return False
    if build.active_stage and build.active_stage.lower() in ("leveling", "starter"):
        return True
    if build.active_stage and build.active_stage.lower() in ("ancestral", "endgame"):
        return False
    blob = f"{build.name} {build.description}".lower()
    return "leveling" in blob or "1 - 60" in blob or "1 - 70" in blob or "1-60" in blob or "1-70" in blob


def resolve_blessing_profile_for_build(
    build: BuildProfile | None,
    lang: str = "en",
) -> SeasonBlessingsProfile:
    """Return the best-matched Season Blessings priority profile (Leveling vs Endgame) for a build."""
    profiles = get_season_blessings_profiles(lang=lang)
    mode = "leveling" if is_leveling_build(build) else "endgame"
    return profiles[mode]


def build_season_blessing_trees(
    build: BuildProfile | None,
    lang: str = "en",
) -> list[ActivityTreeSpec]:
    """Return interactive ActivityTreeSpec objects for Season Blessings (matched build mode first)."""
    profiles = get_season_blessings_profiles(lang=lang)
    primary_mode = "leveling" if is_leveling_build(build) else "endgame"
    alt_mode = "endgame" if primary_mode == "leveling" else "leveling"
    return [
        profiles[primary_mode].to_activity_tree(),
        profiles[alt_mode].to_activity_tree(),
    ]
