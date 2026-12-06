from __future__ import annotations

import re
from typing import TYPE_CHECKING

from d4companion.models import Item

if TYPE_CHECKING:
    from d4companion.builds.evaluator import EvaluationResult
    from d4companion.builds.schema import BuildProfile

# High-value fast Nightmare Dungeon layouts (dense packs, low backtracking)
_TOP_TIER_DUNGEONS: set[str] = {
    "hoarfrost demise",
    "uldur's cave",
    "sirocco caverns",
    "domhainne tunnels",
    "blind burrows",
    "champions demise",
    "nostrava deepwood",
    "aldurwood",
    "mercy's reach",
    "guulrahn canals",
    "komdor temple",
    "fetid mausoleum",
    "maulwood",
    "sarat's lair",
    "earthen wound",
    "mariners' refuge",
    "vault of ink",
}

# Positive / bonus Nightmare Sigil affixes worth running immediately
_BONUS_SIGIL_MODS: tuple[tuple[str, str, str], ...] = (
    ("treasure breach", "Treasure Breach (massive Goblin / loot pinata!)", "Treasure Breach (devasa Goblin / ganimet yağmuru!)"),
    ("horadric strongroom", "Horadric Strongroom (high Obducite & Seasonal rewards)", "Horadric Strongroom (yüksek Obducite & Sezon ödülü)"),
    ("forgotten wisdom", "Forgotten Wisdom (huge bonus XP motes)", "Forgotten Wisdom (devasa ekstra XP)"),
    ("equipment delve", "Equipment Delve (extra Ancestral gear drops)", "Equipment Delve (ekstra Ancestral eşya düşüşü)"),
    ("obducite", "Bonus Obducite (Masterworking material boost)", "Ekstra Obducite (Masterworking materyali)"),
    ("extra shrines", "Extra Shrines (faster clear speed & XP)", "Ekstra Shrine (daha hızlı temizlik & XP)"),
    ("gold find", "Bonus Gold Find", "Ekstra Altın (Gold Find)"),
    ("escalating", "Escalating Nightmare (multi-stage high-reward chain)", "Escalating Nightmare (çok aşamalı yüksek ödüllü zincir)"),
)

# Tedious / dangerous Nightmare Sigil affixes that slow farming or kill builds
_BAD_SIGIL_MODS: tuple[tuple[str, str, str], ...] = (
    ("lightning storm", "Lightning Storm (forces constant stop-and-wait under dome)", "Lightning Storm (sürekli durup kubbe altında bekleme zorunluluğu)"),
    ("drifting shade", "Drifting Shade (chasing silence/daze orb slows speedfarm)", "Drifting Shade (peşinden gelen susturma/sersemletme küresi)"),
    ("stormbane's wrath", "Stormbane's Wrath (tracking pulse obelisk interrupts looting)", "Stormbane's Wrath (takip eden patlayıcı sütun ganimet almayı bozar)"),
    ("volcanic", "Volcanic (delayed floor explosions delay looting)", "Volcanic (gecikmeli yer patlamaları ganimet almayı yavaşlatır)"),
    ("resource burn", "Resource Burn (drains primary resource rapidly on hits)", "Resource Burn (darbe aldıkça ana kaynağını hızla tüketir)"),
    ("death pulse", "Death Pulse (post-death explosions punish melee builds)", "Death Pulse (ölüm sonrası patlamalar yakın dövüşü cezalandırır)"),
    ("potion breakers", "Potion Breakers (disables healing potions briefly)", "Potion Breakers (can iksirlerini geçici olarak kilitler)"),
    ("blood blister", "Blood Blister (must stop to pop blisters or take huge AoE)", "Blood Blister (patlatmazsan yüksek alan hasarı vurur)"),
    ("armor breakers", "Armor Breakers (shreds Armor cap in high Torment)", "Armor Breakers (yüksek Torment'ta Armor sınırını düşürür)"),
)


def is_nightmare_sigil(item: Item) -> bool:
    if item.slot == "nightmare_sigil":
        return True
    blob = f"{item.name} {item.item_type}".lower()
    if "nightmare sigil" in blob or "escalating sigil" in blob:
        return True
    if "sigil" in blob and any(
        k in " ".join(item.raw_ocr_lines).lower()
        for k in ("dungeon affixes", "nightmare dungeon", "revives", "activates a nightmare")
    ):
        return True
    return False


