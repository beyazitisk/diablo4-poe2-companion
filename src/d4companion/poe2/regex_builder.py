from __future__ import annotations

"""Build-Aware Path of Exile 2 Stash, Vendor, Waystone, Tablet & Relic Regex Generator.

Generates ultra-compact, collision-free regex strings strictly obeying Path of Exile 2's
250-character search bar limit (`Ctrl+F` inside Stash, Town Vendors, Waystone tab, and
Trial of the Sekhemas Relic locker).
"""

from dataclasses import dataclass, field
from typing import Literal

from d4companion.poe2.schema import Poe2BuildProfile

POE2_SEARCH_MAX_CHARS = 250

# Compact, collision-tested PoE 2 Waystone avoid-mod regex fragments:
# key -> (short_regex, label_en, label_tr, default_for_defense_layers)
WAYSTONE_AVOID_MODS: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "no_regen": ("annot reg", "No Life/Mana/ES Regen", "Can/Mana/ES Yenilenmesi Yok", ("all",)),
    "no_leech": ("not be lee", "Cannot Leech", "Leech Kapalı", ("life", "armour", "evasion")),
    "ele_pen": ("penetrat", "Monster Elemental Penetration", "Elemental Penetration", ("all",)),
    "minus_max_res": ("maximum pl", "-% Maximum Player Resistances", "-% Maksimum Direnç", ("all",)),
    "reflect": ("reflect", "Damage Reflect", "Hasar Yansıtma (Reflect)", ("all",)),
    "temp_chains": ("temporal c", "Temporal Chains Curse", "Temporal Chains Yavaşlatma", ("all",)),
    "ele_weakness": ("elemental w", "Elemental Weakness Curse", "Elemental Weakness Laneti", ()),
    "less_recovery": ("less recov", "Less Recovery Rate", "Düşük Yenilenme Hızı", ("es", "hybrid")),
    "monster_crit": ("extra dam.*cr", "Monster Crit Chance/Damage", "Yaratık Kritik Hasarı", ()),
    "burning_ground": ("burning gr", "Patches of Burning Ground", "Yanan Zemin (Burning Ground)", ()),
    "chilled_ground": ("chilled gr", "Patches of Chilled Ground", "Buzlu Zemin (Chilled Ground)", ()),
    "monster_es": ("extra max.*en", "Monsters Gain Extra ES", "Yaratıklara Ekstra ES", ()),
    "less_cdr": ("less coold", "Less Cooldown / Aura Effect", "Düşük Cooldown / Aura", ()),
    "reduced_flask": ("reduced fl", "Reduced Flask Charges", "Azaltılmış Flask Dolumu", ()),
}

# Precursor Tablet & Sekhema Relic compact regex presets
TABLET_PRESETS: dict[str, tuple[str, str, str]] = {
    "quant_rarity": ("quantity|rarity|pack size", "Loot Juice (Quantity / Rarity / Pack Size)", "Loot Juice (Miktar / Nadirlik / Pack Size)"),
    "breach": ("breach|splinter|clasped", "Breach Farming (Breaches / Splinters / Hands)", "Breach Farm (Breach / Splinter / Eller)"),
    "delirium": ("deliri|simulac|mirror|emotion", "Delirium / Distilled Emotions", "Delirium / Anoint Emotion Farm"),
    "ritual": ("ritual|omen|tribute|altar", "Ritual / Omens / Tribute", "Ritual / Omen / Tribute Farm"),
    "expedition": ("expedit|logbook|runic|remnant", "Expedition / Logbooks / Runic", "Expedition / Logbook Farm"),
    "boss_xp": ("map boss|irradiat|experience", "Map Boss & Irradiated XP", "Harita Boss & Irradiated XP"),
}

RELIC_PRESETS: dict[str, tuple[str, str, str]] = {
    "honour_safe": ("honour res|maximum hon|restore hon", "Safe Clear (Honour Res + Max Honour)", "Güvenli Bitiriş (Honour Res + Max Honour)"),
    "boss_killer": ("bosses take|reduced.*boss|merchant", "Boss Killer + Merchant Choices", "Boss Hasarı + Tüccar Seçenekleri"),
    "loot_relics": ("quantity of rel|sacred water|keys|fountain", "Relic Quant + Sacred Water + Keys", "Relic Miktarı + Sacred Water + Anahtar"),
    "movement": ("movement sp|dodge roll|trap", "Speedrun (Move Speed / Trap Mitigation)", "Hızlı Koşu (Hareket Hızı / Tuzak)"),
}


