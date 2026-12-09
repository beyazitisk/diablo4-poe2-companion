from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from d4companion.builds import (
    AffixPriority,
    BuildProfile,
    MercenarySpec,
    ParagonBoardSpec,
    ParagonBuildSpec,
    SkillAllocation,
    SkillBuildSpec,
    SlotRules,
    TalismanSpec,
    UniqueTarget,
    evaluate_item,
    is_mythic_unique,
)
from d4companion.data import DlcConfig, adapt_build_for_dlc
from d4companion.models import Affix, Item
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings


def _make_shadow_rogue_build() -> BuildProfile:
    return BuildProfile(
        id="rogue_shadow_test",
        name="Shadow Rogue Endgame",
        class_name="Rogue",
        min_item_power=750,
        slots={
            "helm": SlotRules(
                slot="helm",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("cooldown_reduction", "core", display_name="Cooldown Reduction"),
                    AffixPriority("to_shadow_imbuement", "core", display_name="to Shadow Imbuement"),
                    AffixPriority("maximum_life", "high", display_name="Maximum Life"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                ],
                recommended_tempers=["Maximum Life"],
                recommended_gems=["Cir", "Mot"],
                notes="Horadric Bonus: Aspect of Robustness",
            ),
            "chest": SlotRules(
                slot="chest",
                min_rarity="rare",
                min_matches_keep=3,
                preferred_uniques=[UniqueTarget(name="Shroud of False Death")],
                affixes=[
                    AffixPriority("armor", "core", display_name="Armor"),
                    AffixPriority("maximum_life", "core", display_name="Maximum Life"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                ],
                recommended_gems=["Moni", "Lac"],
                notes="Horadric Bonus: Aspect of Robustness",
            ),
            "two_handed_weapon": SlotRules(
                slot="two_handed_weapon",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("maximum_life", "core", display_name="Maximum Life"),
                    AffixPriority("damage_over_time", "core", display_name="Damage Over Time"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                    AffixPriority("all_damage_multiplier", "high", display_name="All Damage Multiplier"),
                ],
                recommended_tempers=["Imbuement Potency"],
            ),
            "one_handed_weapon": SlotRules(
                slot="one_handed_weapon",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("maximum_life", "core", display_name="Maximum Life"),
                    AffixPriority("damage_over_time", "core", display_name="Damage Over Time"),
                    AffixPriority("to_skills", "high", display_name="to Skills"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                ],
                recommended_tempers=["Imbuement Potency"],
            ),
            "gloves": SlotRules(
                slot="gloves",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("vulnerable_damage", "core", display_name="Vulnerable Damage"),
                    AffixPriority("damage_over_time", "core", display_name="Damage Over Time"),
                    AffixPriority("damage", "high", display_name="Damage"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                ],
            ),
            "ring": SlotRules(
                slot="ring",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("damage_over_time", "core", display_name="Damage Over Time"),
                    AffixPriority("vulnerable_damage", "core", display_name="Vulnerable Damage"),
                    AffixPriority("cooldown_reduction", "high", display_name="Cooldown Reduction"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                ],
            ),
            "amulet": SlotRules(
                slot="amulet",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("damage_over_time", "core", display_name="Damage Over Time"),
                    AffixPriority("vulnerable_damage", "core", display_name="Vulnerable Damage"),
                    AffixPriority("damage", "high", display_name="Damage"),
                    AffixPriority("to_all_skills", "high", display_name="to All Skills"),
                ],
            ),
        },
        skills=SkillBuildSpec(
            skill_bar=["Concealment", "Rapid Fire", "Shadow Clone", "Shadow Imbuement", "Dash", "Shadow Step"],
            allocations=[
                SkillAllocation(name="Shadow Imbuement", cluster="Imbuement", points=5, kind="active"),
                SkillAllocation(name="Rapid Fire", cluster="Core", points=5, kind="active"),
            ],
        ),
        paragon=ParagonBuildSpec(
            glyph_priority=["Exploit", "Combat", "Bane"],
            boards=[
                ParagonBoardSpec(index=1, board_id="Paragon_Rogue_00", name="Start", glyph="Exploit", allocated_indices=[10, 31, 52])
            ],
        ),
        mercenary=MercenarySpec(primary="Raheir", primary_skills=["Bastion"]),
        talisman=TalismanSpec(seal="Seal of Shadows", charms=["Charm A"], charm_sets=["Shadow Set"]),
    )


