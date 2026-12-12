from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field

from d4companion.poe2.craft_advisor import Poe2OmenRecipe, advise_poe2_omen_craft
from d4companion.poe2.economy import Poe2EconomySnapshot
from d4companion.poe2.gear_ledger import Poe2UpgradeComparison, compare_poe2_items
from d4companion.poe2.models import Poe2Item, Poe2Mod
from d4companion.poe2.schema import Poe2BuildProfile, Poe2ModPriority, Poe2SlotTarget

# Universal deadly Waystone modifier patterns: (pattern, label_en, label_tr, severity)
# severity: "DEADLY" (build-killer) | "CAUTION"
_WAYSTONE_DANGER_RULES: tuple[tuple[re.Pattern[str], str, str, str, str], ...] = (
    (
        re.compile(r"penetrates?\s+\d+%\s+elemental\s+resistances?", re.I),
        "Elemental Penetration",
        "Elemental Penetration (Direnç Delme)",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"players?\s+have\s+-\d+%\s+to\s+maximum\s+player\s+resistances?|-\d+%\s+maximum\s+player\s+resistances?", re.I),
        "-Max Resistances",
        "-Maksimum Direnç (Tek Yeme Riski)",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"monsters?\s+deal\s+\d+%\s+extra\s+damage\s+as\s+chaos|gain\s+\d+%\s+of\s+damage\s+as\s+extra\s+chaos", re.I),
        "Extra Chaos Damage",
        "Ekstra Chaos Hasarı",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"\d+%\s+less\s+recovery\s+rate\s+of\s+life\s+and\s+energy\s+shield", re.I),
        "Less Life/ES Recovery",
        "Azaltılmış Can / ES Yenilenmesi",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"players?\s+cannot\s+regenerate\s+(?:life|mana|energy\s+shield)|no\s+(?:life|mana|es)\s+regeneration", re.I),
        "No Regeneration",
        "Can / Mana / ES Yenilenmesi Yok (No Regen)",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"monsters?\s+cannot\s+be\s+leeched\s+from|players?\s+cannot\s+leech", re.I),
        "Cannot Leech",
        "Can/Mana Çalma (Leech) Kapalı",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"monsters?\s+reflect\s+\d+%\s+of\s+(?:elemental|physical)\s+damage", re.I),
        "Damage Reflect",
        "Hasar Yansıtma (Reflect)",
        "DEADLY",
        "all",
    ),
    (
        re.compile(r"players?\s+gain\s+\d+%\s+reduced\s+flask\s+charges", re.I),
        "Reduced Flask Charges",
        "Azaltılmış Flask Dolumu",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"players?\s+are\s+cursed\s+with\s+temporal\s+chains", re.I),
        "Temporal Chains Curse",
        "Temporal Chains (Ağır Yavaşlatma)",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"players?\s+are\s+cursed\s+with\s+elemental\s+weakness", re.I),
        "Elemental Weakness Curse",
        "Elemental Weakness (Direnç Düşürür)",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"monsters?\s+have\s+\d+%\s+increased\s+critical\s+(?:hit\s+chance|damage\s+bonus)", re.I),
        "Monster Crit Chance / Damage",
        "Yaratık Kritik Hasarı",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"patches?\s+of\s+burning\s+ground|area\s+has\s+patches\s+of\s+burning\s+ground", re.I),
        "Burning Ground",
        "Yanan Zemin (ES Yenilenmesini Bozar)",
        "CAUTION",
        "es",
    ),
    (
        re.compile(r"monsters?\s+gain\s+\d+%\s+of\s+maximum\s+life\s+as\s+extra\s+maximum\s+energy\s+shield", re.I),
        "Monster Extra Energy Shield",
        "Yaratıklara Ekstra ES (Yavaş Temizlik)",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"monsters?\s+have\s+\d+%\s+increased\s+ailment\s+threshold|monsters?\s+have\s+\d+%\s+increased\s+stun\s+threshold", re.I),
        "High Stun/Ailment Threshold",
        "Yüksek Stun / Ailment Eşiği",
        "CAUTION",
        "all",
    ),
    (
        re.compile(r"\d+%\s+reduced\s+effect\s+of\s+non-curse\s+auras|\d+%\s+less\s+cooldown\s+recovery", re.I),
        "Less Cooldown / Aura Effect",
        "Daha Az Cooldown / Aura Etkisi",
        "CAUTION",
        "all",
    ),
)

_SLOT_LABELS_TR: dict[str, str] = {
    "helmet": "Miğfer",
    "body_armour": "Göğüslük",
    "gloves": "Eldiven",
    "boots": "Bot",
    "belt": "Kemer",
    "amulet": "Kolye",
    "ring": "Yüzük",
    "weapon": "Silah",
    "quiver": "Ok Kılıfı",
    "shield": "Kalkan",
    "focus": "Focus",
    "sceptre": "Sceptre",
    "jewel": "Mücevher (Jewel)",
    "waystone": "Waystone (Harita)",
    "flask": "İksir (Flask)",
    "charm": "Tılsım (Charm)",
    "gem": "Yetenek Taşı (Gem)",
    "currency": "Para / Craft Birimi",
    "tablet": "Precursor Tablet",
    "relic": "Relic",
    "unknown": "Bilinmeyen",
}

_SLOT_LABELS_EN: dict[str, str] = {
    "helmet": "Helmet",
    "body_armour": "Body Armour",
    "gloves": "Gloves",
    "boots": "Boots",
    "belt": "Belt",
    "amulet": "Amulet",
    "ring": "Ring",
    "weapon": "Weapon",
    "quiver": "Quiver",
    "shield": "Shield",
    "focus": "Focus",
    "sceptre": "Sceptre",
    "jewel": "Jewel",
    "waystone": "Waystone",
    "flask": "Flask",
    "charm": "Charm",
    "gem": "Skill / Support Gem",
    "currency": "Currency",
    "tablet": "Precursor Tablet",
    "relic": "Relic",
    "unknown": "Unknown",
}


