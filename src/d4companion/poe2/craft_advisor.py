from __future__ import annotations

"""Path of Exile 2 Omen Recipe Advisor & Craft Probability / Cost Simulator.

Eliminates PoE 2's #1 crafting pain point ("No Scouring Orbs! Will I brick this base or
waste more Exalts/Omens than just buying on Trade?") using exact Prefix/Suffix analysis
and live `poe.ninja` Exalted/Divine prices from `Poe2EconomySnapshot`.
"""

import math
from dataclasses import dataclass
from typing import Literal

from d4companion.poe2.economy import Poe2EconomySnapshot, build_offline_baseline_snapshot
from d4companion.poe2.models import Poe2Item
from d4companion.poe2.schema import Poe2BuildProfile

CraftMethod = Literal[
    "exalt_slam",
    "omen_targeted_exalt",
    "greater_essence",
    "chaos_reroll",
    "omen_whittling",
    "vaal_corrupt",
]

# Approximate weighted PoE 2 mod group counts per side (prefixes, suffixes) by equipment slot
_SLOT_MOD_POOLS: dict[str, tuple[int, int]] = {
    "weapon": (13, 12),
    "quiver": (9, 10),
    "helmet": (10, 10),
    "body_armour": (10, 11),
    "gloves": (10, 11),
    "boots": (9, 10),
    "belt": (8, 9),
    "amulet": (12, 13),
    "ring": (11, 13),
    "shield": (10, 11),
    "focus": (11, 11),
    "sceptre": (10, 10),
    "jewel": (14, 14),
}

_MOD_KEY_TO_GREATER_ESSENCE: dict[str, str] = {
    "maximum_life": "Greater Essence of the Body",
    "maximum_mana": "Greater Essence of the Mind",
    "maximum_energy_shield": "Greater Essence of Enhancement",
    "evasion": "Greater Essence of Enhancement",
    "armour": "Greater Essence of Enhancement",
    "lightning_damage": "Greater Essence of Electricity",
    "cold_damage": "Greater Essence of Ice",
    "fire_damage": "Greater Essence of Flames",
    "physical_damage": "Greater Essence of Abrasion",
    "attack_speed": "Greater Essence of Haste",
    "cast_speed": "Greater Essence of Haste",
    "movement_speed": "Greater Essence of Haste",
    "spell_damage": "Greater Essence of Sorcery",
    "critical_hit_chance": "Greater Essence of Battle",
    "critical_damage_bonus": "Greater Essence of Battle",
    "chaos_resistance": "Greater Essence of Ruin",
    "all_attributes": "Greater Essence of the Infinite",
    "strength": "Greater Essence of the Infinite",
    "dexterity": "Greater Essence of the Infinite",
    "intelligence": "Greater Essence of the Infinite",
}


@dataclass(frozen=True)
class Poe2OmenRecipe:
    title: str
    omen_name: str
    action: str
    est_cost_exalted: float
    est_cost_divine: float
    brick_risk: str  # ZERO | LOW | MEDIUM | HIGH
    reason: str
    warning: str = ""


@dataclass(frozen=True)
class Poe2CraftSimResult:
    slot: str
    method: CraftMethod
    hit_chance_pct: float
    expected_attempts: float
    attempts_90pct: int
    cost_per_attempt_ex: float
    expected_cost_ex: float
    expected_cost_div: float
    brick_risk: str  # ZERO | LOW | MEDIUM | HIGH | EXTREME
    worth_crafting: bool
    verdict_en: str
    verdict_tr: str
    breakdown_en: str
    breakdown_tr: str

    def verdict(self, lang: str = "en") -> str:
        return self.verdict_tr if lang == "tr" else self.verdict_en

    def breakdown(self, lang: str = "en") -> str:
        return self.breakdown_tr if lang == "tr" else self.breakdown_en


def _price_ex(econ: Poe2EconomySnapshot, item_name: str, fallback: float) -> float:
    ent = econ.lookup(item_name)
    if ent is not None and ent.exalted_value > 0:
        return ent.exalted_value
    return fallback