def evaluate_nightmare_sigil(
    item: Item,
    build: BuildProfile,
    lang: str = "en",
) -> EvaluationResult:
    """Evaluate a Diablo IV Nightmare Dungeon Sigil (good farm/bonus mods vs slow/cancer mods)."""
    from d4companion.builds.evaluator import EvaluationResult

    is_tr = lang == "tr"
    text_blob = " ".join(
        [item.name, item.item_type]
        + [a.raw_text for a in item.affixes]
        + list(item.raw_ocr_lines)
    ).lower()

    dungeon_hit = next((d for d in _TOP_TIER_DUNGEONS if d in text_blob), None)
    bonuses = [
        (tr_d if is_tr else en_d)
        for key, en_d, tr_d in _BONUS_SIGIL_MODS
        if key in text_blob
    ]
    bads = [
        (tr_d if is_tr else en_d)
        for key, en_d, tr_d in _BAD_SIGIL_MODS
        if key in text_blob
    ]

    reasons: list[str] = []
    if dungeon_hit:
        reasons.append(
            f"★ S/A-Seviye hızlı zindan: {dungeon_hit.title()}"
            if is_tr
            else f"★ S/A-Tier fast layout dungeon: {dungeon_hit.title()}"
        )
    for b in bonuses:
        reasons.append(f"✓ {b}")
    for bad in bads:
        reasons.append(f"⚠ {bad}")

    if bonuses and len(bads) <= 1:
        verdict = "KEEP"
        headline = (
            f"Yüksek ödüllü Nightmare Sigil ({len(bonuses)} bonus mod) — hemen koş!"
            if is_tr
            else f"High-reward Nightmare Sigil ({len(bonuses)} bonus mod) — run this!"
        )
    elif len(bads) >= 2:
        verdict = "SALVAGE"
        headline = (
            f"{len(bads)} adet sinir bozucu/yavaşlatıcı mod var — Sigil Powder için Occultist'te parçala."
            if is_tr
            else f"{len(bads)} slow/annoying dungeon affixes — salvage at Occultist for Sigil Powder."
        )
    elif len(bads) == 1 and not dungeon_hit:
        verdict = "SALVAGE"
        headline = (
            "Zaman kaybettiren mod içeriyor — daha temiz Sigil için parçalamak daha hızlı."
            if is_tr
            else "Has a slow/annoying affix — faster to salvage for Sigil Powder unless you need this dungeon."
        )
    else:
        verdict = "KEEP"
        headline = (
            "Temiz Nightmare Sigil (yavaşlatıcı mod yok) — rahatça koşulabilir."
            if is_tr
            else "Clean Nightmare Sigil (no annoying affixes) — smooth to run."
        )

    return EvaluationResult(
        verdict=verdict,  # type: ignore[arg-type]
        headline=headline,
        build_id=build.id,
        build_name=build.name,
        item_name=item.name or "NIGHTMARE SIGIL",
        slot="nightmare_sigil",
        rarity=item.rarity if item.rarity != "unknown" else "rare",
        stage=build.stage_label,
        reasons=reasons,
    )


def horadric_guard_notes(item: Item, lang: str = "en") -> list[str]:
    """Return Season 16 / Lord of Hatred Horadric Cube & Talisman trap warnings when applicable."""
    is_tr = lang == "tr"
    blob = " ".join(
        [item.name, item.item_type]
        + [a.raw_text for a in item.affixes]
        + ([item.aspect.text] if item.aspect else [])
        + list(item.raw_ocr_lines)
    ).lower()

    notes: list[str] = []
    is_horadric = "horadric" in blob
    is_jewelry = item.slot in ("ring", "amulet")
    is_talisman_piece = item.slot in ("talisman", "seal", "charm")

    if is_horadric and is_jewelry:
        notes.append(
            "✦ Horadric Takı Bonusu: Bu eşya Talisman Set sayacına +1 ekler (2pc/3pc seti erken açar). "
            "UYARI: Horadric Küp yeniden zarlama (reroll) tarifi takılarda çalışmaz — boşuna Set Charm harcama!"
            if is_tr
            else "✦ Horadric Jewelry Bonus: Counts as +1 toward a Talisman Set bonus (unlocks 2pc/3pc early). "
            "WARNING: Horadric Cube re-roll does NOT work on jewelry — don't waste Set Charms!"
        )
    elif is_horadric:
        notes.append(
            "⚠ Horadric Küp Uyarısı: Zaten Horadric olan bir eşyayı tekrar Küp'e atmak sadece değer aralığını yeniden zarlar (yeni set vermez)."
            if is_tr
            else "⚠ Horadric Cube Guard: Feeding an already-Horadric item back into the Cube ONLY rerolls its range (it will not change the set)."
        )
    elif is_talisman_piece:
        notes.append(
            "⚠ Horadric Transmutation Uyarısı: 5 Set Charm ile Legendary → Horadric dönüşümü RASTGELE bir set verir (hedef set garantilemez)."
            if is_tr
            else "⚠ Horadric Transmutation Guard: Spending 5 Set Charms to turn a Legendary Horadric rolls a RANDOM set — don't burn Charms expecting a guaranteed set."
        )

    # Detect explicit "+1 to ... Set" text on jewelry
    if is_jewelry and not is_horadric and re.search(r"set\s+bonus|talisman\s+set", blob):
        notes.append(
            "✦ Bu takı Talisman Set bonusu sayacını +1 artırır."
            if is_tr
            else "✦ This jewelry increases your active Talisman Set count by +1."
        )
    return notes
