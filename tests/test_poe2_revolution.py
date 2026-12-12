from __future__ import annotations

import json
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from d4companion.cli import main as cli_main
from d4companion.data import DlcConfig
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.overlay_window import MiniHudStrip, OverlayCard
from d4companion.poe2 import (
    POE2_SEARCH_MAX_CHARS,
    POE2_ZONE_BONUSES,
    WAYSTONE_AVOID_MODS,
    Poe2BuildProfile,
    Poe2ClientLogWatcher,
    Poe2EconomyStore,
    Poe2GearLedger,
    Poe2ModPriority,
    Poe2SlotTarget,
    advise_poe2_omen_craft,
    build_offline_baseline_snapshot,
    build_tablet_or_relic_regex,
    build_vendor_sniper_regex,
    build_waystone_regex,
    evaluate_poe2_item,
    load_poe2_build,
    lookup_poe2_zone_bonus,
    parse_poe2_clipboard,
    parse_poe2_log_line,
    simulate_poe2_craft,
)
from d4companion.state import GearLedger, ProgressStore, TownChecklist


def _deadeye_profile() -> Poe2BuildProfile:
    starter = Path(__file__).resolve().parents[1] / "builds" / "poe2" / "ranger_lightning_arrow_deadeye.yaml"
    return load_poe2_build(starter)


def test_poe2_live_economy_store_mocked_and_overlay_price(tmp_path: Path) -> None:
    """Verify official poe.ninja PoE 2 API parsing, cache persistence, Distilled/Liquid alias lookup,
    and automatic live market price display on Ctrl+C overlay cards."""

    def fake_get(url: str, headers: dict[str, str]) -> bytes:
        assert "SanctumForge" in headers.get("User-Agent", "")
        if url.endswith("/leagues"):
            return json.dumps([{"id": "Conquerors of Wraeclast", "name": "Conquerors of Wraeclast"}, {"id": "Standard", "name": "Standard"}]).encode("utf-8")
        if "league=Standard" in url:
            return json.dumps({"core": {"items": [], "rates": {}}, "lines": [], "items": []}).encode("utf-8")
        if "type=Currency" in url:
            return json.dumps(
                {
                    "core": {"rates": {"divine": 0.02, "chaos": 0.4}, "items": []},
                    "items": [{"id": "exalted", "name": "Exalted Orb"}, {"id": "chaos", "name": "Chaos Orb"}],
                    "lines": [
                        {"id": "exalted", "primaryValue": 1.0, "volumePrimaryValue": 100000, "sparkline": {"totalChange": -5.0}},
                        {"id": "chaos", "primaryValue": 2.5, "volumePrimaryValue": 50000, "sparkline": {"totalChange": 4.2}},
                    ],
                }
            ).encode("utf-8")
        if "type=Ritual" in url:
            return json.dumps(
                {
                    "core": {"rates": {"divine": 0.02, "chaos": 0.4}, "items": []},
                    "items": [{"id": "omen-whittle", "name": "Omen of Whittling"}, {"id": "omen-echo", "name": "Omen of Abyssal Echoes"}],
                    "lines": [
                        {"id": "omen-whittle", "primaryValue": 400.0, "volumePrimaryValue": 900, "sparkline": {"totalChange": 12.5}},
                        {"id": "omen-echo", "primaryValue": 55.0, "volumePrimaryValue": 4500, "sparkline": {"totalChange": 21.0}},
                    ],
                }
            ).encode("utf-8")
        if "type=Delirium" in url:
            return json.dumps(
                {
                    "core": {"rates": {"divine": 0.02, "chaos": 0.4}, "items": []},
                    "items": [{"id": "liq-despair", "name": "Liquid Despair"}],
                    "lines": [{"id": "liq-despair", "primaryValue": 7.5, "volumePrimaryValue": 300, "sparkline": {"totalChange": 18.0}}],
                }
            ).encode("utf-8")
        return json.dumps({"core": {"rates": {"divine": 0.02}, "items": []}, "lines": [], "items": []}).encode("utf-8")

    cache_file = tmp_path / "econ_cache.json"
    store = Poe2EconomyStore(cache_path=cache_file, http_get=fake_get)
    # Requesting Standard with empty data automatically falls back to active challenge league!
    snap = store.refresh(league="Standard", categories=("Currency", "Ritual", "Delirium"), force=True)
    assert snap.is_live is True
    assert snap.league == "Conquerors of Wraeclast"
    assert snap.divine_in_exalted == 50.0
    assert cache_file.exists()

    # Distilled Despair resolves cleanly to live Liquid Despair price
    desp = snap.lookup("Distilled Despair")
    assert desp is not None and desp.exalted_value == 7.5

    # Reload from disk cache without hitting network
    store2 = Poe2EconomyStore(cache_path=cache_file, http_get=lambda _u, _h: (_ for _ in ()).throw(RuntimeError("No network!")))
    assert store2.snapshot.is_live is True
    assert store2.snapshot.lookup("Omen of Abyssal Echoes").exalted_value == 55.0

    # Ctrl+C on a valuable Omen shows live market price & promotes verdict to TRADE + renders on OverlayCard
    omen_clip = """Item Class: Omen
Rarity: Currency
Omen of Abyssal Echoes
--------
Stack Size: 1/1
"""
    it = parse_poe2_clipboard(omen_clip)
    ev = evaluate_poe2_item(it, build=_deadeye_profile(), lang="tr", economy=snap)
    assert ev.verdict == "TRADE"
    assert "55 Ex" in ev.market_price_text
    assert "1.10 Div" in ev.market_price_text

    _app = QApplication.instance() or QApplication([])
    card = OverlayCard(lang="tr")
    html_out = card.render_poe2_evaluation_html(ev, elapsed_ms=1.5)
    assert "55 Ex" in html_out
    assert "Canlı Piyasa Fiyatı" in html_out