def test_semantic_skill_family_and_synergy_evaluation():
    build = _make_shadow_rogue_build()

    # 1. Cowl of the Nameless: +to Imbuement Skills semantically matches +to Shadow Imbuement!
    cowl = Item(
        name="COWL OF THE NAMELESS",
        rarity="unique",
        slot="helm",
        item_type="Unique Helm",
        item_power=850,
        affixes=[
            Affix("dexterity", "Dexterity", "+90 Dexterity", value=90.0),
            Affix("maximum_life", "Maximum Life", "+1040 Maximum Life", value=1040.0),
            Affix("to_imbuement_skills", "to Imbuement Skills", "+2 to Imbuement Skills", value=2.0),
            Affix("dodge_chance", "Dodge Chance", "+10% Dodge Chance", value=10.0, is_percent=True),
        ],
    )
    ev_cowl = evaluate_item(cowl, build, lang="tr", strictness="balanced")
    assert ev_cowl.verdict == "KEEP"
    assert len(ev_cowl.matched_affixes) == 3
    assert any(m.canonical_name == "to_imbuement_skills" for m in ev_cowl.matched_affixes)

    # 2. Skyhunter: 2 direct (All Damage Mult + DoT) + 2 synergy (Weapon Damage + to Rapid Fire [active skill!]) -> KEEP!
    skyhunter = Item(
        name="SKYHUNTER",
        rarity="unique",
        slot="two_handed_weapon",
        item_type="Unique Bow",
        item_power=850,
        affixes=[
            Affix("weapon_damage", "Weapon Damage", "+174 Weapon Damage", value=174.0),
            Affix("all_damage_multiplier", "All Damage Multiplier", "x14% All Damage Multiplier", value=14.0, is_percent=True, is_multiplicative=True),
            Affix("damage_over_time", "Damage Over Time", "+44% Damage Over Time", value=44.0, is_percent=True),
            Affix("to_rapid_fire", "to Rapid Fire", "+6 to Rapid Fire", value=6.0),
        ],
    )
    ev_sky_bal = evaluate_item(skyhunter, build, lang="tr", strictness="balanced")
    ev_sky_str = evaluate_item(skyhunter, build, lang="tr", strictness="strict")
    assert ev_sky_bal.verdict == "KEEP"
    assert len(ev_sky_bal.synergy_affixes) == 2
    assert ev_sky_str.verdict == "SALVAGE"  # strict mode demands exact 3/3

    # 3. Stone of Jordan: Dex + Vulnerable (direct) + to All Skills + Max Life (synergy) -> KEEP!
    soj = Item(
        name="STONE OF JORDAN",
        rarity="unique",
        slot="ring",
        item_type="Unique Ring",
        item_power=850,
        affixes=[
            Affix("resistance_to_all_elements", "Resistance to All Elements", "+118 Resistance to All Elements", value=118.0),
            Affix("dexterity", "Dexterity", "+92 Dexterity", value=92.0),
            Affix("maximum_life", "Maximum Life", "+1104 Maximum Life", value=1104.0),
            Affix("vulnerable_damage", "Vulnerable Damage", "+13% Vulnerable Damage", value=13.0, is_percent=True),
            Affix("to_all_skills", "to All Skills", "+2 to All Skills", value=2.0),
        ],
    )
    ev_soj = evaluate_item(soj, build, lang="tr", strictness="balanced")
    assert ev_soj.verdict == "KEEP"
    assert len(ev_soj.synergy_affixes) >= 2

    # 4. Gloves with Dex + Attack Speed + Shadow Damage Multiplier + Life on Hit -> ENCHANT (not harsh SALVAGE!)
    gloves = Item(
        name="NEUROTOXIC DOOM GAUNTLETS",
        rarity="legendary",
        slot="gloves",
        item_type="Legendary Gloves",
        item_power=850,
        affixes=[
            Affix("dexterity", "Dexterity", "+149 Dexterity", value=149.0),
            Affix("life_on_hit", "Life On Hit", "+261 Life On Hit", value=261.0),
            Affix("attack_speed", "Attack Speed", "+8.4% Attack Speed", value=8.4, is_percent=True),
            Affix("shadow_damage_multiplier", "Shadow Damage Multiplier", "x20% Shadow Damage Multiplier", value=20.0, is_percent=True),
        ],
    )
    ev_glv_bal = evaluate_item(gloves, build, lang="tr", strictness="balanced")
    ev_glv_rel = evaluate_item(gloves, build, lang="tr", strictness="relaxed")
    assert ev_glv_bal.verdict == "ENCHANT"
    assert ev_glv_bal.reroll_suggestion is not None and "Life On Hit" in ev_glv_bal.reroll_suggestion
    assert ev_glv_rel.verdict == "KEEP"

    # 5. Off-element garbage weapon stays SALVAGE in balanced & strict!
    junk_bow = Item(
        name="SIEGE BOW OF CORRUPTION",
        rarity="legendary",
        slot="two_handed_weapon",
        item_type="Legendary Bow",
        item_power=850,
        affixes=[
            Affix("weapon_damage", "Weapon Damage", "+170 Weapon Damage", value=170.0),
            Affix("life_on_hit", "Life On Hit", "+1454 Life On Hit", value=1454.0),
            Affix("physical_damage_multiplier", "Physical Damage Multiplier", "+14% Physical Damage Multiplier", value=14.0),
            Affix("resource_cost_reduction", "Resource Cost Reduction", "+12% Resource Cost Reduction", value=12.0),
        ],
    )
    assert evaluate_item(junk_bow, build, strictness="balanced").verdict == "SALVAGE"
    assert evaluate_item(junk_bow, build, strictness="strict").verdict == "SALVAGE"

    # 6. Already-rolled recommended Temper ('imbuement_potency') counts as direct match!
    tempered_dagger = Item(
        name="ROYAL BONEBLADE",
        rarity="legendary",
        slot="one_handed_weapon",
        item_type="Legendary Dagger",
        item_power=850,
        affixes=[
            Affix("dexterity", "Dexterity", "+133 Dexterity", value=133.0),
            Affix("damage_over_time", "Damage Over Time", "+25% Damage Over Time", value=25.0),
            Affix("imbuement_potency", "Imbuement Potency", "+9.5% Imbuement Potency", value=9.5),
        ],
    )
    ev_dag = evaluate_item(tempered_dagger, build, strictness="strict")
    assert ev_dag.verdict == "KEEP"
    assert any(m.canonical_name == "imbuement_potency" for m in ev_dag.matched_affixes)


