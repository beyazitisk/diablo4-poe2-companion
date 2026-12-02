from __future__ import annotations

from dataclasses import dataclass

from d4companion.models import Item

# Universal cross-class high-demand affixes that sell for large Gold on Diablo IV trade markets
_UNIVERSAL_META_KEYS: frozenset[str] = frozenset(
    {
        "strength",
        "intelligence",
        "dexterity",
        "willpower",
        "all_stats",
        "maximum_life",
        "cooldown_reduction",
        "attack_speed",
        "critical_strike_chance",
        "critical_strike_damage",
        "vulnerable_damage",
        "overpower_damage",
        "movement_speed",
        "resource_cost_reduction",
        "lucky_hit_chance",
        "maximum_resource",
        "maximum_fury",
        "maximum_mana",
        "damage_reduction",
        "total_armor",
    }
)

_S_TIER_GA_KEYS: frozenset[str] = frozenset(
    {
        "cooldown_reduction",
        "attack_speed",
        "critical_strike_chance",
        "maximum_life",
        "movement_speed",
        "lucky_hit_chance",
    }
)


@dataclass(frozen=True)
class TradeAlert:
    tier: str  # "HIGH" | "VERY_HIGH"
    headline: str
    reason: str


def evaluate_trade_value(item: Item, lang: str = "en") -> TradeAlert | None:
    """Detect universal cross-build high-value tradable items (2GA+ meta, GA Passive Amulets, GA Uniques)
    so beginners don't accidentally salvage billion-gold drops that don't fit their own build."""
    if item.rarity in ("common", "magic", "gem", "mythic"):
        # Mythics are Account Bound; low rarities have no trade value
        return None
    if item.is_equipped:
        return None

    ga_affixes = [a for a in item.affixes if a.is_greater_affix]
    ga_count = len(ga_affixes)
    if ga_count == 0:
        # Even without GA, Amulets with 2+ skill/passive rank affixes can be very valuable
        if item.slot == "amulet":
            rank_affs = [a for a in item.affixes if a.canonical_name.startswith(("to_", "ranks_to_"))]
            if len(rank_affs) >= 2:
                names = ", ".join(a.display_name for a in rank_affs[:2])
                return TradeAlert(
                    tier="HIGH",
                    headline="YÜKSEK TİCARET DEĞERİ (Çift Pasif Kolye)" if lang == "tr" else "HIGH TRADE VALUE (Double-Passive Amulet)",
                    reason=(
                        f"Kendi build'ine uymasa bile çift pasif/yetenek ranklı kolyeler ({names}) pazarda yüksek fiyata satılır — parçalamadan önce kontrol et!"
                        if lang == "tr"
                        else f"Even if off-build, double skill/passive-rank Amulets ({names}) sell well on trade — price-check before salvaging!"
                    ),
                )
        return None

    # 1. Multi-GA Unique (2GA+ tradable Unique)
    if item.rarity == "unique" and ga_count >= 2:
        ga_names = ", ".join(a.display_name for a in ga_affixes[:3])
        return TradeAlert(
            tier="VERY_HIGH",
            headline=(
                f"ÇOK YÜKSEK TİCARET DEĞERİ ({ga_count}GA Unique)"
                if lang == "tr"
                else f"VERY HIGH TRADE VALUE ({ga_count}GA Unique)"
            ),
            reason=(
                f"{ga_count} adet Greater Affix ({ga_names}) taşıyan Unique eşyalar diğer sınıflar için çok değerlidir — parçalamadan önce piyasaya bak!"
                if lang == "tr"
                else f"{ga_count}GA Uniques ({ga_names}) are sought after across builds — check trade value before salvaging!"
            ),
        )

    # 2. 3GA+ Ancestral Legendary
    if ga_count >= 3:
        ga_names = ", ".join(a.display_name for a in ga_affixes[:3])
        return TradeAlert(
            tier="VERY_HIGH",
            headline=(
                f"ÇOK YÜKSEK TİCARET DEĞERİ ({ga_count}GA Ancestral)"
                if lang == "tr"
                else f"VERY HIGH TRADE VALUE ({ga_count}GA Ancestral)"
            ),
            reason=(
                f"{ga_count}GA Ancestral ({ga_names}) son derece nadirdir; başka bir sınıf için milyarlarca altın edebilir!"
                if lang == "tr"
                else f"{ga_count}GA Ancestral ({ga_names}) is rare and often sells for billions of Gold to other classes!"
            ),
        )

    # 3. 2GA Ancestral where at least 2 GAs are universal meta stats (or skill ranks)
    meta_gas = [
        a
        for a in ga_affixes
        if a.canonical_name in _UNIVERSAL_META_KEYS or a.canonical_name.startswith(("to_", "ranks_to_"))
    ]
    if ga_count >= 2 and len(meta_gas) >= 2:
        ga_names = ", ".join(a.display_name for a in meta_gas[:2])
        return TradeAlert(
            tier="HIGH",
            headline=(
                f"YÜKSEK TİCARET DEĞERİ (2GA Meta)"
                if lang == "tr"
                else "HIGH TRADE VALUE (2GA Meta)"
            ),
            reason=(
                f"Evrensel meta 2GA ({ga_names}) başka buildler tarafından yüksek fiyata alınır — parçalamadan önce ticarette değerlendir!"
                if lang == "tr"
                else f"Universal meta 2GA ({ga_names}) is in high demand across classes — consider trading instead of salvaging!"
            ),
        )

    # 4. 1GA Amulet with GA Skill/Passive Rank or GA Cooldown Reduction
    if item.slot == "amulet" and ga_count >= 1:
        hot = [
            a
            for a in ga_affixes
            if a.canonical_name in ("cooldown_reduction",) or a.canonical_name.startswith(("to_", "ranks_to_"))
        ]
        if hot:
            return TradeAlert(
                tier="HIGH",
                headline=(
                    f"YÜKSEK TİCARET DEĞERİ (GA {hot[0].display_name} Kolye)"
                    if lang == "tr"
                    else f"HIGH TRADE VALUE (GA {hot[0].display_name} Amulet)"
                ),
                reason=(
                    f"GA {hot[0].display_name} içeren kolyeler oyundaki en nadir ticaret eşyalarındandır — sakla veya sat!"
                    if lang == "tr"
                    else f"Amulets with GA {hot[0].display_name} are among the highest-value trade items in Diablo IV!"
                ),
            )

    # 5. 1GA S-tier stat on Gloves/Rings/Helm + at least 1 other meta affix
    if ga_count == 1 and ga_affixes[0].canonical_name in _S_TIER_GA_KEYS and item.slot in ("helm", "gloves", "ring", "boots"):
        other_meta = [
            a
            for a in item.affixes
            if not a.is_greater_affix and a.canonical_name in _UNIVERSAL_META_KEYS
        ]
        if len(other_meta) >= 2:
            return TradeAlert(
                tier="HIGH",
                headline=(
                    f"TİCARET DEĞERİ OLABİLİR (GA {ga_affixes[0].display_name})"
                    if lang == "tr"
                    else f"POTENTIAL TRADE VALUE (GA {ga_affixes[0].display_name})"
                ),
                reason=(
                    f"GA {ga_affixes[0].display_name} + meta yan statlar başka sınıfların aradığı kombinasyon olabilir."
                    if lang == "tr"
                    else f"GA {ga_affixes[0].display_name} paired with strong meta stats may be tradable to other classes."
                ),
            )

    return None