def poe2_slot_label(slot: str, lang: str = "en") -> str:
    tbl = _SLOT_LABELS_TR if lang == "tr" else _SLOT_LABELS_EN
    return tbl.get(slot, slot.replace("_", " ").title())


@dataclass
class Poe2CraftStep:
    action: str  # TRANSMUTE | AUGMENT | REGAL | ESSENCE | EXALT | SOCKET | QUALITY | ANOINT | OMEN | STOP
    currency: str
    instruction: str


@dataclass
class Poe2TradeAlert:
    tier: str  # HIGH | VERY_HIGH
    headline: str
    reason: str


@dataclass
class Poe2WaystoneReport:
    tier: int | None
    drop_chance: int | None
    danger_level: str  # SAFE | CAUTION | DEADLY
    dangerous_mods: list[str] = field(default_factory=list)
    summary: str = ""
    recommendation: str = ""


@dataclass
class Poe2MatchedMod:
    mod: Poe2Mod
    matched: bool
    priority: str | None = None  # core | high | useful | None


@dataclass
class Poe2EvaluationResult:
    item: Poe2Item
    build_name: str
    verdict: str  # KEEP | CRAFT | TRADE | SALVAGE_BENCH | DISENCHANT | VENDOR | WAYSTONE_OK | WAYSTONE_DANGER | INFO
    score: float
    headline: str
    matched_mods: list[Poe2MatchedMod] = field(default_factory=list)
    craft_steps: list[Poe2CraftStep] = field(default_factory=list)
    salvage_tip: str = ""
    trade_alert: Poe2TradeAlert | None = None
    waystone_report: Poe2WaystoneReport | None = None
    slot_target_summary: str = ""
    reasons: list[str] = field(default_factory=list)
    trade_search_url: str = ""
    alt_match_label: str = ""
    upgrade_comparison: Poe2UpgradeComparison | None = None
    market_price_text: str = ""
    omen_recipe: Poe2OmenRecipe | None = None
    lang: str = "en"

    @property
    def next_craft_step(self) -> Poe2CraftStep | None:
        return self.craft_steps[0] if self.craft_steps else None


def build_poe2_trade_url(item: Poe2Item, league: str = "Standard") -> str:
    """Return a clean official PoE 2 Trade website JSON-query URL for quick browser price checking."""
    from d4companion.live.trade_links import build_poe2_trade_url as _build_smart_poe2_trade_url

    url, _kept = _build_smart_poe2_trade_url(item, league=league)
    return url