@dataclass(frozen=True)
class Poe2RegexResult:
    regex: str
    mode: Literal["waystone", "vendor", "tablet", "relic"]
    char_count: int
    max_chars: int = POE2_SEARCH_MAX_CHARS
    within_limit: bool = True
    summary_en: str = ""
    summary_tr: str = ""
    included_tokens: tuple[str, ...] = field(default_factory=tuple)

    def summary(self, lang: str = "en") -> str:
        return self.summary_tr if lang == "tr" else self.summary_en


def _tier_regex(min_tier: int) -> str:
    t = max(1, min(16, int(min_tier)))
    if t <= 1:
        return ""
    if t == 16:
        return '"tier: 16"'
    if t >= 10:
        lo = t - 10
        return f'"tier: 1[{lo}-6]"' if lo < 6 else '"tier: 16"'
    return f'"tier: ([{t}-9]|1[0-6])"'


def _drop_chance_regex(min_drop_pct: int) -> str:
    pct = max(0, int(min_drop_pct))
    if pct <= 0:
        return ""
    if pct >= 300:
        return '"drop.*\\+[3-9]\\d\\d%"'
    if pct >= 200:
        return '"drop.*\\+[2-9]\\d\\d%"'
    if pct >= 150:
        return '"drop.*\\+(1[5-9]\\d|[2-9]\\d\\d)%"'
    if pct >= 100:
        return '"drop.*\\+[1-9]\\d\\d%"'
    tens = pct // 10
    return f'"drop.*\\+([{tens}-9]\\d|[1-9]\\d\\d)%"'


def default_avoid_keys_for_build(profile: Poe2BuildProfile | None) -> list[str]:
    """Select the exact deadly Waystone mod keys matching the active build's defense layer & custom avoid list."""
    keys: list[str] = ["no_regen", "ele_pen", "minus_max_res", "reflect"]
    defense = (profile.defense_layer or "hybrid").strip().lower() if profile else "hybrid"
    for k, (_rx, _en, _tr, defs) in WAYSTONE_AVOID_MODS.items():
        if defense in defs and k not in keys:
            keys.append(k)
    if profile is not None:
        for custom in profile.avoid_waystone_mods:
            cl = custom.lower()
            if "leech" in cl and "no_leech" not in keys:
                keys.append("no_leech")
            elif "temporal" in cl and "temp_chains" not in keys:
                keys.append("temp_chains")
            elif "recovery" in cl and "less_recovery" not in keys:
                keys.append("less_recovery")
            elif "weakness" in cl and "ele_weakness" not in keys:
                keys.append("ele_weakness")
            elif "crit" in cl and "monster_crit" not in keys:
                keys.append("monster_crit")
    return keys


def build_waystone_regex(
    profile: Poe2BuildProfile | None = None,
    *,
    avoid_keys: list[str] | None = None,
    min_tier: int = 15,
    min_drop_chance: int = 0,
    require_uncorrupted: bool = False,
    highlight_rare_only: bool = False,
) -> Poe2RegexResult:
    """Build a <=250-char PoE 2 Waystone Stash Search regex excluding build-killing mods."""
    chosen = avoid_keys if avoid_keys is not None else default_avoid_keys_for_build(profile)
    neg_frags: list[str] = []
    for k in chosen:
        if k in WAYSTONE_AVOID_MODS:
            frag = WAYSTONE_AVOID_MODS[k][0]
            if frag not in neg_frags:
                neg_frags.append(frag)
    if require_uncorrupted and "corrupt" not in neg_frags:
        neg_frags.append("corrupt")

    parts: list[str] = []
    if neg_frags:
        parts.append('"!(' + "|".join(neg_frags) + ')"')
    t_rx = _tier_regex(min_tier)
    if t_rx:
        parts.append(t_rx)
    d_rx = _drop_chance_regex(min_drop_chance)
    if d_rx:
        parts.append(d_rx)
    if highlight_rare_only:
        parts.append('"rarity: r"')

    final = " ".join(parts).strip()
    # Respect PoE 2's strict 250-char limit by trimming optional tail fragments if ever exceeded
    while len(final) > POE2_SEARCH_MAX_CHARS and len(neg_frags) > 1:
        neg_frags.pop()
        parts[0] = '"!(' + "|".join(neg_frags) + ')"'
        final = " ".join(parts).strip()

    bname = profile.name if profile else "Generic PoE 2"
    return Poe2RegexResult(
        regex=final,
        mode="waystone",
        char_count=len(final),
        within_limit=len(final) <= POE2_SEARCH_MAX_CHARS,
        summary_en=f"Waystone Safe Regex for {bname}: T{min_tier}+, excludes {len(neg_frags)} deadly mod(s)"
        + (f", +{min_drop_chance}% drop" if min_drop_chance else ""),
        summary_tr=f"{bname} Güvenli Waystone Regex'i: T{min_tier}+, {len(neg_frags)} ölümcül modu eler"
        + (f", +%{min_drop_chance} drop" if min_drop_chance else ""),
        included_tokens=tuple(neg_frags),
    )


