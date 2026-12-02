from __future__ import annotations

from typing import Any

import yaml

from d4companion.data import DlcConfig, lookup_dlc_unique, resolve_socket_recommendations

from .schema import BuildProfile

_SLOT_TO_D4LF = {
    "helm": "helm",
    "chest": "chest armor",
    "gloves": "gloves",
    "pants": "pants",
    "boots": "boots",
    "amulet": "amulet",
    "ring": "ring",
    "one_handed_weapon": "sword",
    "two_handed_weapon": "two-handed sword",
    "offhand": "focus",
}


def export_d4lf_yaml(build: BuildProfile, dlc_config: DlcConfig | None = None) -> str:
    """Export an active BuildProfile into a clean d4lf-style YAML loot filter profile."""
    eff_dlc = dlc_config or DlcConfig()
    affixes_blocks: list[dict[str, Any]] = []
    uniques_blocks: list[dict[str, Any]] = []

    for slot, rules in build.slots.items():
        item_type = _SLOT_TO_D4LF.get(slot, slot)
        aff_names = [a.display_name or a.key.replace("_", " ").title() for a in rules.affixes]
        if aff_names:
            affixes_blocks.append(
                {
                    f"{build.id}_{slot}": {
                        "itemType": [item_type],
                        "minPower": build.min_item_power,
                        "affixPool": [{"count": [{"name": a} for a in aff_names], "minCount": rules.min_matches_keep}],
                        "minGreaterAffixCount": rules.min_ga,
                    }
                }
            )
        for u in rules.preferred_uniques:
            u_adv = lookup_dlc_unique(u.name, eff_dlc)
            if u_adv is not None and not u_adv.is_owned:
                continue
            uniques_blocks.append({"aspect": u.name, "minPower": build.min_item_power})

    payload: dict[str, Any] = {
        "name": build.name,
        "class": build.class_name,
        "dlc_mode": eff_dlc.label("en"),
        "Affixes": affixes_blocks,
        "Uniques": uniques_blocks,
    }
    return yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)


def export_filter_checklist(
    build: BuildProfile,
    dlc_config: DlcConfig | None = None,
    lang: str = "en",
) -> str:
    """Export a clean human-readable in-game Loot Filter & Crafting checklist for the active build."""
    eff_dlc = dlc_config or DlcConfig()
    lines = [
        f"=== Diablo IV Loot Filter Checklist: {build.name} ({build.class_name}) ===",
        f"Mode: {eff_dlc.label(lang)} | Min Item Power: {build.min_item_power}",
        "",
    ]
    for slot, rules in build.slots.items():
        slot_lbl = slot.replace("_", " ").title()
        affs = ", ".join(a.display_name or a.key.replace("_", " ").title() for a in rules.affixes[:4])
        lines.append(f"[{slot_lbl}] Keep if >= {rules.min_matches_keep} of: {affs}")
        if rules.preferred_uniques:
            for u in rules.preferred_uniques:
                u_adv = lookup_dlc_unique(u.name, eff_dlc, lang=lang)
                if u_adv is not None and not u_adv.is_owned:
                    lines.append(f"  Unique: {u.name} [Requires DLC] -> Base Alt: {u_adv.alternative}")
                else:
                    lines.append(f"  Unique: {u.name}")
        if rules.preferred_aspects:
            lines.append(f"  Aspect: {', '.join(a.name for a in rules.preferred_aspects[:2])}")
        if rules.recommended_tempers:
            lines.append(f"  Tempers: {', '.join(rules.recommended_tempers)}")
        if rules.recommended_gems:
            gems, _ = resolve_socket_recommendations(
                rules.recommended_gems, slot=slot, class_name=build.class_name, owns_dlc=eff_dlc.vessel_of_hatred
            )
            lines.append(f"  Sockets: {', '.join(gems)}")
    return "\n".join(lines)