def advise_poe2_omen_craft(
    item: Poe2Item,
    *,
    build: Poe2BuildProfile | None = None,
    economy: Poe2EconomySnapshot | None = None,
    lang: str = "en",
) -> Poe2OmenRecipe | None:
    """Return a targeted PoE 2 Omen / Greater Essence crafting recipe with live Exalted/Divine cost."""
    if item.rarity not in ("magic", "rare") or item.is_waystone or item.slot in ("unknown", "currency", "gem", "flask", "charm"):
        return None
    tr_mode = lang == "tr"
    econ = economy or build_offline_baseline_snapshot()

    if item.is_corrupted:
        return Poe2OmenRecipe(
            title="Corrupted (Craft Kilitli)" if tr_mode else "Corrupted (Crafting Locked)",
            omen_name="",
            action="STOP",
            est_cost_exalted=0.0,
            est_cost_divine=0.0,
            brick_risk="ZERO",
            reason=(
                "Bu eşya Corrupted — artık Exalt/Chaos/Omen uygulanamaz; sadece mevcut haliyle kullan veya sat."
                if tr_mode
                else "Item is Corrupted — currency & Omens are permanently locked; use as-is or trade."
            ),
        )

    slot_target = build.slots.get(item.slot) if (build and build.slots) else None
    present_keys = {m.canonical_key for m in item.all_combat_mods}
    missing_prefix_keys: list[str] = []
    missing_suffix_keys: list[str] = []
    matched_core = 0
    if slot_target is not None:
        for mp in slot_target.mods:
            if mp.key in present_keys:
                if mp.priority in ("core", "high"):
                    matched_core += 1
            elif mp.priority in ("core", "high"):
                if mp.affix_kind == "prefix":
                    missing_prefix_keys.append(mp.key)
                elif mp.affix_kind == "suffix":
                    missing_suffix_keys.append(mp.key)

    ex_cost = _price_ex(econ, "Exalted Orb", 1.0)
    chaos_cost = _price_ex(econ, "Chaos Orb", 2.5)

    # 1. Magic base with at least 1 strong build mod -> Greater Essence deterministic Regal!
    if item.rarity == "magic" and matched_core >= 1:
        want_key = (missing_prefix_keys + missing_suffix_keys)[0] if (missing_prefix_keys or missing_suffix_keys) else ""
        ess_name = _MOD_KEY_TO_GREATER_ESSENCE.get(want_key, "Greater Essence")
        ess_ex = _price_ex(econ, ess_name, 8.0)
        return Poe2OmenRecipe(
            title=f"Deterministik Regal: {ess_name}" if tr_mode else f"Deterministic Regal: {ess_name}",
            omen_name=ess_name,
            action="ESSENCE",
            est_cost_exalted=round(ess_ex, 1),
            est_cost_divine=econ.exalted_to_divine(ess_ex),
            brick_risk="ZERO",
            reason=(
                f"Sıradan Regal rastgele çöp mod atabilir; {ess_name} doğrudan istediğin hedef modu garanti ederek Rare'a yükseltir."
                if tr_mode
                else f"A plain Regal risks a dead mod; {ess_name} upgrades to Rare while guaranteeing your missing target mod tag."
            ),
        )

    if item.rarity != "rare":
        return None

    open_p = item.open_prefixes
    open_s = item.open_suffixes
    ilvl = item.item_level or 0

    # 2. Both sides have open slots — recommend Dextral/Sinistral Exaltation Omen when one side is clearly needed
    if open_p is not None and open_s is not None:
        if open_p == 0 and open_s > 0:
            return Poe2OmenRecipe(
                title="Düz Exalt (Omen Harcama — %100 Suffix!)" if tr_mode else "Plain Exalt (Skip Omen — 100% Suffix!)",
                omen_name="Exalted Orb",
                action="EXALT",
                est_cost_exalted=round(ex_cost, 2),
                est_cost_divine=econ.exalted_to_divine(ex_cost),
                brick_risk="LOW",
                reason=(
                    f"Prefix yuvaların zaten dolu (3/3) ve {open_s} açık Suffix var! "
                    "Omen of Dextral Exaltation'a boşuna para verme; düz Exalted Orb zaten %100 Suffix atar."
                    if tr_mode
                    else f"Prefixes are already full (3/3) with {open_s} open Suffix(es)! "
                    "Do NOT waste an Omen of Dextral Exaltation — a plain Exalted Orb is already 100% guaranteed to roll a Suffix."
                ),
            )
        if open_s == 0 and open_p > 0:
            return Poe2OmenRecipe(
                title="Düz Exalt (Omen Harcama — %100 Prefix!)" if tr_mode else "Plain Exalt (Skip Omen — 100% Prefix!)",
                omen_name="Exalted Orb",
                action="EXALT",
                est_cost_exalted=round(ex_cost, 2),
                est_cost_divine=econ.exalted_to_divine(ex_cost),
                brick_risk="LOW",
                reason=(
                    f"Suffix yuvaların zaten dolu (3/3) ve {open_p} açık Prefix var! "
                    "Omen of Sinistral Exaltation harcamana gerek yok; düz Exalted Orb zaten %100 Prefix atar."
                    if tr_mode
                    else f"Suffixes are already full (3/3) with {open_p} open Prefix(es)! "
                    "Skip Omen of Sinistral Exaltation — a plain Exalted Orb is already 100% guaranteed to roll a Prefix."
                ),
            )
        if open_p > 0 and open_s > 0:
            if missing_prefix_keys and not missing_suffix_keys:
                omen = "Omen of Sinistral Exaltation"
                tot = _price_ex(econ, omen, 12.0) + ex_cost
                return Poe2OmenRecipe(
                    title=f"{omen} + Exalted Orb",
                    omen_name=omen,
                    action="OMEN",
                    est_cost_exalted=round(tot, 1),
                    est_cost_divine=econ.exalted_to_divine(tot),
                    brick_risk="LOW",
                    reason=(
                        "Eksik ana modların Prefix tarafında — Sinistral Exaltation ile bir sonraki Exalt %100 Prefix'e zorlanır."
                        if tr_mode
                        else "Your missing core mods are Prefixes — Sinistral Exaltation forces the next Exalt strictly onto a Prefix slot."
                    ),
                )
            if missing_suffix_keys and not missing_prefix_keys:
                omen = "Omen of Dextral Exaltation"
                tot = _price_ex(econ, omen, 12.0) + ex_cost
                return Poe2OmenRecipe(
                    title=f"{omen} + Exalted Orb",
                    omen_name=omen,
                    action="OMEN",
                    est_cost_exalted=round(tot, 1),
                    est_cost_divine=econ.exalted_to_divine(tot),
                    brick_risk="LOW",
                    reason=(
                        "Eksik ana modların Suffix tarafında — Dextral Exaltation ile bir sonraki Exalt %100 Suffix'e zorlanır."
                        if tr_mode
                        else "Your missing core mods are Suffixes — Dextral Exaltation forces the next Exalt strictly onto a Suffix slot."
                    ),
                )
            if (open_p + open_s) >= 2 and matched_core >= 2:
                omen = "Omen of Greater Exaltation"
                tot = _price_ex(econ, omen, 8.0) + ex_cost
                return Poe2OmenRecipe(
                    title=f"{omen} + Exalted Orb (+2 Mod)",
                    omen_name=omen,
                    action="OMEN",
                    est_cost_exalted=round(tot, 1),
                    est_cost_divine=econ.exalted_to_divine(tot),
                    brick_risk="LOW",
                    reason=(
                        "Tek Exalt ile 2 mod birden ekler (2 açık yuva var); iyi tabanları hızlı tamamlamak için idealdir."
                        if tr_mode
                        else "Adds 2 modifiers from a single Exalted Orb (2+ open slots) — efficient finish on strong bases."
                    ),
                )

    # 3. Full or nearly-full endgame item (iLvl 78+) with 3+ core mods -> Omen of Whittling check!
    if ilvl >= 78 and matched_core >= 3 and (open_p == 0 and open_s == 0):
        omen = "Omen of Whittling"
        tot = _price_ex(econ, omen, 450.0) + chaos_cost
        div_c = econ.exalted_to_divine(tot)
        return Poe2OmenRecipe(
            title=f"{omen} + Chaos Orb (Endgame Kurtarma)" if tr_mode else f"{omen} + Chaos Orb (Endgame Rescue)",
            omen_name=omen,
            action="OMEN",
            est_cost_exalted=round(tot, 1),
            est_cost_divine=div_c,
            brick_risk="MEDIUM",
            reason=(
                f"Eşya 6/6 dolu ama {matched_core} güçlü modun var. Omen of Whittling yalnızca EN DÜŞÜK iLvl'li çöp modu Chaos ile değiştirir."
                if tr_mode
                else f"Item is 6/6 full with {matched_core} strong build mods. Omen of Whittling forces Chaos Orb to remove ONLY the lowest-iLvl dead mod."
            ),
            warning=(
                f"Maliyet ≈ {div_c:.1f} Div ({tot:,.0f} Ex)! Önce F7 ile Trade'e bak; bu fiyata daha iyisi satılıyorsa craft yapma."
                if tr_mode
                else f"Cost ≈ {div_c:.1f} Div ({tot:,.0f} Ex)! Press F7 first — if a better item costs less on Trade, buy instead."
            ),
        )

    return None