def test_mythic_unique_and_upgrade_protection():
    build = _make_shadow_rogue_build()

    # Mythic Unique NEVER gets SALVAGE even in strict mode and even if slot wants another unique!
    assert is_mythic_unique("TYRAEL'S MIGHT", "unique")
    tyraels = Item(
        name="TYRAEL'S MIGHT",
        rarity="unique",
        slot="chest",
        item_type="Mythic Unique Chest Armor",
        item_power=800,
        affixes=[Affix("movement_speed", "Movement Speed", "+20% Movement Speed", value=20.0)],
    )
    ev_mythic = evaluate_item(tyraels, build, lang="tr", strictness="strict")
    assert ev_mythic.verdict == "KEEP"
    assert "Mythic" in ev_mythic.headline

    # Upgrade Protection: a candidate that beats equipped gear NEVER gets SALVAGE in balanced mode!
    weak_equipped = Item(
        name="OLD RING",
        rarity="legendary",
        slot="ring",
        item_type="Legendary Ring",
        item_power=750,
        is_equipped=True,
        affixes=[
            Affix("life_on_hit", "Life On Hit", "+50 Life On Hit", value=50.0),
            Affix("fire_resistance", "Fire Resistance", "+200 Fire Resistance", value=200.0),
            Affix("cold_resistance", "Cold Resistance", "+200 Cold Resistance", value=200.0),
        ],
    )
    better_candidate = Item(
        name="BETTER RING",
        rarity="legendary",
        slot="ring",
        item_type="Legendary Ring",
        item_power=825,
        affixes=[
            Affix("dexterity", "Dexterity", "+110 Dexterity", value=110.0),
            Affix("fire_resistance", "Fire Resistance", "+300 Fire Resistance", value=300.0),
            Affix("cold_resistance", "Cold Resistance", "+300 Cold Resistance", value=300.0),
            Affix("poison_resistance", "Poison Resistance", "+300 Poison Resistance", value=300.0),
        ],
    )
    # Without equipped reference, 1/4 matches -> SALVAGE
    assert evaluate_item(better_candidate, build, strictness="balanced").verdict == "SALVAGE"
    # With weaker equipped reference, it's an UPGRADE -> never SALVAGE!
    ev_upg = evaluate_item(better_candidate, build, equipped_item=weak_equipped, lang="tr", strictness="balanced")
    assert ev_upg.upgrade_comparison is not None and ev_upg.upgrade_comparison.status == "UPGRADE"
    assert ev_upg.verdict in ("KEEP", "ENCHANT")