def evaluate_poe2_trade_value(item: Poe2Item, lang: str = "en") -> Poe2TradeAlert | None:
    """Detect high-value cross-build PoE 2 drops (Divine / high-Exalt candidates) even when off-build."""
    if item.rarity in ("currency", "gem", "quest") or item.is_waystone:
        return None

    mods = item.all_combat_mods
    keys = {m.canonical_key for m in mods}

    # 1. +Skill Levels (+2/+3/+4/+5 on Weapons, Amulets, Focus, Sceptre, Helmet)
    for m in mods:
        if m.canonical_key.startswith("level_") and m.values:
            lvl = int(m.values[0])
            if (item.slot in ("amulet", "helmet", "focus", "quiver") and lvl >= 2) or (
                item.slot in ("weapon", "sceptre") and lvl >= 4
            ):
                return Poe2TradeAlert(
                    tier="VERY_HIGH" if lvl >= 3 else "HIGH",
                    headline=(
                        f"YÜKSEK TİCARET DEĞERİ (+{lvl} Yetenek Seviyesi)"
                        if lang == "tr"
                        else f"HIGH TRADE VALUE (+{lvl} Skill Levels)"
                    ),
                    reason=(
                        f"+{lvl} Yetenek Seviyesi PoE 2'de en çok aranan hasar statıdır — satıcıya vermeden önce Trade'de fiyatına bak!"
                        if lang == "tr"
                        else f"+{lvl} to Skill Levels is the #1 scaling stat in PoE 2 — always price-check on Trade before salvaging!"
                    ),
                )

    # 2. Boots with 30%+ Movement Speed + decent Res or Life/ES
    if item.slot == "boots":
        ms = max((m.values[0] for m in mods if m.canonical_key == "movement_speed" and m.values), default=0.0)
        if ms >= 30.0 and (item.total_elemental_res >= 40.0 or item.chaos_res >= 15.0 or "maximum_life" in keys or "maximum_energy_shield" in keys):
            return Poe2TradeAlert(
                tier="VERY_HIGH" if ms >= 35.0 else "HIGH",
                headline=(
                    f"YÜKSEK TİCARET DEĞERİ (%{int(ms)} Hareket Hızlı Bot)"
                    if lang == "tr"
                    else f"HIGH TRADE VALUE ({int(ms)}% Move Speed Boots)"
                ),
                reason=(
                    f"%{int(ms)} Hareket Hızı + Direnç/Can taşıyan botlar her build tarafından hızlıca satılır!"
                    if lang == "tr"
                    else f"{int(ms)}% Movement Speed boots paired with Resistances/Life sell quickly across all builds!"
                ),
            )

    # 3. High Spirit (+45+ on Body Armour, Amulet, Sceptre)
    spirit_roll = sum(m.values[0] for m in mods if m.canonical_key == "spirit" and m.values)
    if spirit_roll >= 45 and item.slot in ("body_armour", "amulet", "sceptre"):
        return Poe2TradeAlert(
            tier="HIGH",
            headline=(
                f"YÜKSEK TİCARET DEĞERİ (+{int(spirit_roll)} Spirit)"
                if lang == "tr"
                else f"HIGH TRADE VALUE (+{int(spirit_roll)} Spirit)"
            ),
            reason=(
                "Yüksek Spirit veren Göğüslük/Kolye/Sceptre eşyalar Minion ve Aura buildleri için çok değerlidir!"
                if lang == "tr"
                else "High Spirit rolls on Body Armour/Amulets/Sceptres are heavily prized by Aura & Minion builds!"
            ),
        )

    # 4. High DPS Weapon (450+ total DPS)
    if item.slot == "weapon" and item.total_dps is not None and item.total_dps >= 450.0:
        return Poe2TradeAlert(
            tier="VERY_HIGH" if item.total_dps >= 650.0 else "HIGH",
            headline=(
                f"YÜKSEK TİCARET DEĞERİ ({item.total_dps:.0f} DPS Silah)"
                if lang == "tr"
                else f"HIGH TRADE VALUE ({item.total_dps:.0f} DPS Weapon)"
            ),
            reason=(
                f"{item.total_dps:.0f} toplam DPS ({item.pdps or 0:.0f} Phys / {item.edps or 0:.0f} Ele) yüksek piyasa değerine sahip olabilir!"
                if lang == "tr"
                else f"{item.total_dps:.0f} total DPS ({item.pdps or 0:.0f} Phys / {item.edps or 0:.0f} Ele) commands strong trade value!"
            ),
        )

    # 5. Triple Res / Chaos Res + Life or ES (90%+ Total Ele Res or 60%+ Ele + 20%+ Chaos)
    if (item.total_elemental_res >= 90.0 or (item.total_elemental_res >= 60.0 and item.chaos_res >= 20.0)) and (
        "maximum_life" in keys or "maximum_energy_shield" in keys or (item.energy_shield or 0) >= 250
    ):
        return Poe2TradeAlert(
            tier="HIGH",
            headline=(
                f"YÜKSEK TİCARET DEĞERİ (Toplam %{int(item.total_elemental_res)} Direnç)"
                if lang == "tr"
                else f"HIGH TRADE VALUE ({int(item.total_elemental_res)}% Total Res)"
            ),
            reason=(
                "Yüksek çoklu direnç + Can/ES kombinasyonu her endgame karakterin aradığı ticaret eşyasıdır."
                if lang == "tr"
                else "High multi-resistance + Life/ES gear is universally liquid on PoE 2 Trade."
            ),
        )

    # 6. Multi Tier-1 / Tier-2 advanced rolls (2+ T1 mods on Rare)
    t1_mods = [m for m in item.explicits if m.tier is not None and m.tier == 1]
    if len(t1_mods) >= 2 and item.rarity == "rare":
        return Poe2TradeAlert(
            tier="HIGH",
            headline=(
                f"TİCARET DEĞERİ OLABİLİR ({len(t1_mods)}x Tier 1 Mod)"
                if lang == "tr"
                else f"POTENTIAL TRADE VALUE ({len(t1_mods)}x Tier 1 Mods)"
            ),
            reason=(
                "Birden fazla Tier 1 (en üst kademe) stat taşıyan Rare eşyaları mutlaka fiyat kontrolü yap."
                if lang == "tr"
                else "Multiple Tier 1 rolls on a Rare item — price-check before disenchanting."
            ),
        )

    return None


def evaluate_poe2_waystone(
    item: Poe2Item,
    build: Poe2BuildProfile | None = None,
    lang: str = "en",
    league: str = "Standard",
) -> Poe2EvaluationResult:
    """Analyze a Path of Exile 2 Waystone for build-killing modifiers."""
    deadly: list[str] = []
    cautions: list[str] = []
    avoid_custom = [x.lower() for x in (build.avoid_waystone_mods if build else [])]
    def_layer = (build.defense_layer if build else "hybrid").lower()

    for m in item.explicits + item.implicits:
        raw = m.raw_text
        raw_l = raw.lower()
        matched_custom = any(a in raw_l for a in avoid_custom if a)
        if matched_custom:
            deadly.append(raw)
            continue
        for pat, lbl_en, lbl_tr, sev, scope in _WAYSTONE_DANGER_RULES:
            if pat.search(raw):
                lbl = lbl_tr if lang == "tr" else lbl_en
                if sev == "DEADLY" or (scope == "es" and def_layer == "es"):
                    deadly.append(f"{lbl} ({raw})")
                else:
                    cautions.append(f"{lbl} ({raw})")
                break

    if deadly:
        danger = "DEADLY"
        verdict = "WAYSTONE_DANGER"
        headline = (
            f"TEHLİKELİ WAYSTONE (T{item.waystone_tier or '?'} — {len(deadly)} Ölümcül Mod!)"
            if lang == "tr"
            else f"DEADLY WAYSTONE (T{item.waystone_tier or '?'} — {len(deadly)} Build-Killer Mods!)"
        )
        rec = (
            "Bu haritaya girmeden önce sakla/sat veya başka Waystone kullan — ölümcül modlar XP ve harita kaybettirir!"
            if lang == "tr"
            else "Do NOT run blindly — stash for another build or swap Waystones to avoid losing portals & XP!"
        )
    elif cautions:
        danger = "CAUTION"
        verdict = "WAYSTONE_OK"
        headline = (
            f"DİKKATLİ OYNA (Waystone T{item.waystone_tier or '?'} — {len(cautions)} Uyarı)"
            if lang == "tr"
            else f"RUN WITH CAUTION (Waystone T{item.waystone_tier or '?'} — {len(cautions)} Warnings)"
        )
        rec = (
            "Geçilebilir ama uyarı modlarına dikkat ederek oyna; direnç ve can iksirlerini hazır tut."
            if lang == "tr"
            else "Runnable — respect the caution modifiers and keep flasks/charms topped up."
        )
    else:
        danger = "SAFE"
        verdict = "WAYSTONE_OK"
        headline = (
            f"GÜVENLİ WAYSTONE (Kademe {item.waystone_tier or '?'})"
            if lang == "tr"
            else f"SAFE WAYSTONE (Tier {item.waystone_tier or '?'})"
        )
        rec = (
            "Ölümcül mod yok — güvenle Atlas cihazına takıp temizleyebilirsin! (İstersen Distilled Emotion ile Delirium ekle.)"
            if lang == "tr"
            else "Clean modifiers — safe to run in your Atlas Map Device! (Optionally instill with Distilled Emotions for extra loot.)"
        )

    drop_txt = f"+{item.waystone_drop_chance}%" if item.waystone_drop_chance is not None else "—"
    summary = (
        f"Kademe: T{item.waystone_tier or '?'} • Waystone Düşme: {drop_txt} • Mod Sayısı: {len(item.explicits)}"
        if lang == "tr"
        else f"Tier: T{item.waystone_tier or '?'} • Waystone Drop: {drop_txt} • Mods: {len(item.explicits)}"
    )
    report = Poe2WaystoneReport(
        tier=item.waystone_tier,
        drop_chance=item.waystone_drop_chance,
        danger_level=danger,
        dangerous_mods=deadly + cautions,
        summary=summary,
        recommendation=rec,
    )
    return Poe2EvaluationResult(
        item=item,
        build_name=build.name if build else "Path of Exile 2",
        verdict=verdict,
        score=0.0 if deadly else (60.0 if cautions else 95.0),
        headline=headline,
        waystone_report=report,
        reasons=[rec],
        trade_search_url=build_poe2_trade_url(item, league=league),
        lang=lang,
    )