def simulate_poe2_craft(
    *,
    slot: str = "weapon",
    method: CraftMethod = "exalt_slam",
    desired_mod_count: int = 2,
    open_slots: int = 2,
    item_level: int = 80,
    economy: Poe2EconomySnapshot | None = None,
    max_trade_budget_div: float = 0.0,
) -> Poe2CraftSimResult:
    """Compute PoE 2 craft hit probability, expected attempts, live Ex/Div cost & brick risk."""
    econ = economy or build_offline_baseline_snapshot()
    pref_pool, suff_pool = _SLOT_MOD_POOLS.get(slot.lower(), (10, 10))
    total_pool = max(4, pref_pool + suff_pool)
    side_pool = max(3, (pref_pool + suff_pool) // 2)
    hits = max(1, min(side_pool - 1, int(desired_mod_count)))
    slots_open = max(1, min(4, int(open_slots)))
    # High iLvl unlocks top tiers but slightly enlarges mod pool
    ilvl_factor = 1.0 if item_level >= 78 else 0.90

    ex_p = _price_ex(econ, "Exalted Orb", 1.0)
    chaos_p = _price_ex(econ, "Chaos Orb", 2.5)
    vaal_p = _price_ex(econ, "Vaal Orb", 1.2)
    dex_omen_p = _price_ex(econ, "Omen of Dextral Exaltation", 12.0)
    whittle_p = _price_ex(econ, "Omen of Whittling", 450.0)
    ess_p = _price_ex(econ, "Greater Essence of Electricity", 8.0)

    if method == "greater_essence":
        # Deterministic target tag on Magic -> Rare upgrade (tier variance still applies)
        p_hit = min(0.95, 0.72 if item_level >= 75 else 0.80)
        cost_attempt = ess_p
        brick_risk = "ZERO"
        m_en = "Greater Essence guarantees the exact target mod family on Magic -> Rare upgrade."
        m_tr = "Greater Essence, Magic -> Rare geçişinde hedef mod ailesini garanti eder (brick riski SIFIR)."
    elif method == "omen_targeted_exalt":
        # Restricts roll to ONLY Prefixes or ONLY Suffixes
        p_single = min(0.85, (hits / max(3.0, side_pool * ilvl_factor)))
        p_hit = 1.0 - ((1.0 - p_single) ** min(2, slots_open))
        cost_attempt = dex_omen_p + ex_p
        brick_risk = "LOW"
        m_en = f"Targeted Omen restricts the Exalt to 1 side (~{side_pool} mod groups), roughly doubling odds vs raw Exalt."
        m_tr = f"Hedefli Exalt Omen'i havuzu tek tarafa (~{side_pool} mod) indirerek düz Exalt'a göre şansı ~2 katına çıkarır."
    elif method == "exalt_slam":
        p_single = min(0.80, (hits / max(5.0, total_pool * ilvl_factor)))
        p_hit = 1.0 - ((1.0 - p_single) ** slots_open)
        cost_attempt = ex_p * slots_open
        brick_risk = "LOW"
        m_en = f"Slamming {slots_open} raw Exalt(s) against ~{total_pool} combined Prefix+Suffix mod groups."
        m_tr = f"Toplam ~{total_pool} Prefix+Suffix mod havuzuna {slots_open} düz Exalted Orb basılır."
    elif method == "chaos_reroll":
        # PoE 2 Chaos removes 1 random mod (can delete your good mods!) and adds 1 random mod
        p_keep_good = 0.55 if slots_open <= 2 else 0.70
        p_add_hit = min(0.70, hits / max(5.0, total_pool * ilvl_factor))
        p_hit = max(0.02, p_keep_good * p_add_hit)
        cost_attempt = chaos_p
        brick_risk = "HIGH"
        m_en = "WARNING: PoE 2 Chaos Orb deletes 1 RANDOM mod (including your T1 mods!) before adding 1 new mod."
        m_tr = "DİKKAT: PoE 2'de Chaos Orb rastgele 1 modu (T1 modun dahil!) silip 1 yeni mod ekler — brick riski yüksektir."
    elif method == "omen_whittling":
        p_hit = min(0.75, hits / max(4.0, side_pool * ilvl_factor))
        cost_attempt = whittle_p + chaos_p
        brick_risk = "LOW"
        m_en = "Omen of Whittling forces Chaos Orb to delete ONLY the lowest-iLvl mod — ultra safe, expensive endgame craft."
        m_tr = "Omen of Whittling yalnızca EN DÜŞÜK iLvl'li çöp modu siler — güvenli ama pahalı endgame craft yöntemidir."
    else:  # vaal_corrupt
        # PoE 2 Vaal Orb: ~25% extra socket/implicit upgrade, ~25% nothing, ~25% value tweak, ~25% reroll/brick
        p_hit = 0.25
        cost_attempt = vaal_p
        brick_risk = "EXTREME"
        m_en = "Vaal Orb (~25% extra socket/enchant jackpot, ~25% no change, ~25% stat swing, ~25% reroll/brick). Permanently locks item!"
        m_tr = "Vaal Orb (~%25 ekstra soket/enchant ikramiye, ~%25 değişim yok, ~%25 stat oynama, ~%25 brick). Eşyayı kalıcı kilitler!"

    p_hit = max(0.01, min(0.99, p_hit))
    exp_att = round(1.0 / p_hit, 2)
    att_90 = max(1, int(math.ceil(math.log(0.10) / math.log(1.0 - p_hit)))) if p_hit < 0.99 else 1
    exp_ex = round(exp_att * cost_attempt, 1)
    exp_div = econ.exalted_to_divine(exp_ex)

    worth = True
    if max_trade_budget_div > 0 and exp_div > max_trade_budget_div:
        worth = False
    elif method == "omen_whittling" and exp_div >= 12.0:
        worth = False
    elif method == "chaos_reroll" and exp_att >= 12.0:
        worth = False

    if worth:
        v_en = f"CRAFT VIABLE — ~{p_hit * 100:.1f}% hit (~{exp_ex:,.1f} Ex / {exp_div:.2f} Div expected)"
        v_tr = f"CRAFT MANTIKLI — ~%{p_hit * 100:.1f} şans (beklenen ~{exp_ex:,.1f} Ex / {exp_div:.2f} Div)"
    else:
        v_en = f"BUY ON TRADE INSTEAD — expected ~{exp_div:.2f} Div ({exp_ex:,.0f} Ex) with {brick_risk} brick risk"
        v_tr = f"TRADE'DEN SATIN AL — beklenen ~{exp_div:.2f} Div ({exp_ex:,.0f} Ex), {brick_risk} brick riski!"

    b_en = (
        f"{m_en} | Per attempt: {cost_attempt:,.1f} Ex • Expected: {exp_att:.1f} tries "
        f"(90% confidence: {att_90} tries) • Brick Risk: {brick_risk}."
    )
    b_tr = (
        f"{m_tr} | Deneme başı: {cost_attempt:,.1f} Ex • Ortalama: {exp_att:.1f} deneme "
        f"(%90 güven: {att_90} deneme) • Brick Riski: {brick_risk}."
    )
    return Poe2CraftSimResult(
        slot=slot,
        method=method,
        hit_chance_pct=round(p_hit * 100.0, 1),
        expected_attempts=exp_att,
        attempts_90pct=att_90,
        cost_per_attempt_ex=round(cost_attempt, 2),
        expected_cost_ex=exp_ex,
        expected_cost_div=exp_div,
        brick_risk=brick_risk,
        worth_crafting=worth,
        verdict_en=v_en,
        verdict_tr=v_tr,
        breakdown_en=b_en,
        breakdown_tr=b_tr,
    )
