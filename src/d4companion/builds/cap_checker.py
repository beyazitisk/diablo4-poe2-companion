from __future__ import annotations

from dataclasses import dataclass, field

from d4companion.state import GearLedger

ARMOR_CAP = 1000
RESIST_CAP = 70.0

TORMENT_PENALTIES: dict[int, tuple[int, float]] = {
    # torment_tier: (armor_penalty, resist_penalty_pct)
    0: (0, 0.0),
    1: (250, 25.0),
    2: (500, 50.0),
    3: (750, 75.0),
    4: (1000, 100.0),
}

RESIST_ELEMENTS: tuple[tuple[str, str], ...] = (
    ("fire_resistance", "Fire"),
    ("cold_resistance", "Cold"),
    ("lightning_resistance", "Lightning"),
    ("poison_resistance", "Poison"),
    ("shadow_resistance", "Shadow"),
)


@dataclass
class CapCheckReport:
    torment_tier: int
    effective_armor: int
    armor_cap: int = ARMOR_CAP
    armor_deficit: int = 0
    resistances: dict[str, float] = field(default_factory=dict)
    resist_deficits: dict[str, float] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)
    source_note: str = ""

    @property
    def all_capped(self) -> bool:
        return self.armor_deficit <= 0 and not self.resist_deficits


def estimate_stats_from_ledger(
    build_id: str,
    ledger: GearLedger,
    character: str = "Default",
) -> tuple[int, dict[str, float], int]:
    """Sum visible base Armor and Resistance affixes from saved equipped items in GearLedger."""
    equipped = ledger.get_all_equipped(build_id, character=character)
    total_armor = 0.0
    total_armor_pct = 0.0
    all_res = 0.0
    elem_res = {lbl: 0.0 for _, lbl in RESIST_ELEMENTS}

    for rec in equipped.values():
        item = rec.item
        for st in item.stats:
            if st.kind == "armor" and st.value is not None:
                total_armor += float(st.value)
        for aff in item.affixes:
            if aff.value is None:
                continue
            k = aff.canonical_name
            if k == "armor":
                total_armor += float(aff.value)
            elif k == "total_armor":
                total_armor_pct += float(aff.value)
            elif k == "resistance_to_all_elements" and aff.is_percent:
                all_res += float(aff.value)
            else:
                for rk, lbl in RESIST_ELEMENTS:
                    if k == rk and aff.is_percent:
                        elem_res[lbl] += float(aff.value)

    est_armor = int(round(total_armor * (1.0 + total_armor_pct / 100.0)))
    for lbl in elem_res:
        elem_res[lbl] = round(elem_res[lbl] + all_res, 1)
    return est_armor, elem_res, len(equipped)


def check_torment_caps(
    torment_tier: int,
    effective_armor: int,
    effective_resistances: dict[str, float],
    already_penalized: bool = True,
    lang: str = "en",
) -> CapCheckReport:
    """Check Armor (1,000 cap) and Elemental Resistances (70% cap) for a Torment tier.

    If `already_penalized` is True (e.g. numbers copied from Character Sheet 'C' while in that Torment),
    compares directly to 1,000 / 70%. If False (raw gear sum), applies Torment penalties first.
    """
    tier = max(0, min(4, int(torment_tier)))
    arm_pen, res_pen = TORMENT_PENALTIES[tier]

    net_armor = effective_armor if already_penalized else max(0, effective_armor - arm_pen)
    armor_def = max(0, ARMOR_CAP - net_armor)

    net_res: dict[str, float] = {}
    deficits: dict[str, float] = {}
    for _, lbl in RESIST_ELEMENTS:
        raw_val = float(effective_resistances.get(lbl, 0.0))
        val = raw_val if already_penalized else (raw_val - res_pen)
        net_res[lbl] = round(val, 1)
        if val < RESIST_CAP:
            deficits[lbl] = round(RESIST_CAP - val, 1)

    recs: list[str] = []
    if armor_def > 0:
        if lang == "tr":
            recs.append(
                f"Armor eksik: {net_armor}/{ARMOR_CAP} ({armor_def} eksik!). "
                "Çözüm: Pants/Chest'e Blacksmith -> Tempering 'Total Armor %' bas, Takıya Skull (+Armor) tak, "
                "Alchemist Tütsü 'Song of the Mountain' (+300 Armor) yak veya Juggernaut's Aspect kullan!"
            )
        else:
            recs.append(
                f"Armor short by {armor_def} ({net_armor}/{ARMOR_CAP})! "
                "Fix: Temper 'Total Armor %' on Pants/Chest at Blacksmith, socket Skull (+Armor) in Jewelry, "
                "pop Alchemist Incense 'Song of the Mountain' (+300 Armor), or imprint Juggernaut's Aspect."
            )
    else:
        if lang == "tr":
            recs.append(f"Armor TAMAM ({net_armor}/{ARMOR_CAP} — %85 fiziksel hasar azaltma sınırındasın!).")
        else:
            recs.append(f"Armor CAPPED ({net_armor}/{ARMOR_CAP} — max 85% physical DR reached!).")

    if deficits:
        low_str = ", ".join(f"{el} ({net_res[el]:.0f}% / -{gap:.0f}%)" for el, gap in deficits.items())
        if lang == "tr":
            recs.append(
                f"Direnç eksiği (%70 sınırı): {low_str}. "
                "Çözüm: Jeweler'da Yüzük/Amulet soketlerine Grand Diamond (+Tüm Direnç) veya eksik element Gem'i tak, "
                "Alchemist -> Soothing Spices Tütsüsü (+%10 Tüm Direnç) kullan, Paragon'dan All Res düğümlerini al!"
            )
        else:
            recs.append(
                f"Resistances below 70% cap: {low_str}. "
                "Fix: Socket Grand Diamonds (+All Res) or specific elemental Gems in Rings/Amulet at Jeweler, "
                "use Alchemist Incense 'Soothing Spices' (+10% All Res), or grab All Res nodes on Paragon!"
            )
    else:
        if lang == "tr":
            recs.append("Tüm Elemental Dirençler %70 sınırında — Torment hayatta kalma hazır!")
        else:
            recs.append("All 5 Elemental Resistances are CAPPED at 70% — Torment survival ready!")

    return CapCheckReport(
        torment_tier=tier,
        effective_armor=net_armor,
        armor_cap=ARMOR_CAP,
        armor_deficit=armor_def,
        resistances=net_res,
        resist_deficits=deficits,
        recommendations=recs,
    )