def _salvage_vs_disenchant_tip(item: Poe2Item, lang: str = "en") -> str:
    """Beginner-proof town disposition rule: Salvage Bench vs Disenchant vs Vendor."""
    if item.quality > 0 or item.sockets_total > 0:
        if lang == "tr":
            return (
                f"SALVAGE BENCH: Üzerinde +%d kalite / %d soket var — Demirci yanındaki Salvage Bench'te parçala "
                "(Armourer's Scrap / Whetstone / Artificer Shard verir)!" % (item.quality, item.sockets_total)
            )
        return (
            f"SALVAGE BENCH: Has +{item.quality}% Quality / {item.sockets_total} Socket(s) — Salvage at the "
            "Salvage Bench for Scraps / Whetstones / Artificer's Shards!"
        )
    if item.rarity in ("rare", "unique"):
        if lang == "tr":
            return "DISENCHANT: Şehirdeki NPC'de Disenchant yaparak Regal Shard (Unique ise Chance Shard) kazan, ya da Altına sat."
        return "DISENCHANT: Disenchant at town NPC for Regal Shards (or Chance Shards for junk Uniques), or sell for Gold."
    if lang == "tr":
        return "SAT / BIRAK: Kalite veya soket yoksa satıcıya Altın için satabilirsin."
    return "SELL / DROP: No quality or sockets — sell for Gold or leave on the ground."