def test_real_no_dlc_build_converter_and_badges():
    build = _make_shadow_rogue_build()
    orig_helm_gems = list(build.slots["helm"].recommended_gems)
    orig_chest_uniques = list(build.slots["chest"].preferred_uniques)

    # 1. No-DLC adaptation converts Runes -> Base-Game Gems, removes VoH Shroud of False Death,
    #    strips Horadric Bonus notes, and hides Mercenary & Talisman non-destructively!
    adapted, info = adapt_build_for_dlc(build, DlcConfig(False, False), lang="tr")
    assert info.badge_kind == "adapted_base"
    assert "Temel Oyuna Uyarlandı" in info.badge_text
    assert len(info.changes) >= 4
    assert adapted.slots["chest"].preferred_uniques == []
    assert "Shroud of False Death" in (adapted.slots["chest"].notes or "")
    assert all("cir" not in g.lower() and "mot" not in g.lower() for g in adapted.slots["helm"].recommended_gems)
    assert adapted.slots["helm"].notes is None
    assert adapted.mercenary is None
    assert adapted.talisman is None
    # Original build MUST stay untouched!
    assert build.slots["helm"].recommended_gems == orig_helm_gems
    assert build.slots["chest"].preferred_uniques == orig_chest_uniques
    assert build.mercenary is not None and build.talisman is not None

    # 2. Pure Base-Game build gets 'native_base' green badge
    clean_base = BuildProfile(
        id="pure_base",
        name="Pure Base Rogue",
        class_name="Rogue",
        slots={"helm": SlotRules(slot="helm", recommended_gems=["Grand Emerald"])},
    )
    _, info_clean = adapt_build_for_dlc(clean_base, DlcConfig(False, False), lang="tr")
    assert info_clean.badge_kind == "native_base"
    assert "%100 Temel Oyun" in info_clean.badge_text

    # 3. DLC-locked skill (Dance of Knives) gets 'skill_blocked' warning badge
    dok_build = BuildProfile(
        id="dok_rogue",
        name="Dance of Knives Rogue",
        class_name="Rogue",
        skills=SkillBuildSpec(skill_bar=["Dance of Knives", "Shadow Imbuement"]),
    )
    _, info_dok = adapt_build_for_dlc(dok_build, DlcConfig(False, False), lang="tr")
    assert info_dok.badge_kind == "skill_blocked"
    assert "Dance of Knives" in info_dok.blocked_items

    # 4. Both DLCs owned -> 'dlc_owned' badge, zero changes
    _, info_all = adapt_build_for_dlc(build, DlcConfig(True, True), lang="tr")
    assert info_all.badge_kind == "dlc_owned"
    assert info_all.changes == []


