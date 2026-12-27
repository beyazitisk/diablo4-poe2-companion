from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

from d4companion.builds import (
    extract_mobalytics_preloaded_state,
    import_build,
    is_mobalytics_url,
    load_build_profile,
    parse_mobalytics_html,
    parse_mobalytics_state,
)
from d4companion.builds.mobalytics_importer import state_matches_url_slug
from d4companion.live.local_bridge import (
    LocalImportBridge,
    generate_bookmarklet_js,
    import_from_bridge_payload,
)


def _sample_druid_lightning_storm_state(
    *,
    doc_slug: str = "druid-screamhearts-lightningstorm-leveling",
) -> dict[str, Any]:
    """Realistic Mobalytics window.__PRELOADED_STATE__ for Druid Lightning Storm Leveling."""
    leveling_variant = {
        "id": "var-leveling-1-60",
        "name": "1-60 Leveling",
        "genericBuilder": {
            "slots": [
                {
                    "gameSlotSlug": "helm",
                    "gameEntity": {
                        "slug": "overcharged-aspect",
                        "title": "Overcharged Aspect",
                        "type": "aspects",
                        "modifiers": {
                            "gearStats": [
                                {"id": "willpower", "isGreater": True},
                                {"id": "max-life", "isGreater": False},
                                {"id": "cooldown-reduction", "isGreater": False},
                            ],
                            "temperingStats": [{"id": "lightning-storm-size"}],
                            "socketStats": [{"slug": "royal-ruby", "type": "gems"}],
                        },
                    },
                },
                {
                    "gameSlotSlug": "chest-armor",
                    "gameEntity": {
                        "slug": "aspect-of-disobedience",
                        "title": "Aspect of Disobedience",
                        "type": "aspects",
                        "modifiers": {
                            "gearStats": [
                                {"id": "willpower", "isGreater": False},
                                {"id": "max-life", "isGreater": True},
                                {"id": "armor", "isGreater": False},
                            ],
                            "temperingStats": [{"id": "total-armor"}],
                            "socketStats": [{"slug": "royal-ruby", "type": "gems"}],
                        },
                    },
                },
                {
                    "gameSlotSlug": "gloves",
                    "gameEntity": {
                        "slug": "unsung-ascetics-wraps",
                        "title": "Unsung Ascetic's Wraps",
                        "type": "uniqueItems",
                        "modifiers": {
                            "gearStats": [
                                {"id": "critical-strike-chance", "isGreater": True},
                                {"id": "attack-speed", "isGreater": False},
                            ],
                        },
                    },
                },
                {
                    "gameSlotSlug": "weapon",
                    "gameEntity": {
                        "slug": "aspect-of-the-expectant",
                        "title": "Aspect of the Expectant",
                        "type": "aspects",
                        "modifiers": {
                            "implicitStats": [{"id": "two-handed-staff"}],
                            "gearStats": [
                                {"id": "willpower", "isGreater": True},
                                {"id": "max-life", "isGreater": False},
                                {"id": "critical-strike-damage", "isGreater": False},
                            ],
                            "temperingStats": [{"id": "chance-for-lightning-storm-to-deal-double-damage"}],
                            "socketStats": [{"slug": "royal-emerald", "type": "gems"}],
                        },
                    },
                },
                {
                    "gameSlotSlug": "ring-1",
                    "gameEntity": {
                        "slug": "vulpines-aspect",
                        "title": "Vulpine's Aspect",
                        "type": "aspects",
                        "modifiers": {
                            "gearStats": [
                                {"id": "critical-strike-chance", "isGreater": False},
                                {"id": "attack-speed", "isGreater": False},
                                {"id": "resource-cost-reduction", "isGreater": False},
                            ],
                        },
                    },
                },
            ]
        },
        "activeSkills": [
            {"slug": "druid-storm-strike", "title": "Storm Strike"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-cyclone-armor", "title": "Cyclone Armor"},
            {"slug": "druid-debilitating-roar", "title": "Debilitating Roar"},
            {"slug": "druid-wolves", "title": "Wolves"},
            {"slug": "druid-cataclysm", "title": "Cataclysm"},
        ],
        "skillOrder": [
            {"slug": "druid-storm-strike", "title": "Storm Strike"},
            {"slug": "druid-enhanced-storm-strike", "title": "Enhanced Storm Strike"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-lightning-storm", "title": "Lightning Storm"},
            {"slug": "druid-lightning-storm-hero-of-the-storm", "title": "Lightning Storm: Hero of the Storm"},
            {"slug": "druid-cyclone-armor", "title": "Cyclone Armor"},
            {"slug": "druid-debilitating-roar", "title": "Debilitating Roar"},
            {"slug": "druid-wolves", "title": "Wolves"},
            {"slug": "druid-cataclysm", "title": "Cataclysm"},
            {"slug": "druid-heart-of-the-wild", "title": "Heart of the Wild", "type": "passive"},
            {"slug": "druid-heart-of-the-wild", "title": "Heart of the Wild", "type": "passive"},
            {"slug": "druid-heart-of-the-wild", "title": "Heart of the Wild", "type": "passive"},
        ],
        "spiritBoons": {
            "deer": "prickleskin",
            "eagle": ["scythe-talons", "iron-feather"],
            "wolf": "energize",
            "snake": "overload",
            "bonded": "eagle",
        },
        "mercenary": {
            "primary": "raheir",
            "primarySkills": ["Ground Slam", "Bastion"],
            "reinforcement": "subo",
            "reinforcementSkill": "Molotov",
            "trigger": "Lightning Storm",
        },
        "paragon": {
            "boards": [
                {
                    "board": {"slug": "druid-starter-board"},
                    "glyph": {"slug": "druid-spirit"},
                    "glyphLevel": 46,
                    "rotation": 0,
                    "x": 0,
                    "y": 0,
                },
                {
                    "board": {"slug": "druid-thunderstruck"},
                    "glyph": {"slug": "druid-fulminate"},
                    "glyphLevel": 46,
                    "rotation": 90,
                    "x": 0,
                    "y": -1,
                },
                {
                    "board": {"slug": "druid-survival-instincts"},
                    "glyph": {"slug": "druid-fang-and-claw"},
                    "glyphLevel": 15,
                    "rotation": 180,
                    "x": 1,
                    "y": -1,
                },
            ],
            "nodes": [
                {"slug": "druid-starter-board-x11-y15"},
                {"slug": "druid-starter-board-x11-y14"},
                {"slug": "druid-starter-board-x11-y13"},
                {"slug": "druid-thunderstruck-x11-y21"},
                {"slug": "druid-thunderstruck-x11-y20"},
                {"slug": "druid-thunderstruck-x6-y16"},
                {"slug": "druid-survival-instincts-x11-y11"},
            ],
        },
    }

    endgame_variant = {
        "id": "var-endgame-pit",
        "name": "Endgame Pit Push",
        "genericBuilder": {
            "slots": [
                {
                    "gameSlotSlug": "helm",
                    "gameEntity": {
                        "slug": "tempest-roar",
                        "title": "Tempest Roar",
                        "type": "uniqueItems",
                        "modifiers": {"gearStats": [{"id": "willpower", "isGreater": True}]},
                    },
                }
            ]
        },
        "skillTree": {
            "skillBar": ["druid-storm-strike", "druid-lightning-storm", "druid-cataclysm"],
            "nodes": [
                {"slug": "druid-storm-strike", "points": 1},
                {"slug": "druid-lightning-storm", "points": 5, "upgrades": ["Hero of the Storm"]},
                {"slug": "druid-cataclysm", "points": 5},
            ],
        },
        "paragon": {
            "boards": [
                {"board": {"slug": "druid-starter-board"}, "glyph": {"slug": "druid-spirit"}, "rotation": 0},
                {"board": {"slug": "druid-lust-for-carnage"}, "glyph": {"slug": "druid-werewolf"}, "rotation": 270},
            ],
            "nodes": [
                {"slug": "druid-starter-board-x11-y15"},
                {"slug": "druid-lust-for-carnage-x10-y10"},
            ],
        },
    }

    return {
        "apollo": {
            "graphqlV2": {
                "queries": [
                    {
                        "state": {
                            "data": {
                                "game": {
                                    "documents": {
                                        "userGeneratedDocumentBySlug": {
                                            "data": {
                                                "slug": doc_slug,
                                                "tags": {
                                                    "data": [
                                                        {"groupSlug": "class", "name": "Druid"},
                                                        {"groupSlug": "season", "name": "Season 12"},
                                                    ]
                                                },
                                                "content": [
                                                    {
                                                        "__typename": "NgfDocumentCmWidgetContentVariantsV1",
                                                        "data": {
                                                            "title": "Build Variants",
                                                            "childrenVariants": [
                                                                {"id": "var-leveling-1-60", "title": "1-60 Leveling"},
                                                                {"id": "var-endgame-pit", "title": "Endgame Pit Push"},
                                                            ],
                                                        },
                                                    }
                                                ],
                                                "data": {
                                                    "name": "Screamheart's Lightning Storm Leveling",
                                                    "buildVariants": {
                                                        "values": [leveling_variant, endgame_variant]
                                                    },
                                                },
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                ]
            }
        }
    }


def test_parse_mobalytics_state_extracts_gear_skills_spec_mercenary_and_paragon() -> None:
    url = "https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling#15-build-overview-0"
    assert is_mobalytics_url(url)

    state = _sample_druid_lightning_storm_state()
    data, warns, err = parse_mobalytics_state(state, url=url)

    assert err is None
    assert data is not None
    assert data["class"] == "Druid"
    assert data["min_item_power"] == 0  # Leveling build detected cleanly
    assert "Lightning Storm" in data["name"]

    # Gear slots (including 2H Staff resolved via implicitStats)
    slots = data["slots"]
    assert "helm" in slots
    assert "chest" in slots
    assert "gloves" in slots
    assert "two_handed_weapon" in slots
    assert "ring" in slots
    assert slots["gloves"]["preferred_uniques"][0]["name"] == "Unsung Ascetic's Wraps"
    assert slots["helm"]["preferred_aspects"][0]["name"] == "Overcharged Aspect"
    assert any(a["key"] == "willpower" and a["priority"] == "core" for a in slots["helm"]["affixes"])
    assert slots["two_handed_weapon"]["recommended_gems"] == ["Royal Emerald"]
    assert slots["helm"]["recommended_tempers"] == ["Lightning Storm Size"]

    # Skills: Action Bar + Allocations + Upgrades + Exact 1-by-1 Leveling Order!
    skills = data["skills"]
    assert skills["skill_bar"] == [
        "Storm Strike",
        "Lightning Storm",
        "Cyclone Armor",
        "Debilitating Roar",
        "Wolves",
        "Cataclysm",
    ]
    alloc_by_name = {a["name"]: a for a in skills["allocations"]}
    assert alloc_by_name["Lightning Storm"]["points"] == 5
    assert "Hero of the Storm" in alloc_by_name["Lightning Storm"]["upgrades"]
    assert "Enhanced Storm Strike" in alloc_by_name["Storm Strike"]["upgrades"]
    assert alloc_by_name["Heart of the Wild"]["points"] == 3
    assert alloc_by_name["Heart of the Wild"]["kind"] == "passive"
    assert len(skills["leveling_order"]) == 15
    assert skills["leveling_order"][0]["skill"] == "Storm Strike"
    assert skills["leveling_order"][7]["action"] == "upgrade"
    assert skills["leveling_order"][7]["upgrade_name"] == "Hero of the Storm"

    # Druid Spirit Boons
    spec = data["specialization"]
    assert "Spirit Boons" in spec["system_name"]
    boon_names = {c["name"] for c in spec["choices"]}
    assert {"Prickleskin", "Scythe Talons", "Iron Feather", "Energize", "Overload"}.issubset(boon_names)
    bonded = [c for c in spec["choices"] if c["is_bonded"]]
    assert len(bonded) == 2 and all(c["slot"] == "Eagle" for c in bonded)

    # Mercenary
    merc = data["mercenary"]
    assert merc["primary"] == "Raheir"
    assert merc["reinforcement"] == "Subo"

    # Paragon Boards, Rotations, Glyphs, and 1-based -> 0-based unrotated 21x21 coordinates
    par = data["paragon"]
    assert len(par["boards"]) == 3
    b0, b1, b2 = par["boards"]
    assert b0["name"] == "Starting Board"
    assert b0["rotation"] == 0
    assert b0["glyph"] == "Spirit"
    # (x=11, y=15) 1-based -> (15-1)*21 + (11-1) = 14*21 + 10 = 304
    assert 304 in b0["allocated_indices"]
    assert len(b0["allocated_indices"]) == 3
    assert b1["name"] == "Thunderstruck"
    assert b1["rotation"] == 90
    assert b1["glyph"] == "Fulminate"
    assert len(b1["allocated_indices"]) == 3
    assert b2["name"] == "Survival Instincts"
    assert b2["rotation"] == 180
    assert b2["glyph"] == "Fang and Claw"
    assert b2["glyph_target_level"] == 15
    assert par["glyph_priority"] == ["Spirit", "Fulminate", "Fang and Claw"]


def test_mobalytics_variant_selection_by_url_and_active_tab() -> None:
    state = _sample_druid_lightning_storm_state()
    url_endgame = (
        "https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling"
        "?ws-ngf5-1=activeVariantId%2Cvar-endgame-pit"
    )
    data, _w, err = parse_mobalytics_state(state, url=url_endgame)
    assert err is None and data is not None
    assert "Endgame Pit Push" in data["name"]
    assert data["slots"]["helm"]["preferred_uniques"][0]["name"] == "Tempest Roar"
    assert data["paragon"]["boards"][1]["name"] == "Lust for Carnage"
    assert data["paragon"]["boards"][1]["rotation"] == 270
    assert data["skills"]["allocations"][1]["points"] == 5

    # Active tab data-key overrides URL when URL has no variant query param
    data2, _w2, err2 = parse_mobalytics_state(
        state,
        url="https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling",
        active_variant_id="var-endgame-pit",
    )
    assert err2 is None and data2 is not None
    assert data2["slots"]["helm"]["preferred_uniques"][0]["name"] == "Tempest Roar"


def test_mobalytics_generic_slots_for_skills_and_boons_plus_dict_skill_tree() -> None:
    """Verify Mobalytics builds storing active skills/boons in genericBuilder.slots and dict-shaped skillTree."""
    state = {
        "userGeneratedDocumentBySlug": {
            "data": {
                "tags": {"data": [{"groupSlug": "class", "name": "Druid"}]},
                "data": {
                    "name": "Pulverize Druid",
                    "buildVariants": {
                        "values": [
                            {
                                "id": "v1",
                                "genericBuilder": {
                                    "slots": [
                                        {
                                            "gameSlotSlug": "skill-1",
                                            "gameEntity": {"slug": "druid-pulverize", "title": "Pulverize", "type": "skills"},
                                        },
                                        {
                                            "gameSlotSlug": "skill-2",
                                            "gameEntity": {"slug": "druid-earthen-bulwark", "title": "Earthen Bulwark", "type": "skills"},
                                        },
                                        {
                                            "gameSlotSlug": "boon-deer",
                                            "gameEntity": {"slug": "druid-prickleskin", "title": "Prickleskin", "type": "spiritBoons"},
                                        },
                                        {
                                            "gameSlotSlug": "helm",
                                            "gameEntity": {
                                                "slug": "vasilys-prayer",
                                                "title": "Vasily's Prayer",
                                                "type": "uniqueItems",
                                                "modifiers": {"gearStats": [{"id": "willpower", "isGreater": True}]},
                                            },
                                        },
                                    ]
                                },
                                "skillTree": {
                                    "druid-pulverize": 5,
                                    "druid-enhanced-pulverize": 1,
                                    "druid-earthen-bulwark": 1,
                                },
                                "paragon": {
                                    "boards": [
                                        {"board": {"slug": "druid-starting-board"}, "glyph": {"slug": "druid-earth-and-sky"}, "rotation": 0}
                                    ],
                                    "nodes": [{"slug": "druid-starting-board-x11-y15"}],
                                },
                            }
                        ]
                    },
                },
            }
        }
    }
    data, _w, err = parse_mobalytics_state(state, url="https://mobalytics.gg/diablo-4/builds/druid-pulverize")
    assert err is None and data is not None
    assert data["skills"]["skill_bar"] == ["Pulverize", "Earthen Bulwark"]
    alloc_map = {a["name"]: a for a in data["skills"]["allocations"]}
    assert alloc_map["Pulverize"]["points"] == 5
    assert "Enhanced Pulverize" in alloc_map["Pulverize"]["upgrades"]
    assert data["specialization"]["choices"][0]["name"] == "Prickleskin"
    assert data["paragon"]["boards"][0]["glyph"] == "Earth and Sky"


def test_mobalytics_saved_local_html_import_roundtrip(tmp_path: Path) -> None:
    state = _sample_druid_lightning_storm_state()
    html_doc = (
        "<!doctype html><html><head><title>Lightning Storm Druid - Mobalytics</title></head>"
        "<body><h1>Screamheart's Lightning Storm</h1>"
        f"<script>window.__PRELOADED_STATE__={json.dumps(state)};</script>"
        "</body></html>"
    )
    extracted = extract_mobalytics_preloaded_state(html_doc)
    assert extracted is not None

    parsed, _w, err = parse_mobalytics_html(html_doc, url="https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling")
    assert err is None and parsed is not None
    assert parsed["skills"]["skill_bar"][1] == "Lightning Storm"
    assert len(parsed["paragon"]["boards"]) == 3

    # Full import_build() on saved .html file writes valid YAML loadable into BuildProfile
    html_file = tmp_path / "mobalytics_lightning_storm.html"
    html_file.write_text(html_doc, encoding="utf-8")
    builds_dir = tmp_path / "builds"
    res = import_build(html_file, builds_dir=builds_dir)
    assert res.success and res.profile is not None
    assert res.profile.class_name == "Druid"
    assert res.profile.skills is not None
    assert len(res.profile.skills.allocations) >= 7
    assert res.profile.paragon is not None
    assert len(res.profile.paragon.boards) == 3
    assert res.profile.specialization is not None
    assert len(res.profile.specialization.choices) >= 5


def test_bookmarklet_js_and_localhost_bridge_roundtrip(tmp_path: Path) -> None:
    js = generate_bookmarklet_js(18444)
    assert "mobalytics.gg" in js
    assert "__PRELOADED_STATE__" in js
    assert "active_variant_id" in js
    assert "skills" in js and "paragon" in js

    bridge = LocalImportBridge(builds_dir=tmp_path / "builds", port=0)
    assert bridge.start()
    try:
        payload = {
            "url": "https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling#15-build-overview-0",
            "title": "Lightning Storm Druid Leveling - Diablo 4 | Mobalytics",
            "text": "Helm\nWillpower\nMaximum Life",
            "html": "",
            "state": _sample_druid_lightning_storm_state(),
            "active_variant_id": "var-leveling-1-60",
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{bridge.bound_port}/import-build",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        assert body["ok"] is True
        assert body["slots"] >= 5
        assert body["skills"] >= 7
        assert body["paragon"] == 3

        saved_yaml = next((tmp_path / "builds").glob("*.yaml"))
        profile = load_build_profile(saved_yaml)
        assert profile.skills is not None and len(profile.skills.leveling_order) == 15
        assert profile.paragon is not None and len(profile.paragon.boards) == 3
        assert profile.specialization is not None and len(profile.specialization.choices) == 5
    finally:
        bridge.stop()


def test_mobalytics_spa_stale_state_and_old_bookmarklet_text_fallback(tmp_path: Path) -> None:
    # 1. Stale state slug detection (e.g. navigated from another build via SPA)
    stale_state = _sample_druid_lightning_storm_state(doc_slug="barbarian-whirlwind-endgame")
    target_url = "https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling"
    assert state_matches_url_slug(stale_state, target_url) is False

    # 2. Old text-only bookmarklet payload STILL extracts gear + Druid boons + skills/paragon if catalog cached
    text_only_payload = {
        "url": target_url,
        "title": "Lightning Storm Druid Leveling - Mobalytics",
        "text": (
            "Druid Lightning Storm Leveling\n"
            "Helm:\n"
            "- Willpower\n"
            "- Maximum Life\n"
            "- Cooldown Reduction\n"
            "Chest:\n"
            "- Willpower\n"
            "- Maximum Life\n"
            "Skills\n"
            "Storm Strike (1/5)\n"
            "Lightning Storm (5/5)\n"
            "Lightning Storm: Hero of the Storm\n"
            "Cyclone Armor (1/5)\n"
            "Cataclysm (1/5)\n"
            "Spirit Boons\n"
            "Prickleskin\n"
            "Energize\n"
            "Paragon Boards\n"
            "Starting Board\n"
            "Glyph: Spirit\n"
            "Thunderstruck\n"
            "Glyph: Fulminate\n"
        ),
        "html": "",
    }
    res = import_from_bridge_payload(text_only_payload, tmp_path / "builds")
    assert res.success and res.profile is not None
    assert res.source_kind == "mobalytics"
    assert "helm" in res.profile.slots
    assert res.profile.specialization is not None
    assert any(c.name == "Energize" for c in res.profile.specialization.choices)
    assert any("Re-copy the updated 1-Click Bookmarklet" in w for w in res.warnings)


def test_mobalytics_imported_profile_loads_in_skill_and_paragon_helpers(tmp_path: Path) -> None:
    """Verify the imported Mobalytics BuildProfile renders cleanly inside F4 Skill Helper & F5 Paragon Helper."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from d4companion.data import DlcConfig
    from d4companion.overlay.paragon_helper import ParagonHelperWindow
    from d4companion.overlay.skill_tree_helper import SkillTreeHelperWindow
    from d4companion.state import ProgressStore

    app = QApplication.instance() or QApplication([])
    assert app is not None

    payload = {
        "url": "https://mobalytics.gg/diablo-4/builds/druid-screamhearts-lightningstorm-leveling#15-build-overview-0",
        "title": "Lightning Storm Druid Leveling | Mobalytics",
        "text": "",
        "html": "",
        "state": _sample_druid_lightning_storm_state(),
    }
    res = import_from_bridge_payload(payload, tmp_path / "builds")
    assert res.success and res.profile is not None

    progress = ProgressStore(tmp_path / "progress.json")
    skill_win = SkillTreeHelperWindow(progress=progress, lang="tr")
    paragon_win = ParagonHelperWindow(progress=progress, lang="tr")

    skill_win.set_context(res.profile, DlcConfig(), "tr")
    paragon_win.set_context(res.profile, "tr")

    assert len(res.profile.skills.resolve_phases("tr")[0].steps) == 15
    assert paragon_win._board_pos_lbl.text() != ""
    assert "Starting Board" in paragon_win._board_meta_lbl.text()
    assert "Spirit" in paragon_win._board_meta_lbl.text()

    skill_win.close()
    paragon_win.close()


def test_warlock_skill_tree_2_0_clusters_soul_shards_and_no_affix_hallucination(tmp_path: Path) -> None:
    """Regression test for Warlock / Diablo IV Skill Tree 2.0 Mobalytics text-fallback imports."""
    warlock_text_payload = {
        "url": "https://mobalytics.gg/diablo-4/builds/blazing-scream-warlock-levelling-build",
        "title": "MrRonit's Blazing Scream 1-70 FAST (Best Warlock Levelling Build) - Mobalytics",
        "text": (
            "MrRonit's Blazing Scream 1-70 FAST (Best Warlock Levelling Build)\n"
            "Warlock\n"
            "Helm:\n"
            "- Intelligence\n"
            "- Cooldown Reduction\n"
            "- Maximum Life\n"
            "Boots:\n"
            "- Movement Speed\n"
            "- Intelligence\n"
            "Offhand:\n"
            "- Intelligence\n"
            "- Cooldown Reduction\n"
            "- Critical Strike Chance\n"
            "Edgemaster's Aspect\n"
            "Skills\n"
            "Molten Bomb\n"
            "2/15\n"
            "Brimstone Mortar\n"
            "Blazing Scream\n"
            "12/15\n"
            "Orbital Scream\n"
            "Dark Prison\n"
            "5/15\n"
            "Chain Aura\n"
            "Nether Step\n"
            "5/15\n"
            "Gloomwalker\n"
            "Profane Sentinel\n"
            "5/15\n"
            "Focused Glare\n"
            "Terror Swarm\n"
            "12/15\n"
            "Searing Infestation\n"
            "Specialization\n"
            "Summon Abodian\n"
            "Warden Fragment\n"
            "Apply Vulnerable and Fortify while running through packs.\n"
            "Comments\n"
            "Why not Umbral Chains to rank 6? The build calls for the Aspect of Reanimation on another guide.\n"
        ),
        "html": "",
    }
    res = import_from_bridge_payload(warlock_text_payload, tmp_path / "builds")
    assert res.success and res.profile is not None
    profile = res.profile
    assert profile.class_name == "Warlock"

    # FAQ/Comments prose must never leak into the last gear slot (offhand)
    offhand = profile.slots.get("offhand")
    assert offhand is not None
    offhand_affix_keys = {a.key for a in offhand.affixes}
    assert not any(k.startswith("to_rank") for k in offhand_affix_keys)
    offhand_aspects = {asp.name for asp in offhand.preferred_aspects}
    assert "Edgemaster's Aspect" in offhand_aspects
    assert all("Reanimation" not in name for name in offhand_aspects)

    # Exact Warlock clusters, 15-rank Skill Tree 2.0 max_points, multi-line points, and zero Passive misclassifications
    assert profile.skills is not None
    alloc_by_name = {a.name: a for a in profile.skills.allocations}
    expected_clusters = {
        "Molten Bomb": ("Basic", 2, "Brimstone Mortar"),
        "Blazing Scream": ("Core", 12, "Orbital Scream"),
        "Dark Prison": ("Defensive", 5, "Chain Aura"),
        "Nether Step": ("Defensive", 5, "Gloomwalker"),
        "Profane Sentinel": ("Archfiend", 5, "Focused Glare"),
        "Terror Swarm": ("Ultimate", 12, "Searing Infestation"),
    }
    assert set(alloc_by_name.keys()) == set(expected_clusters.keys())
    for sk_name, (exp_cluster, exp_pts, exp_capstone) in expected_clusters.items():
        alloc = alloc_by_name[sk_name]
        assert alloc.cluster == exp_cluster
        assert alloc.kind == "active"
        assert alloc.points == exp_pts
        assert alloc.max_points == 15
        assert exp_capstone in alloc.upgrades

    # Comment mention ("Umbral Chains") and Soul Shard powers ("Summon Abodian", "Warden Fragment") must not be in skills
    assert "Umbral Chains" not in alloc_by_name
    assert "Summon Abodian" not in alloc_by_name
    assert "Warden Fragment" not in alloc_by_name

    # Warlock Soul Shards routed cleanly to specialization
    assert profile.specialization is not None
    assert profile.specialization.system_name == "Warlock Soul Shards"
    spec_names = {c.name for c in profile.specialization.choices}
    assert any("Abodian" in n for n in spec_names)
    assert "Warden Fragment" in spec_names


def test_mobalytics_nextjs_rsc_flight_extraction_and_skill_tree_2_0_modifiers(tmp_path: Path) -> None:
    """Verify Next.js App Router self.__next_f.push([1, ...]) extraction + Skill Tree 2.0 multi-rank modifiers."""
    rsc_doc_obj = {
        "userGeneratedDocumentBySlug": {
            "data": {
                "slug": "blazing-scream-warlock-levelling-build",
                "tags": {"data": [{"groupSlug": "class", "name": "Warlock"}]},
                "data": {
                    "name": "Blazing Scream Warlock RSC",
                    "buildVariants": {
                        "values": [
                            {
                                "id": "v-loh",
                                "name": "1-70 Leveling",
                                "activeSkills": [
                                    {"slug": "warlock-blazing-scream", "title": "Blazing Scream"},
                                    {"slug": "warlock-terror-swarm", "title": "Terror Swarm"},
                                    {"slug": "warlock-dark-prison", "title": "Dark Prison"},
                                    {"slug": "warlock-nether-step", "title": "Nether Step"},
                                    {"slug": "warlock-profane-sentinel", "title": "Profane Sentinel"},
                                    {"slug": "warlock-molten-bomb", "title": "Molten Bomb"},
                                ],
                                "skillTree": {
                                    "nodes": [
                                        {
                                            "title": "Blazing Scream",
                                            "points": 12,
                                            "maxPoints": 15,
                                            "modifiers": [
                                                {"title": "Orbital Scream", "points": 1, "maxPoints": 1},
                                                {"title": "Damage", "points": 5, "maxPoints": 5},
                                                {"title": "Cost Reduction", "points": 5, "maxPoints": 5},
                                            ],
                                        },
                                        {
                                            "title": "Dark Prison",
                                            "points": 5,
                                            "maxPoints": 15,
                                            "modifiers": [
                                                {"title": "Chain Aura", "points": 1, "maxPoints": 1},
                                                {"title": "Cooldown Reduction", "points": 5, "maxPoints": 5},
                                            ],
                                        },
                                    ]
                                },
                            }
                        ]
                    },
                },
            }
        }
    }
    rsc_chunk = f"12:[\"$\",\"$L1a\",null,{json.dumps(rsc_doc_obj)}]\n"
    rsc_html = (
        "<!doctype html><html><head><title>Blazing Scream Warlock</title></head><body>"
        f"<script>self.__next_f=self.__next_f||[];self.__next_f.push([1,{json.dumps(rsc_chunk)}]);</script>"
        "</body></html>"
    )

    extracted = extract_mobalytics_preloaded_state(rsc_html)
    assert extracted is not None

    res = import_from_bridge_payload(
        {
            "url": "https://mobalytics.gg/diablo-4/builds/blazing-scream-warlock-levelling-build",
            "title": "Blazing Scream Warlock RSC",
            "text": "",
            "html": rsc_html,
        },
        tmp_path / "builds",
    )
    assert res.success and res.profile is not None
    assert res.profile.class_name == "Warlock"
    assert res.profile.skills is not None
    alloc_map = {a.name: a for a in res.profile.skills.allocations}
    assert alloc_map["Blazing Scream"].cluster == "Core"
    assert alloc_map["Blazing Scream"].points == 12
    assert alloc_map["Blazing Scream"].max_points == 15
    assert "Orbital Scream" in alloc_map["Blazing Scream"].upgrades
    assert "Damage (5/5)" in alloc_map["Blazing Scream"].upgrades
    assert alloc_map["Dark Prison"].cluster == "Defensive"
    assert "Cooldown Reduction (5/5)" in alloc_map["Dark Prison"].upgrades
