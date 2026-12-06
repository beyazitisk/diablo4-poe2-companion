from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BossMatSpec:
    key: str
    mat_name_en: str
    mat_name_tr: str
    boss_name: str
    cost_per_run: int
    pinnacle_boss: str
    pinnacle_drop_per_run: int = 1  # Approx pinnacle keys dropped per lair chest
    pinnacle_cost_per_run: int = 2  # Pinnacle keys needed per Duriel / Andariel run


BOSS_MAT_SPECS: tuple[BossMatSpec, ...] = (
    BossMatSpec(
        key="living_steel",
        mat_name_en="Living Steel",
        mat_name_tr="Living Steel (Helltide)",
        boss_name="Grigoire",
        cost_per_run=12,
        pinnacle_boss="Echo of Duriel",
        pinnacle_drop_per_run=1,
        pinnacle_cost_per_run=2,
    ),
    BossMatSpec(
        key="malignant_hearts",
        mat_name_en="Malignant Hearts",
        mat_name_tr="Malignant Hearts (Whisper)",
        boss_name="Echo of Varshan",
        cost_per_run=4,
        pinnacle_boss="Echo of Duriel",
        pinnacle_drop_per_run=1,
        pinnacle_cost_per_run=2,
    ),
    BossMatSpec(
        key="exquisite_blood",
        mat_name_en="Exquisite Blood",
        mat_name_tr="Exquisite Blood (Blood Maiden)",
        boss_name="Lord Zir",
        cost_per_run=12,
        pinnacle_boss="Echo of Andariel",
        pinnacle_drop_per_run=1,
        pinnacle_cost_per_run=2,
    ),
    BossMatSpec(
        key="distilled_fear",
        mat_name_en="Distilled Fear",
        mat_name_tr="Distilled Fear (NMD)",
        boss_name="The Beast in the Ice",
        cost_per_run=12,
        pinnacle_boss="Echo of Andariel",
        pinnacle_drop_per_run=1,
        pinnacle_cost_per_run=2,
    ),
    BossMatSpec(
        key="stygian_keys",
        mat_name_en="Duriel / Andariel Direct Keys",
        mat_name_tr="Duriel / Andariel Doğrudan Anahtar",
        boss_name="Duriel / Andariel",
        cost_per_run=2,
        pinnacle_boss="Direct Pinnacle",
        pinnacle_drop_per_run=0,
        pinnacle_cost_per_run=2,
    ),
)


@dataclass
class BossRunsSummary:
    lair_runs_by_boss: dict[str, int] = field(default_factory=dict)
    total_lair_runs: int = 0
    estimated_duriel_runs: int = 0
    estimated_andariel_runs: int = 0
    direct_pinnacle_runs: int = 0
    total_pinnacle_runs: int = 0
    party_4p_equivalent_runs: int = 0


def calculate_boss_runs(counts: dict[str, int]) -> BossRunsSummary:
    """Calculate exact solo and 4-player rotation Lair + Pinnacle boss runs from material counts."""
    lair_runs: dict[str, int] = {}
    duriel_mats = 0
    andariel_mats = 0
    direct_pinnacle = 0

    for spec in BOSS_MAT_SPECS:
        qty = max(0, int(counts.get(spec.key, 0)))
        runs = qty // spec.cost_per_run
        if spec.key == "stygian_keys":
            direct_pinnacle = runs
        else:
            lair_runs[spec.boss_name] = runs
            if "Duriel" in spec.pinnacle_boss:
                duriel_mats += runs * spec.pinnacle_drop_per_run
            elif "Andariel" in spec.pinnacle_boss:
                andariel_mats += runs * spec.pinnacle_drop_per_run

    # Duriel needs pairs of Shards (Grigoire) + Eggs (Varshan); Andariel needs Shackles (Zir) + Dolls (Beast)
    est_duriel = min(lair_runs.get("Grigoire", 0), lair_runs.get("Echo of Varshan", 0)) // 2
    est_andariel = min(lair_runs.get("Lord Zir", 0), lair_runs.get("The Beast in the Ice", 0)) // 2
    total_lair = sum(lair_runs.values())
    total_pinnacle = est_duriel + est_andariel + direct_pinnacle
    return BossRunsSummary(
        lair_runs_by_boss=lair_runs,
        total_lair_runs=total_lair,
        estimated_duriel_runs=est_duriel,
        estimated_andariel_runs=est_andariel,
        direct_pinnacle_runs=direct_pinnacle,
        total_pinnacle_runs=total_pinnacle,
        party_4p_equivalent_runs=(total_lair + total_pinnacle) * 4,
    )
