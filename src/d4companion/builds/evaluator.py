from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from rapidfuzz import fuzz

from d4companion.models import Affix, Item
from d4companion.parsing.affix_catalog import AFFIX_CATALOG

from .schema import AffixPriority, AspectTarget, BuildProfile, SlotRules, UniqueTarget

Verdict = Literal["KEEP", "ENCHANT", "ASPECT", "SALVAGE", "IGNORE", "UNKNOWN"]

_RARITY_RANK = {
    "common": 1,
    "magic": 2,
    "rare": 3,
    "legendary": 4,
    "unique": 5,
    "mythic": 6,
}

_PRIORITY_ORDER = {"core": 0, "high": 1, "useful": 2}
_CANONICAL_DISPLAY = {a.key: a.display for a in AFFIX_CATALOG}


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
class EvaluationResult:
    verdict: Verdict
    headline: str
    build_id: str
    build_name: str
    item_name: str
    slot: str
    rarity: str
    matched_affixes: list[AffixFinding] = field(default_factory=list)
    unwanted_affixes: list[AffixFinding] = field(default_factory=list)
    missing_affixes: list[str] = field(default_factory=list)
    reroll_suggestion: str | None = None
    unique_match: str | None = None
    aspect_match: str | None = None
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def format_summary(self) -> str:
        lines = [
            f"[{self.verdict}] {self.item_name} ({self.rarity.title()} / {self.slot})",
            f"Build: {self.build_name}",
            f"Summary: {self.headline}",
        ]
        if self.unique_match:
            lines.append(f"  * Target Unique: {self.unique_match}")
        if self.aspect_match:
            lines.append(f"  * Target Aspect: {self.aspect_match}")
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
        # Require all phrases if <=2 phrases, else at least ceil(65%)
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
                    reason = f"Matches {spec.priority} affix, but roll ({aff.value:g}) is below target ({spec.min_value:g})"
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


def evaluate_item(item: Item, build: BuildProfile) -> EvaluationResult:
    """Evaluate a parsed Diablo IV Item against a BuildProfile with transparent reasoning."""
    # 1. Non-equipment items (Gems)
    if item.rarity == "gem" or item.slot == "gem":
        return EvaluationResult(
            verdict="IGNORE",
            headline="Gem / socketable item (not an equipment slot).",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            reasons=["Gems are not evaluated against armor/weapon slot rules."],
        )

    # 2. Missing slot rules -> refuse to guess
    rules = build.get_slot_rules(item.slot)
    if rules is None:
        return EvaluationResult(
            verdict="UNKNOWN",
            headline=f"No build rules defined for slot '{item.slot}'.",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            reasons=[
                f"Active build '{build.name}' does not configure priorities for slot '{item.slot}'."
            ],
        )

    matched, unwanted, missing = _evaluate_affixes(item.affixes, rules)
    reasons: list[str] = []

    # Check Item Power threshold
    below_ip = item.item_power is not None and item.item_power < build.min_item_power
    if below_ip:
        reasons.append(f"Item Power {item.item_power} is below build minimum {build.min_item_power}.")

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
                    f"Unique power roll ({top_val:g}) is below target minimum ({unique_hit.min_aspect_value:g})."
                )
        if unique_hit.notes:
            reasons.append(unique_hit.notes)
        headline = (
            f"Target Unique '{unique_hit.name}' for {item.slot}"
            + (f" ({len(matched)}/{len(item.affixes)} prioritized affixes)" if item.affixes else "")
        )
        if not aspect_ok:
            headline += " — low unique power roll"
        return EvaluationResult(
            verdict="KEEP" if not below_ip else "SALVAGE",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            unique_match=unique_hit.name,
            reasons=reasons,
        )

    # Non-target Unique item: Uniques cannot be Enchanted or have Aspects imprinted!
    if item.rarity in ("unique", "mythic") and rules.preferred_uniques:
        target_names = ", ".join(u.name for u in rules.preferred_uniques)
        reasons.append(
            f"Unique item '{item.name}' does not match this build's target unique(s) for {item.slot} ({target_names})."
        )
        return EvaluationResult(
            verdict="SALVAGE",
            headline=f"Off-build Unique for {item.slot}.",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reasons=reasons,
        )

    # Check minimum rarity (e.g. Magic items when slot wants Rare/Legendary+)
    item_rank = _RARITY_RANK.get(item.rarity, 0)
    min_rank = _RARITY_RANK.get(rules.min_rarity, 3)
    if item_rank < min_rank:
        reasons.append(
            f"Rarity '{item.rarity}' is below this build's minimum '{rules.min_rarity}' for {item.slot}."
        )
        return EvaluationResult(
            verdict="SALVAGE",
            headline=f"Too low rarity ({item.rarity}) for {item.slot}.",
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reasons=reasons,
        )

    n_matched = len(matched)
    n_total = len(item.affixes)
    ga_matches = sum(1 for m in matched if m.is_greater_affix)
    if ga_matches > 0:
        reasons.append(f"Contains {ga_matches} Greater Affix match(es).")
    if aspect_hit is not None:
        reasons.append(f"Has desired build aspect '{aspect_hit.name}'.")

    # Decide verdict: KEEP vs ENCHANT vs ASPECT vs SALVAGE
    if not below_ip and n_matched >= rules.min_matches_keep:
        headline = f"Matches {n_matched}/{n_total} desired affixes for {item.slot}"
        if aspect_hit:
            headline += f" + target aspect ({aspect_hit.name})"
        return EvaluationResult(
            verdict="KEEP",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            aspect_match=aspect_hit.name if aspect_hit else None,
            reasons=reasons,
        )

    # Enchant candidate: exactly 1 affix away from min_matches_keep, has a rerollable unwanted affix, and not a Unique
    can_enchant = (
        rules.allow_enchant
        and not below_ip
        and item.rarity not in ("unique", "mythic")
        and n_matched == max(1, rules.min_matches_keep - 1)
        and len(unwanted) >= 1
        and len(missing) >= 1
    )
    if can_enchant:
        reroll_src = unwanted[0]
        src_val = _fmt_value(reroll_src.value, reroll_src.is_percent, reroll_src.is_multiplicative)
        targets_str = " or ".join(missing[:2])
        suggestion = f"Reroll '{src_val}{reroll_src.display_name}' -> '{targets_str}'"
        headline = f"1 affix away ({n_matched}/{n_total} matches) — Enchant candidate"
        return EvaluationResult(
            verdict="ENCHANT",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            reroll_suggestion=suggestion,
            aspect_match=aspect_hit.name if aspect_hit else None,
            reasons=reasons,
        )

    # Not enough affixes, but carries a desired Legendary Aspect -> Codex / Aspect salvage!
    if aspect_hit is not None:
        headline = f"Low affix match ({n_matched}/{n_total}), but carries target aspect '{aspect_hit.name}'."
        return EvaluationResult(
            verdict="ASPECT",
            headline=headline,
            build_id=build.id,
            build_name=build.name,
            item_name=item.name,
            slot=item.slot,
            rarity=item.rarity,
            matched_affixes=matched,
            unwanted_affixes=unwanted,
            missing_affixes=missing,
            aspect_match=aspect_hit.name,
            reasons=reasons,
        )

    return EvaluationResult(
        verdict="SALVAGE",
        headline=f"Only {n_matched}/{n_total} desired affixes for {item.slot} (need {rules.min_matches_keep}).",
        build_id=build.id,
        build_name=build.name,
        item_name=item.name,
        slot=item.slot,
        rarity=item.rarity,
        matched_affixes=matched,
        unwanted_affixes=unwanted,
        missing_affixes=missing,
        reasons=reasons,
    )
