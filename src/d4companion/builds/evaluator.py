from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from rapidfuzz import fuzz

from d4companion.data import (
    DlcConfig,
    adapt_drop_source_for_dlc,
    explain_runeword,
    lookup_aspect_source,
    lookup_dlc_unique,
    lookup_slot_farm_tip,
    lookup_unique_source,
    resolve_socket_recommendations,
)
from d4companion.i18n import rarity_label, slot_label
from d4companion.models import Affix, Item
from d4companion.parsing.affix_catalog import AFFIX_CATALOG
from d4companion.state.codex_tracker import CodexTracker, CodexUpgradeInfo

from .alt_matcher import AltBuildMatch, find_alt_build_matches
from .schema import AffixPriority, AspectTarget, BuildProfile, SlotRules, UniqueTarget
from .sigil_and_horadric import evaluate_nightmare_sigil, horadric_guard_notes, is_nightmare_sigil
from .trade_advisor import TradeAlert, evaluate_trade_value

Verdict = Literal["KEEP", "ENCHANT", "ASPECT", "SALVAGE", "IGNORE", "UNKNOWN"]
UpgradeStatus = Literal["UPGRADE", "SIDEGRADE", "DOWNGRADE"]

_RARITY_RANK = {
    "common": 1,
    "magic": 2,
    "rare": 3,
    "legendary": 4,
    "unique": 5,
    "mythic": 6,
}

_PRIORITY_ORDER = {"core": 0, "high": 1, "useful": 2}
_PRIORITY_WEIGHT = {"core": 3.0, "high": 2.0, "useful": 1.0}
_CANONICAL_DISPLAY = {a.key: a.display for a in AFFIX_CATALOG}

_SOCKETABLE_SLOTS = {
    "helm",
    "chest",
    "pants",
    "amulet",
    "ring",
    "one_handed_weapon",
    "two_handed_weapon",
    "offhand",
}


@dataclass
class AffixFinding:
    canonical_name: str
    display_name: str
    value: float | None
    is_percent: bool
    is_multiplicative: bool
    is_greater_affix: bool
    status: Literal["matched", "unwanted"]
    priority: str | None = None
    meets_min_value: bool | None = None
    reason: str = ""


@dataclass
class SlotRecommendation:
    slot: str
    target_uniques: list[dict[str, str]] = field(default_factory=list)  # [{name, source}]
    target_aspects: list[dict[str, str]] = field(default_factory=list)  # [{name, source}]
    top_affixes: list[str] = field(default_factory=list)
    recommended_tempers: list[str] = field(default_factory=list)
    recommended_gems: list[str] = field(default_factory=list)
    masterwork_targets: list[str] = field(default_factory=list)
    farm_tip: str = ""
    notes: str | None = None
    dlc_note: str | None = None


@dataclass
class CraftingStep:
    step: int
    action: Literal["TEMPER", "ENCHANT", "IMPRINT", "SOCKET", "MASTERWORK"]
    detail: str


@dataclass
class UpgradeComparison:
    status: UpgradeStatus
    summary: str
    equipped_name: str
    equipped_scanned_at: str | None = None
    deltas: list[str] = field(default_factory=list)


@dataclass
class EvaluationResult:
    verdict: Verdict
    headline: str
    build_id: str
    build_name: str
    item_name: str
    slot: str
    rarity: str
    stage: str | None = None
    matched_affixes: list[AffixFinding] = field(default_factory=list)
    unwanted_affixes: list[AffixFinding] = field(default_factory=list)
    missing_affixes: list[str] = field(default_factory=list)
    reroll_suggestion: str | None = None
    unique_match: str | None = None
    aspect_match: str | None = None
    reasons: list[str] = field(default_factory=list)
    slot_recommendation: SlotRecommendation | None = None
    crafting_plan: list[CraftingStep] = field(default_factory=list)
    upgrade_comparison: UpgradeComparison | None = None
    trade_alert: TradeAlert | None = None
    codex_upgrade: CodexUpgradeInfo | None = None
    alt_build_matches: list[AltBuildMatch] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def format_summary(self) -> str:
        stage_suffix = f" [{self.stage}]" if self.stage else ""
        lines = [
            f"[{self.verdict}] {self.item_name} ({self.rarity.title()} / {self.slot})",
            f"Build: {self.build_name}{stage_suffix}",
            f"Summary: {self.headline}",
        ]
        if self.upgrade_comparison is not None:
            when = f" ({self.upgrade_comparison.equipped_scanned_at})" if self.upgrade_comparison.equipped_scanned_at else ""
            lines.append(
                f"  vs Equipped '{self.upgrade_comparison.equipped_name}'{when}: "
                f"{self.upgrade_comparison.status} — {self.upgrade_comparison.summary}"
            )
            for d in self.upgrade_comparison.deltas:
                lines.append(f"    * {d}")
        if self.unique_match:
            lines.append(f"  * Target Unique: {self.unique_match}")
        if self.aspect_match:
            lines.append(f"  * Target Aspect: {self.aspect_match}")
        if self.trade_alert is not None:
            lines.append(f"  $ [{self.trade_alert.headline}] {self.trade_alert.reason}")
        if self.codex_upgrade is not None and self.codex_upgrade.is_upgrade:
            lines.append(f"  ^ {self.codex_upgrade.format_message()}")
        for am in self.alt_build_matches:
            lines.append(f"  ★ Alt/Meta Match: {am.build_name} ({am.class_name}) [{am.verdict}] — {am.reason}")
        for m in self.matched_affixes:
            ga = " [GA]" if m.is_greater_affix else ""
            val = _fmt_value(m.value, m.is_percent, m.is_multiplicative)
            lines.append(f"  + {val}{m.display_name}{ga} ({m.priority})")
        for u in self.unwanted_affixes:
            val = _fmt_value(u.value, u.is_percent, u.is_multiplicative)
            lines.append(f"  - {val}{u.display_name} (not prioritized)")
        if self.reroll_suggestion:
            lines.append(f"  -> {self.reroll_suggestion}")
        if self.missing_affixes:
            lines.append(f"  Missing desired: {', '.join(self.missing_affixes[:3])}")
        if self.crafting_plan:
            lines.append("  Crafting Coach (safe order):")
            for step in self.crafting_plan:
                lines.append(f"    {step.step}. [{step.action}] {step.detail}")
        if self.slot_recommendation is not None:
            rec = self.slot_recommendation
            lines.append(f"  Build Target ({rec.slot}): {', '.join(rec.top_affixes)}")
            for u in rec.target_uniques:
                lines.append(f"    Target Unique: {u['name']} -> Drops: {u['source']}")
            for a in rec.target_aspects:
                lines.append(f"    Target Aspect: {a['name']} -> Source: {a['source']}")
            if rec.recommended_tempers:
                lines.append(f"    Tempers: {', '.join(rec.recommended_tempers)}")
            if rec.recommended_gems:
                lines.append(f"    Gems/Runes: {', '.join(rec.recommended_gems)}")
            if rec.dlc_note:
                lines.append(f"    Note: {rec.dlc_note}")
        for r in self.reasons:
            lines.append(f"  Note: {r}")
        return "\n".join(lines)