def build_vendor_sniper_regex(
    profile: Poe2BuildProfile | None = None,
    *,
    include_movement_speed: bool = True,
    include_sockets_quality: bool = True,
    include_spirit: bool = True,
    include_skill_levels: bool = True,
    include_resistances: bool = True,
) -> Poe2RegexResult:
    """Build a <=250-char PoE 2 Campaign/Town Vendor Sniper regex tailored to the active build."""
    tokens: list[str] = []
    if include_movement_speed:
        tokens.append("movement sp")
    if include_skill_levels:
        tokens.append("to level of all")
    if include_spirit:
        tokens.append("to spirit")
    if include_sockets_quality:
        tokens.append("sockets: s s")
        tokens.append("quality: \\+1")

    # Add build-specific offense/defense tokens
    if profile is not None:
        blob = f"{profile.name} {profile.class_name} {profile.ascendancy} {profile.description}".lower()
        slot_keys = {m.key for st in profile.slots.values() for m in st.mods if m.priority in ("core", "high")}
        if "lightning_damage" in slot_keys or "lightning" in blob or "spark" in blob:
            tokens.append("lightning dam")
        if "physical_damage" in slot_keys or "warrior" in blob or "bow" in blob:
            tokens.append("physical dam")
        if "spell_damage" in slot_keys or "cast_speed" in slot_keys or "sorceress" in blob:
            tokens.append("spell dam")
            tokens.append("cast speed")
        if "attack_speed" in slot_keys or "ranger" in blob or "monk" in blob:
            tokens.append("attack speed")
        if "minion_damage" in slot_keys or "level_all_minion_skills" in slot_keys:
            tokens.append("minion")
        if "maximum_energy_shield" in slot_keys or profile.defense_layer == "es":
            tokens.append("energy shield")
        elif "maximum_life" in slot_keys:
            tokens.append("maximum life")
    else:
        tokens.extend(["attack speed", "cast speed", "maximum life"])

    if include_resistances:
        tokens.append("to all elem")

    # Deduplicate cleanly while preserving priority order and <=250-char limit
    dedup: list[str] = []
    for tok in tokens:
        if tok not in dedup:
            cand = '"' + "|".join([*dedup, tok]) + '"'
            if len(cand) <= POE2_SEARCH_MAX_CHARS:
                dedup.append(tok)

    final = '"' + "|".join(dedup) + '"' if dedup else '"movement sp|to spirit"'
    bname = profile.name if profile else "Generic PoE 2"
    return Poe2RegexResult(
        regex=final,
        mode="vendor",
        char_count=len(final),
        within_limit=len(final) <= POE2_SEARCH_MAX_CHARS,
        summary_en=f"Town Vendor Sniper for {bname}: highlights {len(dedup)} build-priority mods & salvage items",
        summary_tr=f"{bname} Şehir Satıcı Avcısı: {len(dedup)} build öncelikli mod + Salvage eşyasını parlatır",
        included_tokens=tuple(dedup),
    )


def build_tablet_or_relic_regex(
    kind: Literal["tablet", "relic"],
    preset_keys: list[str],
) -> Poe2RegexResult:
    """Build a <=250-char Precursor Tablet or Trial of the Sekhemas Relic regex from selected presets."""
    table = TABLET_PRESETS if kind == "tablet" else RELIC_PRESETS
    frags: list[str] = []
    labels_en: list[str] = []
    labels_tr: list[str] = []
    for k in preset_keys:
        if k in table:
            rx, len_s, ltr_s = table[k]
            for piece in rx.split("|"):
                if piece not in frags:
                    cand = '"' + "|".join([*frags, piece]) + '"'
                    if len(cand) <= POE2_SEARCH_MAX_CHARS:
                        frags.append(piece)
            labels_en.append(len_s)
            labels_tr.append(ltr_s)

    if not frags:
        first_k = next(iter(table))
        rx, len_s, ltr_s = table[first_k]
        frags = rx.split("|")
        labels_en = [len_s]
        labels_tr = [ltr_s]

    final = '"' + "|".join(frags) + '"'
    return Poe2RegexResult(
        regex=final,
        mode=kind,
        char_count=len(final),
        within_limit=len(final) <= POE2_SEARCH_MAX_CHARS,
        summary_en=("Precursor Tablet: " if kind == "tablet" else "Sekhema Relic: ") + " + ".join(labels_en),
        summary_tr=("Precursor Tablet: " if kind == "tablet" else "Sekhema Relic: ") + " + ".join(labels_tr),
        included_tokens=tuple(frags),
    )