def _build_craft_plan(
    item: Poe2Item,
    slot_target: Poe2SlotTarget | None,
    build: Poe2BuildProfile | None,
    matched_keys: set[str],
    lang: str = "en",
) -> list[Poe2CraftStep]:
    """Generate safe, permanent-craft PoE 2 steps respecting No-Scouring & Open Prefix/Suffix slots."""
    steps: list[Poe2CraftStep] = []
    if item.is_corrupted or item.is_mirrored:
        steps.append(
            Poe2CraftStep(
                action="STOP",
                currency="Corrupted" if item.is_corrupted else "Mirrored",
                instruction=(
                    "Eşya Corrupted/Mirrored durumda — artık hiçbir Orb veya soket değiştirilemez."
                    if lang == "tr"
                    else "Item is Corrupted/Mirrored — no further crafting orbs or sockets can be applied."
                ),
            )
        )
        return steps

    missing_mods: list[Poe2ModPriority] = []
    if slot_target is not None:
        missing_mods = [m for m in slot_target.mods if m.key not in matched_keys]

    # 1. Normal base -> Transmute + Augment (or Essence)
    if item.rarity == "normal":
        steps.append(
            Poe2CraftStep(
                action="TRANSMUTE",
                currency="Orb of Transmutation / Essence",
                instruction=(
                    "Beyaz (Normal) taban: Önce Transmutation + Augmentation (yüksek iLvl ise Greater/Perfect) veya hedef mod için doğrudan Essence bas."
                    if lang == "tr"
                    else "Normal base: Use Transmutation + Augmentation (Greater/Perfect on high iLvl) or an Essence to guarantee a core mod."
                ),
            )
        )
    # 2. Magic -> Augment (if 1 mod) -> Regal / Greater Essence
    elif item.rarity == "magic":
        if len(item.explicits) < 2:
            steps.append(
                Poe2CraftStep(
                    action="AUGMENT",
                    currency="Orb of Augmentation",
                    instruction=(
                        "Mavi eşyada 1 boş yuva var: Regal basmadan önce Orb of Augmentation ile 2. modu aç."
                        if lang == "tr"
                        else "Magic item has 1 open slot: Apply Orb of Augmentation before using a Regal Orb."
                    ),
                )
            )
        steps.append(
            Poe2CraftStep(
                action="REGAL",
                currency="Regal Orb / Greater Essence",
                instruction=(
                    "İki stat da iyiyse Regal Orb (veya hedef stat garantisi için Greater Essence) ile Sarı (Rare) yap."
                    if lang == "tr"
                    else "If both mods hit, upgrade to Rare with a Regal Orb (or Greater Essence to guarantee a 3rd target mod)."
                ),
            )
        )
    # 3. Rare -> Check Open Prefix / Suffix before slamming Exalted Orbs!
    elif item.rarity == "rare":
        op = item.open_prefixes
        os_ = item.open_suffixes
        missing_pre = [m.display_name for m in missing_mods if m.affix_kind == "prefix"]
        missing_suf = [m.display_name for m in missing_mods if m.affix_kind == "suffix"]

        if op is not None and os_ is not None:
            if op > 0 or os_ > 0:
                slot_info = (
                    f"Açık yuva: {op} Prefix / {os_} Suffix"
                    if lang == "tr"
                    else f"Open slots: {op} Prefix / {os_} Suffix"
                )
                warn = ""
                if missing_pre and op == 0:
                    warn = (
                        f" (DİKKAT: Prefix yuvaları 3/3 DOLU — Exalt sadece Suffix getirebilir, {', '.join(missing_pre[:2])} gelmez!)"
                        if lang == "tr"
                        else f" (WARNING: Prefixes 3/3 FULL — Exalted Orb can ONLY hit Suffixes, cannot roll {', '.join(missing_pre[:2])}!)"
                    )
                elif missing_suf and os_ == 0:
                    warn = (
                        f" (DİKKAT: Suffix yuvaları 3/3 DOLU — Exalt sadece Prefix getirebilir, {', '.join(missing_suf[:2])} gelmez!)"
                        if lang == "tr"
                        else f" (WARNING: Suffixes 3/3 FULL — Exalted Orb can ONLY hit Prefixes, cannot roll {', '.join(missing_suf[:2])}!)"
                    )
                steps.append(
                    Poe2CraftStep(
                        action="EXALT",
                        currency="Exalted Orb" + (" (+ Omen)" if (op > 0 and os_ > 0) else ""),
                        instruction=(
                            f"{slot_info} — Exalted Orb ile boş yuvayı doldurabilirsin{warn}. (PoE 2'de Scouring yok, pahalı craft'ta önce Omen kullan!)"
                            if lang == "tr"
                            else f"{slot_info} — Slam Exalted Orb to fill open affix{warn}. (No Scouring Orb in PoE 2 — use Omens on high-value crafts!)"
                        ),
                    )
                )
            else:
                steps.append(
                    Poe2CraftStep(
                        action="OMEN",
                        currency="Omen + Chaos / Annulment",
                        instruction=(
                            "Tüm 6 yuva (3 Prefix / 3 Suffix) dolu! Rastgele Chaos basmadan önce Ritual Omen ile kötü modu hedefle."
                            if lang == "tr"
                            else "All 6 mod slots (3P/3S) are FULL! Use Ritual Omens to steer Chaos/Annulment safely instead of blind slamming."
                        ),
                    )
                )

    # 4. Sockets (Artificer's Orb + Recommended Runes / Soul Cores)
    max_socks = 2 if item.slot in ("body_armour", "weapon") else (1 if item.slot in ("helmet", "gloves", "boots", "shield", "focus", "sceptre") else 0)
    if max_socks > 0 and (item.sockets_total < max_socks or item.sockets_filled < max_socks):
        runes = ", ".join(slot_target.recommended_runes) if (slot_target and slot_target.recommended_runes) else (
            "Direnç Rune / Iron Rune / Soul Core" if lang == "tr" else "Resistance Rune / Iron Rune / Soul Core"
        )
        steps.append(
            Poe2CraftStep(
                action="SOCKET",
                currency="Artificer's Orb + Rune / Soul Core",
                instruction=(
                    f"Artificer's Orb ile {max_socks} sokete tamamla ve içine [{runes}] tak."
                    if lang == "tr"
                    else f"Add sockets to {max_socks} with Artificer's Orb, then socket [{runes}]."
                ),
            )
        )

    # 5. Quality (Armourer's Scrap / Blacksmith's Whetstone / Arcanist's Etcher / Catalysts)
    if item.quality < 20 and item.slot in ("helmet", "body_armour", "gloves", "boots", "shield", "weapon", "sceptre", "focus"):
        qual_cur = "Blacksmith's Whetstone / Arcanist's Etcher" if item.slot in ("weapon", "sceptre", "focus") else "Armourer's Scrap"
        steps.append(
            Poe2CraftStep(
                action="QUALITY",
                currency=qual_cur,
                instruction=(
                    f"Kaliteyi +%d%% → +20%% yap ({qual_cur})." % item.quality
                    if lang == "tr"
                    else f"Raise Quality from +{item.quality}% to +20% using {qual_cur}."
                ),
            )
        )

    # 6. Amulet Anoint (Distilled Emotions)
    if item.slot == "amulet" and not item.enchants and build and build.anoint_notable:
        emo = " + ".join(build.anoint_emotions) if build.anoint_emotions else "3x Distilled Emotions"
        steps.append(
            Poe2CraftStep(
                action="ANOINT",
                currency=emo,
                instruction=(
                    f"Kolyende Anoint yok! [{emo}] ile '{build.anoint_notable}' pasifini bas."
                    if lang == "tr"
                    else f"Amulet has no Anoint! Instill '{build.anoint_notable}' using [{emo}]."
                ),
            )
        )

    return steps