def test_compact_overlay_3tab_control_center_and_settings(tmp_path: Path):
    # 1. UserSettings persists loot_strictness & overlay_compact_mode
    sp = tmp_path / "user_settings.json"
    st = UserSettings(loot_strictness="relaxed", overlay_compact_mode=False)
    st.save(sp)
    reloaded = UserSettings.load(sp)
    assert reloaded.loot_strictness == "relaxed"
    assert reloaded.overlay_compact_mode is False

    app = QApplication.instance() or QApplication([])
    build = _make_shadow_rogue_build()
    adapted, adapt_info = adapt_build_for_dlc(build, DlcConfig(False, False), lang="tr")

    # 2. Compact vs Detailed OverlayCard rendering
    card = OverlayCard(hotkey_label="F2", lang="tr", compact_mode=True)
    skyhunter = Item(
        name="SKYHUNTER",
        rarity="unique",
        slot="two_handed_weapon",
        item_type="Unique Bow",
        item_power=850,
        affixes=[
            Affix("weapon_damage", "Weapon Damage", "+174 Weapon Damage", value=174.0),
            Affix("all_damage_multiplier", "All Damage Multiplier", "x14% All Damage Multiplier", value=14.0),
            Affix("damage_over_time", "Damage Over Time", "+44% Damage Over Time", value=44.0),
            Affix("to_rapid_fire", "to Rapid Fire", "+6 to Rapid Fire", value=6.0),
        ],
    )
    ev = evaluate_item(skyhunter, adapted, lang="tr", strictness="balanced")
    compact_html = card.render_evaluation_html(ev, elapsed_ms=55.0)
    detailed_html = card.render_evaluation_html(ev, elapsed_ms=55.0, compact=False)
    assert "SKYHUNTER" in compact_html
    assert "(Yararlı)" in compact_html  # amber synergy label shown
    assert len(compact_html) < len(detailed_html)  # compact omits verbose walls
    card.close()

    # 3. Simplified 3-tab D4 ControlCenterDialog renders cleanly & exposes strictness + DLC badge + secondary tools
    strict_hits: list[str] = []
    compact_hits: list[bool] = []
    cc = ControlCenterDialog(
        builds_dir=tmp_path,
        active_build=adapted,
        dlc_config=DlcConfig(False, False),
        dlc_adaptation=adapt_info,
        progress=ProgressStore(tmp_path / "prog.json"),
        ledger=GearLedger(tmp_path / "gear.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        loot_strictness="balanced",
        overlay_compact_mode=True,
        on_set_strictness=strict_hits.append,
        on_toggle_overlay_compact=compact_hits.append,
    )
    assert len(cc._nav_buttons) == 3  # Clean 3-tab D4 sidebar!
    assert cc._stack.count() == 3
    for idx in range(6):  # Safe bounds clamp for legacy callers
        cc._switch_page(idx)
    assert hasattr(cc, "_strictness_cb")
    assert hasattr(cc, "_cap_out")
    assert hasattr(cc, "_boss_mat_spins")
    cc._strictness_cb.setCurrentIndex(0)  # switch to 'relaxed'
    app.processEvents()
    assert strict_hits == ["relaxed"]
    cc.close()