def _fmt_value(value: float | None, is_percent: bool, is_mult: bool) -> str:
    if value is None:
        return ""
    num = f"{value:g}"
    prefix = "x" if is_mult else ("+" if value >= 0 else "")
    suffix = "%" if is_percent else ""
    return f"{prefix}{num}{suffix} "


def _display_for_priority(ap: AffixPriority) -> str:
    if ap.display_name:
        return ap.display_name
    return _CANONICAL_DISPLAY.get(ap.key, ap.key.replace("_", " ").title())


def _build_slot_recommendation(
    rules: SlotRules,
    class_name: str = "",
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
) -> SlotRecommendation:
    eff_dlc = dlc_config if dlc_config is not None else DlcConfig()
    sorted_aff = sorted(rules.affixes, key=lambda ap: _PRIORITY_ORDER.get(ap.priority, 9))
    top_affixes = [_display_for_priority(ap) for ap in sorted_aff[:4]]
    dlc_notes: list[str] = []

    target_uniques: list[dict[str, str]] = []
    for u in rules.preferred_uniques:
        raw_src = lookup_unique_source(u.name, u.source)
        src = adapt_drop_source_for_dlc(raw_src, eff_dlc, lang=lang)
        u_adv = lookup_dlc_unique(u.name, eff_dlc, lang=lang)
        if u_adv is not None and not u_adv.is_owned:
            if lang == "tr":
                src = f"[DLC Gerekli: {u_adv.dlc.upper()}] DLC'siz Alternatif: {u_adv.alternative}"
                dlc_notes.append(f"'{u.name}' DLC gerektirir -> Alternatif: {u_adv.alternative}")
            else:
                src = f"[Requires DLC] Base-Game Alternative: {u_adv.alternative}"
                dlc_notes.append(f"'{u.name}' requires DLC -> Base-Game alt: {u_adv.alternative}")
        target_uniques.append({"name": u.name, "source": src})

    target_aspects = [
        {
            "name": a.name,
            "source": adapt_drop_source_for_dlc(lookup_aspect_source(a.name, a.source), eff_dlc, lang=lang),
        }
        for a in rules.preferred_aspects
    ]
    resolved_gems, gem_dlc_note = resolve_socket_recommendations(
        rules.recommended_gems,
        slot=rules.slot,
        class_name=class_name,
        owns_dlc=eff_dlc.vessel_of_hatred,
    )
    if gem_dlc_note:
        if lang == "tr":
            dlc_notes.append(
                f"DLC'siz Mod: Vessel of Hatred Rune yerine Temel Oyun Gem'i ({', '.join(resolved_gems)}) önerildi."
            )
        else:
            dlc_notes.append(gem_dlc_note)
    elif eff_dlc.vessel_of_hatred and rules.recommended_gems:
        rw_expl = explain_runeword(rules.recommended_gems, lang=lang)
        if rw_expl:
            dlc_notes.append(f"Runeword: {rw_expl}")

    return SlotRecommendation(
        slot=rules.slot,
        target_uniques=target_uniques,
        target_aspects=target_aspects,
        top_affixes=top_affixes,
        recommended_tempers=list(rules.recommended_tempers),
        recommended_gems=resolved_gems,
        masterwork_targets=list(rules.masterwork_targets),
        farm_tip=lookup_slot_farm_tip(rules.slot),
        notes=rules.notes,
        dlc_note=" | ".join(dlc_notes) if dlc_notes else None,
    )