def evaluate_poe2_item(
    item: Poe2Item,
    build: Poe2BuildProfile | None = None,
    lang: str = "en",
    league: str = "Standard",
    other_builds: list[Poe2BuildProfile] | None = None,
    equipped_item: Poe2Item | None = None,
    economy: Poe2EconomySnapshot | None = None,
) -> Poe2EvaluationResult:
    """Evaluate any Path of Exile 2 clipboard item against a Poe2BuildProfile."""
    if item.is_waystone:
        return evaluate_poe2_waystone(item, build=build, lang=lang, league=league)

    trade_url = build_poe2_trade_url(item, league=league)
    trade_alert = evaluate_poe2_trade_value(item, lang=lang)
    price_entry = economy.lookup(item.name or item.base_type, gem_level=item.item_level) if economy is not None else None
    if price_entry is None and economy is not None and item.base_type and item.base_type != item.name:
        price_entry = economy.lookup(item.base_type, gem_level=item.item_level)
    market_price_text = price_entry.format_price(lang) if price_entry is not None else ""

    if item.rarity in ("currency", "gem", "quest") or item.slot in ("currency", "gem", "tablet", "relic"):
        headline = (
            f"{item.name} — {poe2_slot_label(item.slot, lang)}"
            if item.name != item.base_type
            else item.name
        )
        cur_verdict = "TRADE" if (price_entry is not None and price_entry.exalted_value >= 15.0) else "INFO"
        if price_entry is not None:
            headline = f"{item.name} • {market_price_text}"
        return Poe2EvaluationResult(
            item=item,
            build_name=build.name if build else "Path of Exile 2",
            verdict=cur_verdict,
            score=85.0 if cur_verdict == "TRADE" else 50.0,
            headline=headline,
            trade_search_url=trade_url,
            market_price_text=market_price_text,
            reasons=[
                "Canlı poe.ninja piyasa fiyatı bulundu!" if (price_entry is not None and lang == "tr")
                else ("Live poe.ninja market price matched!" if price_entry is not None else (
                    "Craft / Gem / Atlas eşyası okundu." if lang == "tr" else "Currency / Gem / Atlas item inspected."
                ))
            ],
            lang=lang,
        )

    slot_target: Poe2SlotTarget | None = build.slots.get(item.slot) if build else None
    salvage_tip = _salvage_vs_disenchant_tip(item, lang=lang)

    # Target summary text for overlay card
    target_summary = ""
    if slot_target is not None:
        bits: list[str] = []
        if slot_target.preferred_uniques:
            bits.append(("Hedef Unique: " if lang == "tr" else "Target Unique: ") + ", ".join(slot_target.preferred_uniques))
        if slot_target.mods:
            bits.append(
                ("Aranan Statlar: " if lang == "tr" else "Priority Mods: ")
                + ", ".join(m.display_name for m in slot_target.mods[:5])
            )
        if slot_target.recommended_runes:
            bits.append(("Rune/Core: " if lang == "tr" else "Runes/Cores: ") + ", ".join(slot_target.recommended_runes))
        target_summary = " • ".join(bits)

    # Check exact target Unique match
    if item.rarity == "unique" and slot_target is not None:
        item_name_l = item.name.lower()
        for pu in slot_target.preferred_uniques:
            if pu.lower() in item_name_l or item_name_l in pu.lower():
                craft_steps = _build_craft_plan(item, slot_target, build, set(), lang=lang)
                return Poe2EvaluationResult(
                    item=item,
                    build_name=build.name if build else "Path of Exile 2",
                    verdict="KEEP",
                    score=100.0,
                    headline=(
                        f"HEDEF UNIQUE EŞLEŞTİ: {item.name}"
                        if lang == "tr"
                        else f"TARGET BUILD UNIQUE: {item.name}"
                    ),
                    matched_mods=[Poe2MatchedMod(mod=m, matched=True, priority="core") for m in item.explicits[:6]],
                    craft_steps=craft_steps,
                    trade_alert=trade_alert,
                    slot_target_summary=target_summary,
                    reasons=[
                        f"{build.name} build'i için hedef Unique!"
                        if (lang == "tr" and build)
                        else f"Core target Unique for {build.name if build else 'build'}!"
                    ],
                    trade_search_url=trade_url,
                    lang=lang,
                )

    # Score explicit + implicit mods against build slot priorities
    prio_map: dict[str, Poe2ModPriority] = {}
    if slot_target is not None:
        for mp in slot_target.mods:
            prio_map[mp.key] = mp

    matched_list: list[Poe2MatchedMod] = []
    matched_keys: set[str] = set()
    score = 0.0
    core_hits = 0
    high_hits = 0

    for mod in item.explicits + item.implicits:
        mp = prio_map.get(mod.canonical_key)
        # Allow any elemental resistance to satisfy generic 'elemental_resistances' or specific res priority
        if mp is None and mod.canonical_key in ("fire_resistance", "cold_resistance", "lightning_resistance", "all_elemental_resistances"):
            mp = prio_map.get("all_elemental_resistances") or prio_map.get("elemental_resistances")
        if mp is not None:
            matched_keys.add(mp.key)
            matched_list.append(Poe2MatchedMod(mod=mod, matched=True, priority=mp.priority))
            if mp.priority == "core":
                score += 34.0
                core_hits += 1
            elif mp.priority == "high":
                score += 22.0
                high_hits += 1
            else:
                score += 12.0
            # Bonus for Tier 1 / Tier 2 rolls
            if mod.tier is not None and mod.tier <= 2:
                score += 8.0
        else:
            matched_list.append(Poe2MatchedMod(mod=mod, matched=False, priority=None))

    # High-DPS weapon bonus even if flat/percent mod text differs
    if item.slot == "weapon" and item.total_dps and item.total_dps >= 300:
        score += 15.0

    score = min(100.0, round(score, 1))
    total_hits = core_hits + high_hits
    craft_steps = _build_craft_plan(item, slot_target, build, matched_keys, lang=lang)

    reasons: list[str] = []
    if item.item_level is not None and build is not None and item.item_level < build.min_item_level:
        reasons.append(
            f"Item Level ({item.item_level}) build hedefinden ({build.min_item_level}) düşük."
            if lang == "tr"
            else f"Item Level ({item.item_level}) is below build target ({build.min_item_level})."
        )
    if item.prefixes_count is not None and item.suffixes_count is not None and item.rarity in ("magic", "rare"):
        est_tag = "" if item.has_advanced_info else (" (tahmini — tam bilgi için Ctrl+Alt+C)" if lang == "tr" else " (est. — use Ctrl+Alt+C for exact tiers)")
        reasons.append(
            f"Yuva Durumu: {item.prefixes_count}/{item.max_affixes_per_side} Prefix • {item.suffixes_count}/{item.max_affixes_per_side} Suffix{est_tag}"
            if lang == "tr"
            else f"Affix Slots: {item.prefixes_count}/{item.max_affixes_per_side} Prefix • {item.suffixes_count}/{item.max_affixes_per_side} Suffix{est_tag}"
        )

    # Determine Verdict
    if score >= 62.0 or (core_hits >= 2) or (core_hits >= 1 and high_hits >= 2):
        verdict = "KEEP"
        headline = (
            f"{poe2_slot_label(item.slot, 'tr')} için güçlü eşleşme ({total_hits} ana stat)"
            if lang == "tr"
            else f"Strong match for {poe2_slot_label(item.slot, 'en')} ({total_hits} priority mods)"
        )
    elif (
        not item.is_corrupted
        and (
            (item.rarity == "magic" and (core_hits >= 1 or total_hits >= 2))
            or (item.rarity == "rare" and score >= 34.0 and ((item.open_prefixes or 0) > 0 or (item.open_suffixes or 0) > 0))
            or (item.rarity == "normal" and item.item_level is not None and item.item_level >= (build.min_item_level if build else 70))
        )
    ):
        verdict = "CRAFT"
        headline = (
            f"CRAFT ADAYI ({poe2_slot_label(item.slot, 'tr')} — boş affix yuvası mevcut)"
            if lang == "tr"
            else f"CRAFT CANDIDATE ({poe2_slot_label(item.slot, 'en')} — open affix slot available)"
        )
    elif trade_alert is not None:
        verdict = "TRADE"
        headline = (
            "Kendi build'ine uymuyor AMA TİCARETTE DEĞERLİ!"
            if lang == "tr"
            else "Off-build for you — BUT HIGH TRADE VALUE!"
        )
    elif item.quality > 0 or item.sockets_total > 0:
        verdict = "SALVAGE_BENCH"
        headline = (
            "Build'e uygun değil → Salvage Bench'te parçala!"
            if lang == "tr"
            else "Off-build → Salvage at Salvage Bench for currency!"
        )
    elif item.rarity in ("rare", "unique"):
        verdict = "DISENCHANT"
        headline = (
            "Build'e uygun değil → Disenchant (Regal/Chance Shard) veya sat"
            if lang == "tr"
            else "Off-build → Disenchant for Shards or sell for Gold"
        )
    else:
        verdict = "VENDOR"
        headline = (
            "Build için zayıf eşya"
            if lang == "tr"
            else "Low value for active build"
        )

    # Compare against recorded equipped gear for the same slot (Upgrade Protection)
    upgrade_cmp: Poe2UpgradeComparison | None = None
    if equipped_item is not None and not item.is_waystone:
        upgrade_cmp = compare_poe2_items(item, equipped_item, build=build, lang=lang)
        if upgrade_cmp.status == "UPGRADE" and verdict in ("SALVAGE_BENCH", "DISENCHANT", "VENDOR"):
            verdict = "KEEP"
            headline = (
                f"YÜKSELTME: {upgrade_cmp.summary}"
                if lang == "tr"
                else f"UPGRADE: {upgrade_cmp.summary}"
            )
            reasons.insert(0, upgrade_cmp.summary)

    # Cross-build Alt-Build Matcher when item is off-build for the active character
    alt_match_label = ""
    if other_builds and verdict not in ("KEEP", "INFO", "WAYSTONE_OK", "WAYSTONE_DANGER"):
        best_alt_score = 0.0
        best_alt_name = ""
        for ob in other_builds:
            if build is not None and ob.id == build.id:
                continue
            ob_ev = evaluate_poe2_item(item, build=ob, lang=lang, league=league, other_builds=None)
            if ob_ev.verdict == "KEEP" and ob_ev.score >= max(65.0, best_alt_score):
                best_alt_score = ob_ev.score
                best_alt_name = ob.name
        if best_alt_name:
            alt_match_label = (
                f"Alt Build Uyumu: {best_alt_name}" if lang == "tr" else f"Alt Build Match: {best_alt_name}"
            )
            reasons.append(
                f"Diğer kayıtlı PoE 2 build'in ({best_alt_name}) için güçlü eşya — parçalamadan sandığa at!"
                if lang == "tr"
                else f"Strong match for your other saved PoE 2 build ({best_alt_name}) — stash before salvaging!"
            )

    omen_recipe = (
        advise_poe2_omen_craft(item, build=build, economy=economy, lang=lang)
        if verdict in ("KEEP", "CRAFT")
        else None
    )

    return Poe2EvaluationResult(
        item=item,
        build_name=build.name if build else "Path of Exile 2",
        verdict=verdict,
        score=score,
        headline=headline,
        matched_mods=matched_list,
        craft_steps=craft_steps if verdict in ("KEEP", "CRAFT") else [],
        salvage_tip=salvage_tip,
        trade_alert=trade_alert,
        slot_target_summary=target_summary,
        reasons=reasons,
        trade_search_url=trade_url,
        alt_match_label=alt_match_label,
        upgrade_comparison=upgrade_cmp,
        market_price_text=market_price_text,
        omen_recipe=omen_recipe,
        lang=lang,
    )


