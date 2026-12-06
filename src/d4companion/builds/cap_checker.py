from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from d4companion.state import GearLedger

if TYPE_CHECKING:
    from d4companion.parsing.stats_panel_parser import CharacterStatsSnapshot

ARMOR_CAP = 1000
RESIST_CAP = 70.0
ATTACK_SPEED_CAP1 = 100.0
CRIT_CHANCE_CAP = 100.0
MOVEMENT_SPEED_CAP = 200.0

TORMENT_MIN_LIFE: dict[int, int] = {
    0: 1500,
    1: 4000,
    2: 7500,
    3: 12000,
    4: 18000,
}

ATTACK_SPEED_TIERS: tuple[float, ...] = (40.0, 68.0, 89.0, 100.0)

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


@dataclass
class BreakpointFinding:
    stat: str
    value: float
    unit: str  # "%" | ""
    status: Literal["ok", "low", "overcap"]
    target_label: str
    advice: str


@dataclass
class BreakpointReport:
    torment_tier: int
    findings: list[BreakpointFinding] = field(default_factory=list)

    @property
    def has_warnings(self) -> bool:
        return any(f.status in ("low", "overcap") for f in self.findings)

    def format_lines(self, lang: str = "en") -> list[str]:
        if not self.findings:
            return []
        hdr = (
            "=== Savaş Kırılım Noktaları (Combat Breakpoints — 'C' Paneli) ==="
            if lang == "tr"
            else "=== Combat Breakpoints ('C' Panel Analysis) ==="
        )
        out = [hdr]
        icon_map = {"ok": "✓", "low": "⚠", "overcap": "⚡"}
        for f in self.findings:
            val_str = f"{int(round(f.value)):,}" if f.unit == "" else f"{f.value:.1f}{f.unit}"
            out.append(f"  {icon_map[f.status]} {f.stat}: {val_str} ({f.target_label}) — {f.advice}")
        return out