def _build_crafting_plan(
    item: Item,
    rules: SlotRules,
    verdict: Verdict,
    reroll_suggestion: str | None,
    aspect_hit: AspectTarget | None,
    class_name: str = "",
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
) -> list[CraftingStep]:
    """Produce a safe, beginner-proof Diablo IV crafting order naming exact Town NPC + Shop Tab + Material."""
    if verdict not in ("KEEP", "ENCHANT"):
        return []

    eff_dlc = dlc_config if dlc_config is not None else DlcConfig()
    steps: list[CraftingStep] = []
    is_unique = item.rarity in ("unique", "mythic")

    # 1. Temper FIRST (non-uniques only) — never waste gold Enchanting an item before knowing its Tempers hit!
    if not is_unique and rules.recommended_tempers:
        has_unused_tempers = (
            item.tempers_current is None
            or item.tempers_max is None
            or item.tempers_current == item.tempers_max
        )
        if has_unused_tempers:
            tempers_str = ", ".join(rules.recommended_tempers)
            detail = (
                f"ÖNCE Demirci (Blacksmith → Tempering) sekmesine git: {tempers_str} bas "
                "(Tempering Manual gerekir — Enchant için altın harcamadan önce mutlaka Temper tuttur)."
                if lang == "tr"
                else f"Go to Blacksmith -> Tempering tab FIRST: roll {tempers_str} "
                "(uses Tempering Manuals — always Temper before spending gold on Enchanting)."
            )
            steps.append(CraftingStep(step=len(steps) + 1, action="TEMPER", detail=detail))

    # 2. Enchant unwanted affix at Occultist
    if not is_unique and reroll_suggestion:
        detail = (
            f"Büyücü (Occultist → Enchant Item) sekmesine git: {reroll_suggestion} "
            "(Altın + Forgotten Souls / Veiled Crystals kullanır)."
            if lang == "tr"
            else f"Go to Occultist -> Enchant Item tab: {reroll_suggestion} "
            "(uses Gold + Forgotten Souls / Veiled Crystals)."
        )
        steps.append(CraftingStep(step=len(steps) + 1, action="ENCHANT", detail=detail))

    # 3. Imprint build's preferred Legendary Aspect if not already present
    if not is_unique and rules.preferred_aspects and aspect_hit is None:
        first_asp = rules.preferred_aspects[0]
        src = adapt_drop_source_for_dlc(
            lookup_aspect_source(first_asp.name, first_asp.source), eff_dlc, lang=lang
        )
        detail = (
            f"Büyücü (Occultist → Imprint Aspect) sekmesine git: Codex'ten '{first_asp.name}' bas (Kaynak: {src})."
            if lang == "tr"
            else f"Go to Occultist -> Imprint Aspect tab: imprint '{first_asp.name}' from Codex (Source: {src})."
        )
        steps.append(CraftingStep(step=len(steps) + 1, action="IMPRINT", detail=detail))

    # 4. Add sockets & insert recommended Gems/Runes (respecting Base-Game vs DLC toggle)
    if item.slot in _SOCKETABLE_SLOTS and rules.recommended_gems and len(item.sockets) == 0:
        resolved_gems, _ = resolve_socket_recommendations(
            rules.recommended_gems,
            slot=item.slot,
            class_name=class_name,
            owns_dlc=eff_dlc.vessel_of_hatred,
        )
        gems_str = ", ".join(resolved_gems)
        detail = (
            f"Kuyumcu (Jeweler → Add Sockets) sekmesine git (Scattered Prism gerekir), sonra sokete {gems_str} tak."
            if lang == "tr"
            else f"Go to Jeweler -> Add Sockets tab (needs Scattered Prism), then insert {gems_str}."
        )
        steps.append(CraftingStep(step=len(steps) + 1, action="SOCKET", detail=detail))

    # 5. Masterwork / Quality upgrades last
    if rules.masterwork_targets and (item.quality is None or item.quality < 25):
        mw_str = ", ".join(rules.masterwork_targets)
        detail = (
            f"Demirci (Blacksmith → Masterworking) sekmesine git (Pit / Nightmare Dungeons'tan Obducite gerekir) — "
            f"crit hedefi: {mw_str}."
            if lang == "tr"
            else f"Go to Blacksmith -> Masterworking tab (uses Obducite from Pit/Nightmare Dungeons) — "
            f"aim crits on {mw_str}."
        )
        steps.append(CraftingStep(step=len(steps) + 1, action="MASTERWORK", detail=detail))

    return steps


def _match_unique(item: Item, targets: list[UniqueTarget]) -> UniqueTarget | None:
    if item.rarity not in ("unique", "mythic"):
        return None
    name_up = item.name.upper()
    best: tuple[float, UniqueTarget] | None = None
    for t in targets:
        score = fuzz.WRatio(name_up, t.name.upper())
        if score >= 85.0 and (best is None or score > best[0]):
            best = (score, t)
    return best[1] if best else None