def test_poe2_regex_builder_all_modes_and_250_char_guard() -> None:
    """Verify Waystone, Town Vendor Sniper, Precursor Tablet & Sekhema Relic regexes strictly obey <=250 chars."""
    starter_dir = Path(__file__).resolve().parents[1] / "builds" / "poe2"
    for yml in sorted(starter_dir.glob("*.yaml")):
        prof = load_poe2_build(yml)
        r_ws = build_waystone_regex(prof, min_tier=15, min_drop_chance=150, require_uncorrupted=True)
        assert r_ws.within_limit is True
        assert 10 < r_ws.char_count <= POE2_SEARCH_MAX_CHARS
        assert '"!(' in r_ws.regex
        assert '"tier: 1[5-6]"' in r_ws.regex

        r_vend = build_vendor_sniper_regex(prof)
        assert r_vend.within_limit is True
        assert 10 < r_vend.char_count <= POE2_SEARCH_MAX_CHARS
        assert "movement sp" in r_vend.regex

    # Stress test: selecting ALL 14 Waystone avoid mods + min_tier + min_drop + rare still fits <= 250 chars!
    r_all = build_waystone_regex(
        _deadeye_profile(),
        avoid_keys=list(WAYSTONE_AVOID_MODS.keys()),
        min_tier=14,
        min_drop_chance=200,
        require_uncorrupted=True,
        highlight_rare_only=True,
    )
    assert r_all.char_count <= POE2_SEARCH_MAX_CHARS
    assert r_all.within_limit is True

    r_tab = build_tablet_or_relic_regex("tablet", ["breach", "delirium", "quant_rarity"])
    assert r_tab.within_limit and "breach" in r_tab.regex and "quantity" in r_tab.regex

    r_rel = build_tablet_or_relic_regex("relic", ["honour_safe", "boss_killer"])
    assert r_rel.within_limit and "honour res" in r_rel.regex