def evaluate_combat_breakpoints(
    snapshot: CharacterStatsSnapshot,
    torment_tier: int = 1,
    lang: str = "en",
) -> BreakpointReport:
    """Evaluate Diablo IV Combat Breakpoints from a CharacterStatsSnapshot ('C' panel OCR)."""
    tier = max(0, min(4, int(torment_tier)))
    is_tr = lang == "tr"
    findings: list[BreakpointFinding] = []

    # 1. Attack Speed Cap 1 (100% cap + frame breakpoints 40% / 68% / 89% / 100%)
    if snapshot.attack_speed_bonus is not None:
        val = float(snapshot.attack_speed_bonus)
        if val > ATTACK_SPEED_CAP1:
            waste = round(val - ATTACK_SPEED_CAP1, 1)
            findings.append(
                BreakpointFinding(
                    stat="Attack Speed (Cap 1)",
                    value=val,
                    unit="%",
                    status="overcap",
                    target_label="Cap 100%",
                    advice=(
                        f"+{waste:g}% boşa gidiyor (Cap 1 sınırı %100)! Fazlayı Crit/Vulnerable veya Ana Stat'a çevir."
                        if is_tr
                        else f"+{waste:g}% wasted above Cap 1 (100%)! Reroll excess to Crit/Vulnerable/Main Stat."
                    ),
                )
            )
        elif val >= 89.0:
            findings.append(
                BreakpointFinding(
                    stat="Attack Speed (Cap 1)",
                    value=val,
                    unit="%",
                    status="ok",
                    target_label="89–100% Top Tier",
                    advice=(
                        "Üst çerçeve hızında (89%+ kırılımı aşıldı — Cap 1 %100'e çok yakın)."
                        if is_tr
                        else "Top frame tier reached (89%+ breakpoint cleared — near 100% Cap 1)."
                    ),
                )
            )
        else:
            next_bp = next((bp for bp in ATTACK_SPEED_TIERS if val < bp), 100.0)
            gap = round(next_bp - val, 1)
            findings.append(
                BreakpointFinding(
                    stat="Attack Speed (Cap 1)",
                    value=val,
                    unit="%",
                    status="ok" if val >= 68.0 else "low",
                    target_label=f"Next BP {next_bp:g}%",
                    advice=(
                        f"Sıradaki hız kırılımı ({next_bp:g}%) için +{gap:g}% daha gerekir (Yüzük/Eldiven/Elixir)."
                        if is_tr
                        else f"Need +{gap:g}% more to hit next frame tier ({next_bp:g}%) via Rings/Gloves/Elixir."
                    ),
                )
            )

    # 2. Critical Strike Chance (100% hard cap)
    if snapshot.critical_strike_chance is not None:
        val = float(snapshot.critical_strike_chance)
        if val > CRIT_CHANCE_CAP:
            waste = round(val - CRIT_CHANCE_CAP, 1)
            findings.append(
                BreakpointFinding(
                    stat="Critical Strike Chance",
                    value=val,
                    unit="%",
                    status="overcap",
                    target_label="Cap 100%",
                    advice=(
                        f"+{waste:g}% fazla Crit Chance (%100 üstü boşa gider) — bir Yüzük/Eldiven statını değiştir."
                        if is_tr
                        else f"+{waste:g}% over 100% Crit cap — reroll a Ring/Gloves Crit affix into DPS/Life."
                    ),
                )
            )
        elif val >= 70.0:
            findings.append(
                BreakpointFinding(
                    stat="Critical Strike Chance",
                    value=val,
                    unit="%",
                    status="ok",
                    target_label="70–100% Target",
                    advice=(
                        "Endgame için harika Kritik Şansı (buff/pasiflerle %100'e ulaşır)."
                        if is_tr
                        else "Strong endgame Crit Chance (easily hits 100% with in-combat passives/buffs)."
                    ),
                )
            )
        else:
            gap = round(70.0 - val, 1)
            findings.append(
                BreakpointFinding(
                    stat="Critical Strike Chance",
                    value=val,
                    unit="%",
                    status="low",
                    target_label="Target ≥70%",
                    advice=(
                        f"Endgame istikrarı için ~+{gap:g}% daha hedefle (Yüzük, Eldiven, Kolye, Heir of Perdition)."
                        if is_tr
                        else f"Aim for ~+{gap:g}% more (Rings, Gloves, Amulet, or Heir of Perdition) for consistent crits."
                    ),
                )
            )

    # 3. Cooldown Reduction (35–55%+ target, diminishing returns >65%)
    if snapshot.cooldown_reduction is not None:
        val = float(snapshot.cooldown_reduction)
        if val > 65.0:
            findings.append(
                BreakpointFinding(
                    stat="Cooldown Reduction",
                    value=val,
                    unit="%",
                    status="ok",
                    target_label="65%+ High DR",
                    advice=(
                        "Çok yüksek CDR (65%+ sonrası azalan verim başlar; ek hasar/can önceliklendirilebilir)."
                        if is_tr
                        else "Very high CDR (diminishing returns steep above 65%; prioritize multipliers/Life next)."
                    ),
                )
            )
        elif val >= 35.0:
            findings.append(
                BreakpointFinding(
                    stat="Cooldown Reduction",
                    value=val,
                    unit="%",
                    status="ok",
                    target_label="35–55%+ Target",
                    advice=(
                        "Akıcı skill döngüsü için sağlam CDR aralığında."
                        if is_tr
                        else "Healthy CDR band for smooth Ultimate / Defensive skill uptime."
                    ),
                )
            )
        else:
            gap = round(35.0 - val, 1)
            findings.append(
                BreakpointFinding(
                    stat="Cooldown Reduction",
                    value=val,
                    unit="%",
                    status="low",
                    target_label="Target ≥35%",
                    advice=(
                        f"Daha akıcı rotasyon için Miğfer/Kolye/Focus'tan +{gap:g}% CDR ekle (veya Shako)."
                        if is_tr
                        else f"Add ~+{gap:g}% CDR on Helm/Amulet/Offhand (or Harlequin Crest) for smoother uptime."
                    ),
                )
            )

    # 4. Movement Speed (200% hard cap)
    if snapshot.movement_speed is not None:
        val = float(snapshot.movement_speed)
        if val > MOVEMENT_SPEED_CAP:
            waste = round(val - MOVEMENT_SPEED_CAP, 1)
            findings.append(
                BreakpointFinding(
                    stat="Movement Speed",
                    value=val,
                    unit="%",
                    status="overcap",
                    target_label="Cap 200%",
                    advice=(
                        f"+{waste:g}% boşa gidiyor (%200 sınırı) — Bot/Kolye hızını savunma/hasar statına çevir."
                        if is_tr
                        else f"+{waste:g}% wasted above 200% hard cap — swap extra Boots/Amulet speed for DPS/Armor."
                    ),
                )
            )
        elif val >= 160.0:
            findings.append(
                BreakpointFinding(
                    stat="Movement Speed",
                    value=val,
                    unit="%",
                    status="ok",
                    target_label="160–200% Target",
                    advice=(
                        "Hızlı farm ve kaçış için ideal hareket hızı."
                        if is_tr
                        else "Great speedfarm & boss-dodging Movement Speed."
                    ),
                )
            )
        else:
            gap = round(160.0 - val, 1)
            findings.append(
                BreakpointFinding(
                    stat="Movement Speed",
                    value=val,
                    unit="%",
                    status="low",
                    target_label="Target ≥160%",
                    advice=(
                        f"Hızlı farm için Bot/Kolye üzerinden +{gap:g}% Hareket Hızı ekle (sınır %200)."
                        if is_tr
                        else f"Grab +{gap:g}% Movement Speed on Boots/Amulet/Temper (caps at 200%) for faster clears."
                    ),
                )
            )

    # 5. Maximum Life vs Torment Safe Threshold
    if snapshot.maximum_life is not None:
        val = float(snapshot.maximum_life)
        min_life = TORMENT_MIN_LIFE[tier]
        tier_lbl = f"T{tier}" if tier > 0 else "Pre-T"
        if val < min_life:
            gap = int(min_life - val)
            findings.append(
                BreakpointFinding(
                    stat="Maximum Life",
                    value=val,
                    unit="",
                    status="low",
                    target_label=f"{tier_lbl} Safe ≥{min_life:,}",
                    advice=(
                        f"{tier_lbl} için {gap:,} can eksik (tek yeme riski)! Zırhlara Ruby tak, Paragon %Life düğümlerini al."
                        if is_tr
                        else f"Short by {gap:,} Life for {tier_lbl} (one-shot risk)! Socket Rubies in Armor & grab Max Life affixes."
                    ),
                )
            )
        else:
            findings.append(
                BreakpointFinding(
                    stat="Maximum Life",
                    value=val,
                    unit="",
                    status="ok",
                    target_label=f"{tier_lbl} Safe ≥{min_life:,}",
                    advice=(
                        f"{tier_lbl} hayatta kalma eşiğinin üzerinde."
                        if is_tr
                        else f"Above safe {tier_lbl} survival Life threshold."
                    ),
                )
            )

    return BreakpointReport(torment_tier=tier, findings=findings)