def _match_aspect(item: Item, targets: list[AspectTarget]) -> AspectTarget | None:
    if item.aspect is None or not item.aspect.text:
        return None
    text_low = item.aspect.text.lower()
    for t in targets:
        hits = 0
        for phrase in t.match_phrases:
            p_low = phrase.lower()
            if p_low in text_low or fuzz.partial_ratio(p_low, text_low) >= 85.0:
                hits += 1
        needed = len(t.match_phrases) if len(t.match_phrases) <= 2 else max(2, (len(t.match_phrases) * 2 + 2) // 3)
        if hits >= needed:
            return t
    return None


def _evaluate_affixes(
    affixes: list[Affix], rules: SlotRules
) -> tuple[list[AffixFinding], list[AffixFinding], list[str]]:
    wanted_by_key = {ap.key: ap for ap in rules.affixes}
    matched: list[AffixFinding] = []
    unwanted: list[AffixFinding] = []
    matched_keys: set[str] = set()

    for aff in affixes:
        spec = wanted_by_key.get(aff.canonical_name)
        if spec is not None:
            matched_keys.add(aff.canonical_name)
            meets_min: bool | None = None
            reason = f"Matches {spec.priority}-priority build affix"
            if spec.min_value is not None and aff.value is not None:
                meets_min = aff.value >= spec.min_value
                if not meets_min:
                    reason = (
                        f"Matches {spec.priority} affix, but roll ({aff.value:g}) "
                        f"is below target ({spec.min_value:g})"
                    )
            matched.append(
                AffixFinding(
                    canonical_name=aff.canonical_name,
                    display_name=aff.display_name,
                    value=aff.value,
                    is_percent=aff.is_percent,
                    is_multiplicative=aff.is_multiplicative,
                    is_greater_affix=aff.is_greater_affix,
                    status="matched",
                    priority=spec.priority,
                    meets_min_value=meets_min,
                    reason=reason,
                )
            )
        else:
            unwanted.append(
                AffixFinding(
                    canonical_name=aff.canonical_name,
                    display_name=aff.display_name,
                    value=aff.value,
                    is_percent=aff.is_percent,
                    is_multiplicative=aff.is_multiplicative,
                    is_greater_affix=aff.is_greater_affix,
                    status="unwanted",
                    reason="Not prioritized for this slot in active build",
                )
            )

    missing_specs = sorted(
        [ap for ap in rules.affixes if ap.key not in matched_keys],
        key=lambda ap: _PRIORITY_ORDER.get(ap.priority, 9),
    )
    missing_names = [_display_for_priority(ap) for ap in missing_specs]
    return matched, unwanted, missing_names


def _base_stat_value(item: Item, kind: str) -> float | None:
    for st in item.stats:
        if st.kind == kind and st.value is not None:
            return st.value
    return None


def _item_build_strength(item: Item, rules: SlotRules) -> tuple[float, int, int, bool]:
    """Transparent comparison tuple: (weighted_affix_score, matched_count, ga_matched, has_target_unique)."""
    matched, _, _ = _evaluate_affixes(item.affixes, rules)
    weight = sum(_PRIORITY_WEIGHT.get(m.priority or "useful", 1.0) + (1.5 if m.is_greater_affix else 0.0) for m in matched)
    ga_count = sum(1 for m in matched if m.is_greater_affix)
    unique_hit = _match_unique(item, rules.preferred_uniques) is not None
    if unique_hit:
        weight += 5.0
    return weight, len(matched), ga_count, unique_hit


def compare_items(
    candidate: Item,
    equipped: Item,
    build: BuildProfile,
    equipped_scanned_at: str | None = None,
    lang: str = "en",
) -> UpgradeComparison:
    """Compare a candidate item head-to-head against an equipped item for the same slot."""
    rules = build.get_slot_rules(candidate.slot)
    deltas: list[str] = []
    slbl = slot_label(candidate.slot, lang)

    if rules is None:
        return UpgradeComparison(
            status="SIDEGRADE",
            summary=(
                f"'{slbl}' slotu için karşılaştırma kuralı tanımlı değil."
                if lang == "tr"
                else f"No build rules for slot '{candidate.slot}' to compare."
            ),
            equipped_name=equipped.name,
            equipped_scanned_at=equipped_scanned_at,
        )

    c_w, c_n, c_ga, c_uniq = _item_build_strength(candidate, rules)
    e_w, e_n, e_ga, e_uniq = _item_build_strength(equipped, rules)

    if c_uniq and not e_uniq:
        deltas.append("Build'in hedef Unique eşyasını kazandırır" if lang == "tr" else "Gains target build Unique")
    elif e_uniq and not c_uniq:
        deltas.append("Üstündeki hedef Unique eşyasını kaybedersin" if lang == "tr" else "Loses target build Unique")

    if c_n != e_n:
        deltas.append(
            f"Uyan stat: {c_n} (üstündeki: {e_n}, {c_n - e_n:+d})"
            if lang == "tr"
            else f"Priority affixes: {c_n} vs {e_n} equipped ({c_n - e_n:+d})"
        )
    else:
        deltas.append(
            f"Aynı sayıda hedef stat ({c_n})"
            if lang == "tr"
            else f"Same priority affix count ({c_n})"
        )

    if c_ga != e_ga:
        deltas.append(
            f"Greater Affix (GA) uyumu: {c_ga} (üstündeki: {e_ga}, {c_ga - e_ga:+d})"
            if lang == "tr"
            else f"Greater Affix matches: {c_ga} vs {e_ga} ({c_ga - e_ga:+d})"
        )

    # Compare shared matched affix rolls directly (e.g. +141 vs +130 Strength)
    eq_by_key = {a.canonical_name: a for a in equipped.affixes if a.value is not None}
    wanted_keys = {ap.key for ap in rules.affixes}
    shared_val_delta = 0.0
    for aff in candidate.affixes:
        if aff.canonical_name in wanted_keys and aff.canonical_name in eq_by_key and aff.value is not None:
            eq_val = eq_by_key[aff.canonical_name].value or 0.0
            diff = aff.value - eq_val
            if abs(diff) >= 0.05:
                unit = "%" if aff.is_percent else ""
                deltas.append(f"{aff.display_name}: {diff:+.1f}{unit}".replace(".0", ""))
                shared_val_delta += diff / max(1.0, abs(eq_val))

    # Compare base DPS or Armor
    for kind, label in (("dps", "DPS"), ("armor", "Armor")):
        cv = _base_stat_value(candidate, kind)
        ev = _base_stat_value(equipped, kind)
        if cv is not None and ev is not None and abs(cv - ev) >= 1.0:
            deltas.append(f"{label}: {cv - ev:+.0f}")

    # Item Power delta (placed prominently right after affix count so upgrade badges show +IP immediately)
    ip_diff = 0
    if candidate.item_power is not None and equipped.item_power is not None and candidate.item_power != equipped.item_power:
        ip_diff = candidate.item_power - equipped.item_power
        insert_at = min(2, len(deltas))
        deltas.insert(insert_at, f"Item Power: {ip_diff:+d}")

    # Decide clear status (including significant Item Power tie-breaker during leveling)
    if c_w >= e_w + 0.75 or (abs(c_w - e_w) < 0.75 and (shared_val_delta > 0.08 or ip_diff >= 25)):
        status: UpgradeStatus = "UPGRADE"
        summary = (
            f"{build.name} için daha güçlü ({c_n} uyan stat, üstündeki: {e_n})"
            if lang == "tr"
            else f"Better for {build.name} ({c_n} matched affixes vs {e_n} equipped)"
        )
    elif e_w >= c_w + 0.75 or (abs(c_w - e_w) < 0.75 and (shared_val_delta < -0.08 or ip_diff <= -25)):
        status = "DOWNGRADE"
        summary = (
            f"Üstündeki '{equipped.name}' eşyasından daha zayıf ({c_n} uyan stat, üstündeki: {e_n})"
            if lang == "tr"
            else f"Weaker than equipped '{equipped.name}' ({c_n} matched affixes vs {e_n})"
        )
    else:
        status = "SIDEGRADE"
        summary = (
            f"Üstündeki '{equipped.name}' ile yakın güçte ({c_n} / {e_n} uyan stat)"
            if lang == "tr"
            else f"Similar build value to equipped '{equipped.name}' ({c_n} vs {e_n} matches)"
        )

    return UpgradeComparison(
        status=status,
        summary=summary,
        equipped_name=equipped.name,
        equipped_scanned_at=equipped_scanned_at,
        deltas=deltas[:4],
    )


def _evaluate_talisman_or_charm(
    item: Item,
    build: BuildProfile,
    eff_dlc: DlcConfig,
    lang: str,
) -> EvaluationResult:
    """Lord of Hatred Talisman / Seal / Charm evaluator + Horadric Cube coaching."""
    stage_name = build.stage_label
    if not eff_dlc.lord_of_hatred:
        msg = (
            "Talisman / Seal / Charm eşyaları Lord of Hatred DLC'sine aittir. DLC'siz alternatif: Pit'te Paragon Glyph'lerini 46+ yap ve Alchemist Tütsüleri kullan."
            if lang == "tr"
            else "Talisman / Seal / Charm items require Lord of Hatred DLC. Base-Game alt: level Paragon Glyphs to 46+ in The Pit + use Alchemist Incenses."
        )
        return EvaluationResult(
            verdict="IGNORE",
            headline="Lord of Hatred Talisman/Charm (DLC kapalı)" if lang == "tr" else "Lord of Hatred Talisman/Charm (DLC disabled)",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            reasons=[msg],
        )

    tal = build.talisman
    if tal is None:
        return EvaluationResult(
            verdict="UNKNOWN",
            headline=(
                "Aktif build Talisman/Charm hedefi içermiyor."
                if lang == "tr"
                else "Active build does not specify Talisman/Charm targets."
            ),
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            reasons=[
                "Horadric Cube: 3 fazladan aynı tür Charm'ı birleştirip üst seviye Charm'a dönüştürebilirsin."
                if lang == "tr"
                else "Horadric Cube tip: transmute 3 spare matching Charms into a higher-tier Charm."
            ],
        )

    name_up = item.name.upper()
    targets: list[str] = []
    if tal.seal:
        targets.append(tal.seal)
    targets.extend(tal.charms)
    targets.extend(tal.charm_sets)

    matched_target: str | None = None
    for t in targets:
        if fuzz.WRatio(name_up, t.upper()) >= 82.0 or t.upper() in name_up:
            matched_target = t
            break

    if matched_target:
        sets_hint = ", ".join(tal.charm_sets) if tal.charm_sets else "Charm Set"
        return EvaluationResult(
            verdict="KEEP",
            headline=(
                f"Hedef Lord of Hatred Talisman/Charm: '{matched_target}' ({sets_hint})"
                if lang == "tr"
                else f"Target Lord of Hatred Talisman/Charm: '{matched_target}' ({sets_hint})"
            ),
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            unique_match=matched_target,
            reasons=[
                f"Talisman içine yerleştirerek 2pc/3pc/4pc set bonusunu aç ({sets_hint})."
                if lang == "tr"
                else f"Slot into your Talisman to activate 2pc/3pc/4pc set bonuses ({sets_hint})."
            ],
        )

    return EvaluationResult(
        verdict="SALVAGE",
        headline=(
            f"Build dışı {item.slot.title()} — Horadric Cube (3->1 dönüşüm) için sakla veya parçala."
            if lang == "tr"
            else f"Off-build {item.slot.title()} — use in Horadric Cube (3-to-1 transmute) or salvage."
        ),
        build_id=build.id,
        build_name=build.name,
        item_name=item.name,
        slot=item.slot,
        rarity=item.rarity,
        stage=stage_name,
        reasons=[
            f"Target Seal: {tal.seal or 'Any'} | Target Charms/Sets: {', '.join((tal.charm_sets or tal.charms)[:3])}"
        ],
    )


def evaluate_item(
    item: Item,
    build: BuildProfile,
    equipped_item: Item | None = None,
    equipped_scanned_at: str | None = None,
    duplicate_resist_notes: list[str] | None = None,
    owns_dlc: bool = False,
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
    codex_tracker: CodexTracker | None = None,
    other_builds: list[BuildProfile] | None = None,
) -> EvaluationResult:
    """Evaluate a parsed Diablo IV Item against a BuildProfile with transparent reasoning."""
    eff_dlc = dlc_config if dlc_config is not None else DlcConfig.from_bool(owns_dlc)
    res = _evaluate_item_core(
        item=item,
        build=build,
        equipped_item=equipped_item,
        equipped_scanned_at=equipped_scanned_at,
        duplicate_resist_notes=duplicate_resist_notes,
        owns_dlc=owns_dlc,
        dlc_config=eff_dlc,
        lang=lang,
    )
    # Season 16 / Lord of Hatred Horadric Cube & Talisman trap warnings
    for note in horadric_guard_notes(item, lang=lang):
        if note not in res.reasons:
            res.reasons.append(note)

    # Cross-build High Trade Value check (especially critical when verdict is SALVAGE!)
    if res.verdict in ("SALVAGE", "ENCHANT", "ASPECT", "KEEP") and not item.is_equipped:
        res.trade_alert = evaluate_trade_value(item, lang=lang)

    # Multi-Build & Meta Alt Drop Matcher ("Which Build Uses This?")
    if (
        not item.is_equipped
        and item.slot not in ("gem", "unknown", "nightmare_sigil")
        and (
            res.verdict in ("SALVAGE", "UNKNOWN")
            or (item.rarity in ("unique", "mythic") and res.unique_match is None)
        )
    ):
        res.alt_build_matches = find_alt_build_matches(
            item=item,
            active_build_id=build.id,
            other_builds=other_builds,
            dlc_config=eff_dlc,
            lang=lang,
        )

    # Codex of Power Roll Upgrade check (when item carries an Aspect with a numeric value)
    if (
        codex_tracker is not None
        and item.rarity == "legendary"
        and item.aspect is not None
        and item.aspect.values
    ):
        asp_name = res.aspect_match or item.aspect.matched_name
        if asp_name:
            info = codex_tracker.check_and_record(asp_name, item.aspect.values[0], record_if_higher=True)
            if info is not None and info.is_upgrade:
                res.codex_upgrade = info
    return res


def _evaluate_item_core(
    item: Item,
    build: BuildProfile,
    equipped_item: Item | None = None,
    equipped_scanned_at: str | None = None,
    duplicate_resist_notes: list[str] | None = None,
    owns_dlc: bool = False,
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
) -> EvaluationResult:
    stage_name = build.stage_label
    eff_dlc = dlc_config if dlc_config is not None else DlcConfig.from_bool(owns_dlc)

    # 1. Non-equipment items (Gems)
    if item.rarity == "gem" or item.slot == "gem":
        return EvaluationResult(
            verdict="IGNORE",
            headline="Soket taşı (ekipman slotu değil)." if lang == "tr" else "Gem / socketable item (not an equipment slot).",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            reasons=[
                "Taşlar (Gem) zırh/silah slot kurallarına göre puanlanmaz."
                if lang == "tr"
                else "Gems are not evaluated against armor/weapon slot rules."
            ],
        )

    # 1a. Nightmare Dungeon Sigil evaluator (fast S/A-tier layouts & bonus mods vs cancer mods)
    if is_nightmare_sigil(item):
        return evaluate_nightmare_sigil(item, build, lang=lang)

    # 1b. Lord of Hatred Talisman / Seal / Charm
    if item.slot in ("talisman", "seal", "charm"):
        return _evaluate_talisman_or_charm(item, build, eff_dlc, lang=lang)

    slbl = slot_label(item.slot, lang)
    rlbl = rarity_label(item.rarity, lang)

    # 2. Missing slot rules -> refuse to guess
    rules = build.get_slot_rules(item.slot)
    if rules is None:
        return EvaluationResult(
            verdict="UNKNOWN",
            headline=(
                f"'{slbl}' slotu için aktif build kuralı tanımlı değil."
                if lang == "tr"
                else f"No build rules defined for slot '{item.slot}'."
            ),
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            reasons=[
                f"'{build.name}' profili '{slbl}' slotu için öncelik tanımlamamış."
                if lang == "tr"
                else f"Active build '{build.name}' does not configure priorities for slot '{item.slot}'."
            ],
        )

    slot_rec = _build_slot_recommendation(rules, class_name=build.class_name, dlc_config=eff_dlc, lang=lang)
    matched, unwanted, missing = _evaluate_affixes(item.affixes, rules)
    reasons: list[str] = []
    if duplicate_resist_notes:
        reasons.extend(duplicate_resist_notes)

    upgrade_cmp: UpgradeComparison | None = None
    if equipped_item is not None and not item.is_equipped and equipped_item.slot == item.slot:
        upgrade_cmp = compare_items(
            candidate=item,
            equipped=equipped_item,
            build=build,
            equipped_scanned_at=equipped_scanned_at,
            lang=lang,
        )

    # Check Item Power threshold
    below_ip = item.item_power is not None and item.item_power < build.min_item_power
    if below_ip:
        reasons.append(
            f"Item Power ({item.item_power}) bu aşamanın alt sınırından ({build.min_item_power}) düşük."
            if lang == "tr"
            else f"Item Power {item.item_power} is below build minimum {build.min_item_power}."
        )

    # Check Unique target match first
    unique_hit = _match_unique(item, rules.preferred_uniques)
    aspect_hit = _match_aspect(item, rules.preferred_aspects)

    if unique_hit is not None:
        aspect_ok = True
        if unique_hit.min_aspect_value is not None and item.aspect and item.aspect.values:
            top_val = item.aspect.values[0]
            if top_val < unique_hit.min_aspect_value:
                aspect_ok = False
                reasons.append(
                    f"Unique özel güç değeri ({top_val:g}) hedef sınırın ({unique_hit.min_aspect_value:g}) altında."
                    if lang == "tr"
                    else f"Unique power roll ({top_val:g}) is below target minimum ({unique_hit.min_aspect_value:g})."
                )
        if unique_hit.notes:
            reasons.append(unique_hit.notes)
        if lang == "tr":
            headline = (
                f"{slbl} için aranan Hedef Unique: '{unique_hit.name}'"
                + (f" ({len(matched)}/{len(item.affixes)} öncelikli stat)" if item.affixes else "")
            )
            if not aspect_ok:
                headline += " — özel güç değeri düşük"
        else:
            headline = (
                f"Target Unique '{unique_hit.name}' for {item.slot}"
                + (f" ({len(matched)}/{len(item.affixes)} prioritized affixes)" if item.affixes else "")
            )
            if not aspect_ok:
                headline += " — low unique power roll"
        verdict: Verdict = "KEEP" if not below_ip else "SALVAGE"
        return EvaluationResult(
            verdict=verdict,
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            unique_match=unique_hit.name,
            reasons=reasons,
            slot_recommendation=slot_rec,
            crafting_plan=_build_crafting_plan(
                item, rules, verdict, None, None, class_name=build.class_name, dlc_config=eff_dlc, lang=lang
            ),
            upgrade_comparison=upgrade_cmp,
        )

    # Non-target Unique item: Uniques cannot be Enchanted or have Aspects imprinted!
    if item.rarity in ("unique", "mythic") and rules.preferred_uniques:
        target_names = ", ".join(u.name for u in rules.preferred_uniques)
        reasons.append(
            f"'{item.name}' bu build'in {slbl} hedefindeki Unique ile eşleşmiyor ({target_names})."
            if lang == "tr"
            else f"Unique item '{item.name}' does not match this build's target unique(s) for {item.slot} ({target_names})."
        )
        if eff_dlc.lord_of_hatred and (item.item_power or 0) >= 800:
            reasons.append(
                "Horadric Cube (Lord of Hatred): Bu Ancestral Unique'i Unique Charm'a dönüştürmek için Küp'te saklayabilirsin!"
                if lang == "tr"
                else "Horadric Cube (Lord of Hatred): eligible Ancestral Unique — can be converted into a Unique Charm!"
            )
        return EvaluationResult(
            verdict="SALVAGE",
            headline=(f"{slbl} için build dışı Unique." if lang == "tr" else f"Off-build Unique for {item.slot}."),
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reasons=reasons,
            slot_recommendation=slot_rec,
            upgrade_comparison=upgrade_cmp,
        )

    # Check minimum rarity
    item_rank = _RARITY_RANK.get(item.rarity, 0)
    min_rank = _RARITY_RANK.get(rules.min_rarity, 3)
    if item_rank < min_rank:
        min_rlbl = rarity_label(rules.min_rarity, lang)
        reasons.append(
            f"Eşya kalitesi ({rlbl}), {slbl} için gereken en düşük seviyenin ({min_rlbl}) altında."
            if lang == "tr"
            else f"Rarity '{item.rarity}' is below this build's minimum '{rules.min_rarity}' for {item.slot}."
        )
        return EvaluationResult(
            verdict="SALVAGE",
            headline=(
                f"{slbl} için eşya kalitesi çok düşük ({rlbl})."
                if lang == "tr"
                else f"Too low rarity ({item.rarity}) for {item.slot}."
            ),
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reasons=reasons,
            slot_recommendation=slot_rec,
            upgrade_comparison=upgrade_cmp,
        )

    n_matched = len(matched)
    n_total = len(item.affixes)
    ga_matches = sum(1 for m in matched if m.is_greater_affix)
    if ga_matches > 0:
        reasons.append(
            f"{ga_matches} adet hedef Greater Affix (GA) uyumu var."
            if lang == "tr"
            else f"Contains {ga_matches} Greater Affix match(es)."
        )
    if aspect_hit is not None:
        reasons.append(
            f"Build'in aradığı '{aspect_hit.name}' Aspect'ini taşıyor."
            if lang == "tr"
            else f"Has desired build aspect '{aspect_hit.name}'."
        )

    # Stage Greater Affix gate (e.g. Endgame stage requires >= 1 GA match)
    below_ga = rules.min_ga > 0 and ga_matches < rules.min_ga
    if below_ga:
        st_lbl = stage_name or build.active_stage
        reasons.append(
            f"'{st_lbl}' aşaması en az {rules.min_ga} Greater Affix (GA) uyumu istiyor (bulunan: {ga_matches})."
            if lang == "tr"
            else f"Stage '{st_lbl}' requires at least {rules.min_ga} Greater Affix match (found {ga_matches})."
        )

    # Decide verdict: KEEP vs ENCHANT vs ASPECT vs SALVAGE
    if not below_ip and not below_ga and n_matched >= rules.min_matches_keep:
        if lang == "tr":
            headline = f"{slbl} için {n_matched}/{n_total} istenen stat eşleşti"
            if aspect_hit:
                headline += f" + hedef Aspect ({aspect_hit.name})"
        else:
            headline = f"Matches {n_matched}/{n_total} desired affixes for {item.slot}"
            if aspect_hit:
                headline += f" + target aspect ({aspect_hit.name})"
        # If there is still an unwanted affix on a KEEP item, still offer a helpful reroll hint
        reroll_hint = None
        if rules.allow_enchant and item.rarity not in ("unique", "mythic") and unwanted and missing:
            src = unwanted[0]
            src_val = _fmt_value(src.value, src.is_percent, src.is_multiplicative)
            sep = " veya " if lang == "tr" else " or "
            verb = "Değiştir" if lang == "tr" else "Reroll"
            reroll_hint = f"{verb}: '{src_val}{src.display_name}' -> '{sep.join(missing[:2])}'"
        return EvaluationResult(
            verdict="KEEP",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reroll_suggestion=reroll_hint,
            aspect_match=aspect_hit.name if aspect_hit else None,
            reasons=reasons,
            slot_recommendation=slot_rec,
            crafting_plan=_build_crafting_plan(
                item, rules, "KEEP", reroll_hint, aspect_hit, class_name=build.class_name, dlc_config=eff_dlc, lang=lang
            ),
            upgrade_comparison=upgrade_cmp,
        )

    # Enchant candidate: 1 affix away from min_matches_keep
    can_enchant = (
        rules.allow_enchant
        and not below_ip
        and not below_ga
        and item.rarity not in ("unique", "mythic")
        and n_matched == max(1, rules.min_matches_keep - 1)
        and len(unwanted) >= 1
        and len(missing) >= 1
    )
    if can_enchant:
        reroll_src = unwanted[0]
        src_val = _fmt_value(reroll_src.value, reroll_src.is_percent, reroll_src.is_multiplicative)
        sep = " veya " if lang == "tr" else " or "
        verb = "Değiştir" if lang == "tr" else "Reroll"
        targets_str = sep.join(missing[:2])
        suggestion = f"{verb}: '{src_val}{reroll_src.display_name}' -> '{targets_str}'"
        headline = (
            f"Hedefe 1 stat kaldı ({n_matched}/{n_total} uyum) — Enchant adayı"
            if lang == "tr"
            else f"1 affix away ({n_matched}/{n_total} matches) — Enchant candidate"
        )
        return EvaluationResult(
            verdict="ENCHANT",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reroll_suggestion=suggestion,
            aspect_match=aspect_hit.name if aspect_hit else None,
            reasons=reasons,
            slot_recommendation=slot_rec,
            crafting_plan=_build_crafting_plan(
                item, rules, "ENCHANT", suggestion, aspect_hit, class_name=build.class_name, dlc_config=eff_dlc, lang=lang
            ),
            upgrade_comparison=upgrade_cmp,
        )

    # Codex / Aspect extraction candidate
    if aspect_hit is not None:
        headline = (
            f"Stat uyumu düşük ({n_matched}/{n_total}) ama aranan '{aspect_hit.name}' Aspect'ini taşıyor."
            if lang == "tr"
            else f"Low affix match ({n_matched}/{n_total}), but carries target aspect '{aspect_hit.name}'."
        )
        reasons.append(
            "İpucu: Demirci'de (Blacksmith -> Salvage) parçalayarak bu Aspect'i Codex of Power'a kalıcı kaydet/yükselt."
            if lang == "tr"
            else "Tip: Salvage at Blacksmith -> Salvage tab to save/upgrade this Aspect in your Codex of Power."
        )
        return EvaluationResult(
            verdict="ASPECT",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            stage=stage_name,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            aspect_match=aspect_hit.name,
            reasons=reasons,
            slot_recommendation=slot_rec,
            upgrade_comparison=upgrade_cmp,
        )

    if below_ip and n_matched >= max(1, rules.min_matches_keep - 1):
        salvage_headline = (
            f"Statlar iyi ({n_matched}/{n_total}) ama Item Power ({item.item_power}) aşama sınırının ({build.min_item_power}) altında — Sv 60 altındaysan 'Leveling' aşamasını seç."
            if lang == "tr"
            else f"Good affixes ({n_matched}/{n_total}), but Item Power ({item.item_power}) is below stage min {build.min_item_power} — switch stage to Leveling if under Lv 60."
        )
    elif below_ga and n_matched >= rules.min_matches_keep:
        salvage_headline = (
            f"Statlar iyi ({n_matched}/{n_total}) ama bu aşama en az {rules.min_ga} Greater Affix (GA) istiyor."
            if lang == "tr"
            else f"Good affixes ({n_matched}/{n_total}), but this stage requires at least {rules.min_ga} Greater Affix (GA)."
        )
    else:
        salvage_headline = (
            f"{slbl} için sadece {n_matched}/{n_total} hedef stat tuttu (en az {rules.min_matches_keep} gerekir)."
            if lang == "tr"
            else f"Only {n_matched}/{n_total} desired affixes for {item.slot} (need {rules.min_matches_keep})."
        )

    return EvaluationResult(
        verdict="SALVAGE",
        headline=salvage_headline,
        build_id=build.id,
        build_name=build.name,
        item_name=item.name,
        slot=item.slot,
        rarity=item.rarity,
        stage=stage_name,
        matched_affixes=matched,
        unwanted_affixes=unwanted,
        missing_affixes=missing,
        reasons=reasons,
        slot_recommendation=slot_rec,
        upgrade_comparison=upgrade_cmp,
    )