def test_poe2_omen_craft_advisor_and_simulator() -> None:
    """Verify item-aware Omen/Essence recommendations and craft probability/cost simulation."""
    econ = build_offline_baseline_snapshot("Standard")
    prof = Poe2BuildProfile(
        id="test_bow",
        name="Test Deadeye",
        class_name="Ranger",
        ascendancy="Deadeye",
        slots={
            "weapon": Poe2SlotTarget(
                slot="weapon",
                mods=[
                    Poe2ModPriority("physical_damage", "Physical Damage", "core", "prefix"),
                    Poe2ModPriority("lightning_damage", "Lightning Damage", "core", "prefix"),
                    Poe2ModPriority("attack_speed", "Attack Speed", "core", "suffix"),
                ],
            )
        },
    )

    # 1. Magic bow with 1 core mod -> Greater Essence deterministic Regal!
    magic_bow = parse_poe2_clipboard(
        """Item Class: Bows
Rarity: Magic
Cruel Expert Dualstring Bow
--------
Item Level: 80
--------
140% increased Physical Damage
"""
    )
    rec_m = advise_poe2_omen_craft(magic_bow, build=prof, economy=econ, lang="en")
    assert rec_m is not None
    assert rec_m.action == "ESSENCE"
    assert rec_m.brick_risk == "ZERO"
    assert "Greater Essence" in rec_m.omen_name

    # 2. Rare bow with 3/3 Prefixes FULL & open Suffix -> advises SKIPPING Dextral Omen (plain Exalt!)
    full_pref_bow = parse_poe2_clipboard(
        """Item Class: Bows
Rarity: Rare
Storm Song
Expert Dualstring Bow
--------
Item Level: 81
--------
{ Prefix Modifier "Tyrannical" (Tier: 1) }
160% increased Physical Damage
{ Prefix Modifier "Flaring" (Tier: 1) }
Adds 30 to 60 Physical Damage
{ Prefix Modifier "Electrocution" (Tier: 1) }
Adds 40 to 120 Lightning Damage
{ Suffix Modifier "of Mastery" (Tier: 2) }
20% increased Attack Speed
"""
    )
    rec_p = advise_poe2_omen_craft(full_pref_bow, build=prof, economy=econ, lang="en")
    assert rec_p is not None
    assert rec_p.action == "EXALT"
    assert "Skip Omen" in rec_p.title

    # 3. Rare bow with open Prefix + Suffix and ONLY missing Prefixes -> Omen of Sinistral Exaltation!
    need_pref_bow = parse_poe2_clipboard(
        """Item Class: Bows
Rarity: Rare
Wind Song
Expert Dualstring Bow
--------
Item Level: 81
--------
{ Prefix Modifier "Tyrannical" (Tier: 1) }
160% increased Physical Damage
{ Suffix Modifier "of Mastery" (Tier: 1) }
25% increased Attack Speed
"""
    )
    rec_sin = advise_poe2_omen_craft(need_pref_bow, build=prof, economy=econ, lang="en")
    assert rec_sin is not None
    assert rec_sin.omen_name == "Omen of Sinistral Exaltation"

    # 4. Simulator across all 6 methods + trade budget comparison
    for m in ("exalt_slam", "omen_targeted_exalt", "greater_essence", "chaos_reroll", "omen_whittling", "vaal_corrupt"):
        sim = simulate_poe2_craft(slot="weapon", method=m, desired_mod_count=2, open_slots=2, item_level=80, economy=econ)  # type: ignore[arg-type]
        assert 1.0 <= sim.hit_chance_pct <= 99.0
        assert sim.expected_attempts >= 1.0
        assert sim.expected_cost_ex > 0

    # Targeted Omen Exalt has better hit odds than raw single-slot Exalt
    s_raw = simulate_poe2_craft(slot="weapon", method="exalt_slam", desired_mod_count=2, open_slots=1, economy=econ)
    s_omen = simulate_poe2_craft(slot="weapon", method="omen_targeted_exalt", desired_mod_count=2, open_slots=1, economy=econ)
    assert s_omen.hit_chance_pct > s_raw.hit_chance_pct

    # Expensive Whittling with low trade budget recommends buying on Trade instead
    s_whittle = simulate_poe2_craft(
        slot="weapon",
        method="omen_whittling",
        desired_mod_count=1,
        open_slots=1,
        economy=econ,
        max_trade_budget_div=2.0,
    )
    assert s_whittle.worth_crafting is False
    assert "TRADE" in s_whittle.verdict("tr")