@dataclass
class Poe2SurvivalReport:
    is_ele_capped: bool
    is_chaos_safe: bool
    is_spirit_ok: bool
    is_attrs_ok: bool
    recommendations: list[str] = field(default_factory=list)


def check_poe2_survival_caps(
    fire_res: float,
    cold_res: float,
    lightning_res: float,
    chaos_res: float,
    spirit_used: int = 0,
    spirit_avail: int = 100,
    str_have: int = 0,
    dex_have: int = 0,
    int_have: int = 0,
    target_str: int = 0,
    target_dex: int = 0,
    target_int: int = 0,
    lang: str = "en",
) -> Poe2SurvivalReport:
    """Check PoE 2 75% Elemental Caps, Chaos Res, Spirit reservation budget, and STR/DEX/INT requirements."""
    recs: list[str] = []
    ele_gaps: list[str] = []
    for name_en, name_tr, val in (
        ("Fire", "Ateş", fire_res),
        ("Cold", "Buz", cold_res),
        ("Lightning", "Yıldırım", lightning_res),
    ):
        if val < 75.0:
            gap = round(75.0 - val, 1)
            ele_gaps.append(f"{name_tr if lang == 'tr' else name_en} ({val:.0f}% / -{gap:g}%)")

    is_ele_capped = not ele_gaps
    if ele_gaps:
        if lang == "tr":
            recs.append(
                f"Element direnci %75 sınırının altında: {', '.join(ele_gaps)}. "
                "Çözüm: Artificer's Orb ile zırha soket açıp direnç Rune'u tak, Act 1–3 kalıcı direnç bosslarını kontrol et ve Yüzük/Kemer yükselt!"
            )
        else:
            recs.append(
                f"Elemental resistance below 75% cap: {', '.join(ele_gaps)}. "
                "Fix: Add armor sockets via Artificer's Orb + Resistance Runes, verify permanent Act 1–3 Resistance bosses, and upgrade Rings/Belt!"
            )
    else:
        recs.append(
            "Tüm Element Dirençleri (Ateş/Buz/Yıldırım) %75 sınırında — harika!"
            if lang == "tr"
            else "All Elemental Resistances (Fire/Cold/Lightning) capped at 75% — solid!"
        )

    is_chaos_safe = chaos_res >= 35.0
    if chaos_res < 35.0:
        if lang == "tr":
            recs.append(
                f"Chaos Direnci düşük (%{chaos_res:.0f} — endgame hedefi en az %40–%75). "
                "Yüzük/Kolye/Kemer'de Chaos Resistance veya zırhta Soul Core of Tacati (+Chaos Res) ekle!"
            )
        else:
            recs.append(
                f"Chaos Resistance is low ({chaos_res:.0f}% — endgame target 40%–75%). "
                "Add Chaos Res on Rings/Belt/Amulet or socket a Soul Core of Tacati (+Chaos Res)!"
            )
    else:
        recs.append(
            f"Chaos Direnci iyi durumda (%{chaos_res:.0f})."
            if lang == "tr"
            else f"Chaos Resistance looks healthy ({chaos_res:.0f}%)."
        )

    is_spirit_ok = spirit_avail >= spirit_used
    if not is_spirit_ok:
        deficit = spirit_used - spirit_avail
        if lang == "tr":
            recs.append(
                f"Spirit yetersiz! ({spirit_avail} mevcut / {spirit_used} gerekli — {deficit} eksik). "
                "Act 1 King in the Mists (+30), Act 3 Ignagduk (+30) ve Cruel/Interlude (+40) kampanya Spirit bosslarını aldığından emin ol; ayrıca Göğüslük veya Kolyede +Spirit ara!"
            )
        else:
            recs.append(
                f"Spirit deficit! ({spirit_avail} available / {spirit_used} required — {deficit} short). "
                "Verify you claimed Act 1 King in the Mists (+30), Act 3 Ignagduk (+30), & Cruel/Interlude (+40), or roll +Spirit on Body Armour/Amulet!"
            )

    attr_gaps: list[str] = []
    for lbl, have, need in (("STR", str_have, target_str), ("DEX", dex_have, target_dex), ("INT", int_have, target_int)):
        if need > 0 and have < need:
            attr_gaps.append(f"{lbl}: {have}/{need} (-{need - have})")
    is_attrs_ok = not attr_gaps
    if attr_gaps:
        if lang == "tr":
            recs.append(
                f"Yetenek/Ekipman Özellik (Attribute) eksiği: {', '.join(attr_gaps)}. "
                "Pasif Ağacındaki küçük +5 Attribute yol düğümlerini (Travel Nodes) eksik stat'a çevir!"
            )
        else:
            recs.append(
                f"Attribute requirement gap: {', '.join(attr_gaps)}. "
                "Respec small +5 Attribute travel nodes on your Passive Tree to fix cheaply!"
            )

    return Poe2SurvivalReport(
        is_ele_capped=is_ele_capped,
        is_chaos_safe=is_chaos_safe,
        is_spirit_ok=is_spirit_ok,
        is_attrs_ok=is_attrs_ok,
        recommendations=recs,
    )