def test_poe2_client_log_watcher_bonuses_levels_maps_and_whispers(tmp_path: Path) -> None:
    """Verify Client.txt incremental tailing: Act 1-3 zone bonus alerts, level ups, map timer & trade whispers."""
    assert len(POE2_ZONE_BONUSES) >= 14
    assert lookup_poe2_zone_bonus("Freythorn") is not None
    assert "+30" in lookup_poe2_zone_bonus("Freythorn").reward("en")
    assert lookup_poe2_zone_bonus("The Azak Bog (Cruel)") is not None

    log_file = tmp_path / "Client.txt"
    log_file.write_text("2026/01/01 10:00:00 1000 abc [INFO Client 123] : Old startup line\n", encoding="utf-8")

    seen = []
    watcher = Poe2ClientLogWatcher(log_path=log_file, on_event=seen.append, start_at_end=True)
    # First poll sees nothing (existing lines skipped)
    assert watcher.poll(now=1000.0) == []

    # Append Freythorn entry + Level 14 + Mire map entry
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write("2026/01/01 10:01:00 2000 abc [INFO Client 123] : You have entered Freythorn.\n")
        fh.write("2026/01/01 10:01:20 2020 abc [INFO Client 123] : Your character is now level 14.\n")
    evs1 = watcher.poll(now=1060.0)
    assert len(evs1) == 2
    assert evs1[0].kind == "zone_enter" and evs1[0].zone_bonus is not None and evs1[0].zone_bonus.kind == "spirit"
    assert evs1[1].kind == "level_up" and evs1[1].level == 14
    assert watcher.stats.in_map is True
    assert watcher.stats.character_level == 14

    # Leave Freythorn for Hideout 95 seconds later -> completes map run + receive trade whisper!
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write("2026/01/01 10:02:55 3000 abc [INFO Client 123] : You have entered Dreadnought Hideout.\n")
        fh.write(
            '2026/01/01 10:03:00 3005 abc [INFO Client 123] @From FastBuyer: Hi, I would like to buy your Storm Song Expert Dualstring Bow listed for 5 divine in Standard (stash tab "Sell"; position: left 3, top 4)\n'
        )
    evs2 = watcher.poll(now=1155.0)
    assert len(evs2) == 2
    assert watcher.stats.in_map is False
    assert watcher.stats.maps_completed == 1
    assert watcher.stats.completed_runs[0].zone_name == "Freythorn"
    assert watcher.stats.completed_runs[0].duration_seconds == 95.0
    assert evs2[1].kind == "trade_whisper"
    assert evs2[1].buyer == "FastBuyer"
    assert "Storm Song" in evs2[1].trade_item
    assert evs2[1].trade_price == "5 divine"
    assert evs2[1].stash_tab == "Sell"
    assert watcher.stats.trade_whispers_count == 1

    # MiniHudStrip renders live PoE 2 zone/timer cleanly
    _app = QApplication.instance() or QApplication([])
    hud = MiniHudStrip()
    h = hud.format_status_html(
        hotkey_scan="F2",
        hotkey_triage="F3",
        hotkey_skills="F4",
        hotkey_paragon="F5",
        triage_enabled=False,
        strictness="balanced",
        build_name="Deadeye",
        lang="tr",
        game="poe2",
        poe2_spirit_text="60/100",
        poe2_league="Standard",
        poe2_zone_text="Lv.14 • ⏱ 01:35 • Freythorn",
    )
    assert "Freythorn" in h and "01:35" in h


def test_poe2_power_tools_ui_and_cli(tmp_path: Path, capsys) -> None:
    """Verify headless PoE 2 Power Tools page in Control Center + CLI subcommands."""
    starter_dir = Path(__file__).resolve().parents[1] / "builds" / "poe2"
    deadeye_yaml = starter_dir / "ranger_lightning_arrow_deadeye.yaml"

    assert cli_main(["poe2-regex", "--mode", "waystone", "--build", str(deadeye_yaml), "--min-tier", "15"]) == 0
    assert '"!(' in capsys.readouterr().out

    assert cli_main(["poe2-regex", "--mode", "vendor", "--build", str(deadeye_yaml)]) == 0
    assert "movement sp" in capsys.readouterr().out

    assert cli_main(["poe2-economy", "--offline", "--lookup", "Divine Orb"]) == 0
    assert "Divine Orb" in capsys.readouterr().out

    assert cli_main(["poe2-craft-sim", "--slot", "weapon", "--method", "omen_targeted_exalt", "--hits", "2"]) == 0
    out_sim = capsys.readouterr().out
    assert "Ex" in out_sim

    _app = QApplication.instance() or QApplication([])
    cc = ControlCenterDialog(
        builds_dir=tmp_path / "d4_builds",
        active_build=None,
        dlc_config=DlcConfig(),
        progress=ProgressStore(tmp_path / "progress.json"),
        ledger=GearLedger(tmp_path / "d4_gear.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        effective_game="poe2",
        game_mode="poe2",
        poe2_builds_dir=starter_dir,
        active_poe2_build=load_poe2_build(deadeye_yaml),
        poe2_ledger=Poe2GearLedger(tmp_path / "poe2_gear.json"),
        poe2_economy=Poe2EconomyStore(cache_path=tmp_path / "econ.json"),
        poe2_log_watcher=Poe2ClientLogWatcher(log_path=None),
        initial_page=3,
    )
    assert cc._stack.count() == 7
    cc.close()
    cc.deleteLater()
    _app.processEvents()
