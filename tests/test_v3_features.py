from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest

from d4companion.builds import (
    audit_character,
    evaluate_item,
    evaluate_trade_value,
    load_build_profile,
)
from d4companion.data.milestones import PROGRESSION_MILESTONES
from d4companion.detection import detect_tooltips
from d4companion.detection.tooltip_detector import _is_likely_cropped
from d4companion.live import (
    LocalImportBridge,
    build_autostart_command,
    generate_bookmarklet_js,
    get_system_dpi_scale,
)
from d4companion.models import Affix, Aspect, Item
from d4companion.ocr.base import BBox, OcrLine, OcrResult
from d4companion.parsing import (
    parse_character_stats_ocr,
    scan_character_stats_image,
)
from d4companion.state import CodexTracker, GearLedger, ProgressStore, UserSettings

ROOT = Path(__file__).resolve().parents[1]
BARB_BUILD = ROOT / "builds" / "barbarian_earthquake_berserker.yaml"


# ---------------------------------------------------------------------------
# V3-3: Cross-Build High Trade Value Alert
# ---------------------------------------------------------------------------
def test_trade_value_alerts_all_tiers():
    # 1. 2GA Unique -> VERY_HIGH
    uniq = Item(
        name="Fists of Fate",
        rarity="unique",
        slot="gloves",
        item_type="Ancestral Unique Gloves",
        item_power=800,
        affixes=[
            Affix("lucky_hit_chance", "Lucky Hit Chance", "* +51.8% Lucky Hit Chance", is_greater_affix=True),
            Affix("attack_speed", "Attack Speed", "* +15.0% Attack Speed", is_greater_affix=True),
        ],
    )
    a1 = evaluate_trade_value(uniq, lang="tr")
    assert a1 is not None and a1.tier == "VERY_HIGH" and "2GA Unique" in a1.headline

    # 2. 3GA Ancestral Legendary -> VERY_HIGH
    tri_ga = Item(
        name="Boneweave Gauntlets",
        rarity="legendary",
        slot="gloves",
        item_type="Ancestral Legendary Gloves",
        item_power=800,
        affixes=[
            Affix("intelligence", "Intelligence", "* +160 Intelligence", is_greater_affix=True),
            Affix("critical_strike_chance", "Critical Strike Chance", "* +12.0% Critical Strike Chance", is_greater_affix=True),
            Affix("attack_speed", "Attack Speed", "* +13.5% Attack Speed", is_greater_affix=True),
        ],
    )
    a2 = evaluate_trade_value(tri_ga, lang="en")
    assert a2 is not None and a2.tier == "VERY_HIGH" and "3GA" in a2.headline

    # 3. 2GA Universal Meta (Max Life + Strength) -> HIGH
    two_ga = Item(
        name="Doomplate",
        rarity="legendary",
        slot="chest",
        item_type="Ancestral Legendary Chest Armor",
        item_power=800,
        affixes=[
            Affix("maximum_life", "Maximum Life", "* +1,310 Maximum Life", is_greater_affix=True),
            Affix("strength", "Strength", "* +160 Strength", is_greater_affix=True),
        ],
    )
    a3 = evaluate_trade_value(two_ga, lang="en")
    assert a3 is not None and a3.tier == "HIGH"

    # 4. Double-Passive Amulet (even 0GA) -> HIGH
    dbl_amu = Item(
        name="Blood Amulet",
        rarity="legendary",
        slot="amulet",
        item_type="Ancestral Legendary Amulet",
        item_power=800,
        affixes=[
            Affix("to_heavy_handed", "To Heavy Handed", "+2 to Heavy Handed"),
            Affix("to_counteroffensive", "To Counteroffensive", "+2 to Counteroffensive"),
        ],
    )
    a4 = evaluate_trade_value(dbl_amu, lang="tr")
    assert a4 is not None and "Çift Pasif" in a4.headline

    # 5. Mythic Unique is Account Bound -> None
    mythic = Item(
        name="Harlequin Crest",
        rarity="mythic",
        slot="helm",
        item_type="Ancestral Mythic Unique Helm",
        item_power=800,
        affixes=[
            Affix("cooldown_reduction", "Cooldown Reduction", "* +20% Cooldown Reduction", is_greater_affix=True),
            Affix("maximum_life", "Maximum Life", "* +1,310 Maximum Life", is_greater_affix=True),
        ],
    )
    assert evaluate_trade_value(mythic, lang="en") is None


# ---------------------------------------------------------------------------
# V3-4: Live Codex of Power Roll Tracker + Evaluator Integration
# ---------------------------------------------------------------------------
def test_codex_tracker_upgrade_detection_and_persistence(tmp_path: Path):
    codex_path = tmp_path / "codex_rolls.json"
    tracker = CodexTracker(codex_path)

    # First scan records 18%
    info1 = tracker.check_and_record("Aspect of Fierce Winds", 18.0)
    assert info1 is not None and info1.is_first_record and info1.is_upgrade

    # Reload from disk and scan higher roll 24% -> +6 upgrade
    tracker2 = CodexTracker(codex_path)
    assert tracker2.get_best("Aspect of Fierce Winds") == pytest.approx(18.0)
    info2 = tracker2.check_and_record("Aspect of Fierce Winds", 24.0)
    assert info2 is not None and info2.is_upgrade and not info2.is_first_record
    assert info2.delta == pytest.approx(6.0)
    assert "CODEX YÜKSELTME" in info2.format_message(lang="tr")

    # Lower roll 20% -> NOT an upgrade, keeps 24%
    info3 = tracker2.check_and_record("Aspect of Fierce Winds", 20.0)
    assert info3 is not None and not info3.is_upgrade
    assert tracker2.get_best("Aspect of Fierce Winds") == pytest.approx(24.0)

    # Integration with evaluate_item (both TradeAlert & CodexUpgrade populate cleanly!)
    profile = load_build_profile(BARB_BUILD)
    item = Item(
        name="Sovereign Vambraces",
        rarity="legendary",
        slot="gloves",
        item_type="Ancestral Legendary Gloves",
        item_power=800,
        affixes=[
            Affix("intelligence", "Intelligence", "* +160 Intelligence", is_greater_affix=True),
            Affix("critical_strike_chance", "Critical Strike Chance", "* +12.0% Critical Strike Chance", is_greater_affix=True),
            Affix("attack_speed", "Attack Speed", "* +13.5% Attack Speed", is_greater_affix=True),
        ],
        aspect=Aspect(
            text="Your War Cry increases damage by 30% [15 - 35]%.",
            matched_name="Aspect of Fierce Winds",
            values=[30.0],
        ),
    )
    ev = evaluate_item(item, profile, lang="tr", codex_tracker=tracker2)
    assert ev.trade_alert is not None
    assert ev.codex_upgrade is not None and ev.codex_upgrade.is_upgrade and ev.codex_upgrade.delta == pytest.approx(6.0)


# ---------------------------------------------------------------------------
# V3-6: Multi-Slot Equipment & Multi-Character GearLedger
# ---------------------------------------------------------------------------
def test_gear_ledger_twin_slots_and_multi_character(tmp_path: Path):
    ledger_path = tmp_path / "character_gear.json"
    ledger = GearLedger(ledger_path)
    profile = load_build_profile(BARB_BUILD)
    bid = profile.id

    ring_a = Item(name="Band of First Breath", rarity="legendary", slot="ring", item_type="Ancestral Legendary Ring", item_power=800, is_equipped=True)
    ring_b = Item(name="Signet of Second Wind", rarity="legendary", slot="ring", item_type="Ancestral Legendary Ring", item_power=800, is_equipped=True)
    bludgeon = Item(name="Titan Hammer", rarity="legendary", slot="two_handed_weapon", item_type="Ancestral Legendary Two-Handed Mace", item_power=800, is_equipped=True)
    slashing = Item(name="Grand Cleaver", rarity="legendary", slot="two_handed_weapon", item_type="Ancestral Legendary Two-Handed Axe", item_power=800, is_equipped=True)

    assert ledger.record_equipped(bid, ring_a, character="Season Barb") is True
    assert ledger.record_equipped(bid, ring_b, character="Season Barb") is True
    assert ledger.record_equipped(bid, bludgeon, character="Season Barb") is True
    assert ledger.record_equipped(bid, slashing, character="Season Barb") is True

    stored_slots = set(ledger.get_all_equipped(bid, character="Season Barb").keys())
    assert {"ring_1", "ring_2", "two_handed_bludgeoning", "two_handed_slashing"}.issubset(stored_slots)

    # Second character profile stays completely isolated
    rogue_ring = Item(name="Shadow Loop", rarity="legendary", slot="ring", item_type="Legendary Ring", item_power=750, is_equipped=True)
    ledger.record_equipped(bid, rogue_ring, character="Alt Rogue")

    # Reload from disk and verify both twin slots and character isolation
    reloaded = GearLedger(ledger_path)
    chars = reloaded.list_characters()
    assert "Season Barb" in chars and "Alt Rogue" in chars
    barb_rings = reloaded.get_equipped_list(bid, "ring", character="Season Barb")
    rogue_rings = reloaded.get_equipped_list(bid, "ring", character="Alt Rogue")
    assert len(barb_rings) == 2
    assert len(rogue_rings) == 1 and rogue_rings[0].item.name == "Shadow Loop"

    # Audit uses the specified character cleanly
    rep = audit_character(profile, reloaded, lang="tr", character="Season Barb")
    assert rep.scanned_slots >= 2


# ---------------------------------------------------------------------------
# V3-2: Character Stats Panel ('C') OCR Parser & Live Synthetic Image Scan
# ---------------------------------------------------------------------------
def test_character_stats_parser_and_ocr_grouping():
    def _ln(txt: str, x1: int, y1: int, x2: int, y2: int) -> OcrLine:
        return OcrLine(text=txt, raw_text=txt, confidence=0.99, bbox=BBox(x1, y1, x2, y2))

    # Two-column OCR lines (label left, value right)
    lines = [
        _ln("Armor", 20, 40, 120, 62),
        _ln("915", 360, 42, 410, 62),
        _ln("Maximum Life", 20, 80, 180, 102),
        _ln("18,450", 340, 81, 415, 102),
        _ln("Fire Resistance", 20, 120, 190, 142),
        _ln("70.0%", 345, 121, 415, 142),
        _ln("Cold Resistance", 20, 160, 190, 182),
        _ln("42.5%", 345, 162, 415, 182),
        _ln("Lightning Resistance", 20, 200, 230, 222),
        _ln("70.0%", 345, 201, 415, 222),
        _ln("Poison Resistance", 20, 240, 210, 262),
        _ln("58.0%", 345, 242, 415, 262),
        _ln("Shadow Resistance", 20, 280, 210, 302),
        _ln("70.0%", 345, 281, 415, 302),
        _ln("Critical Strike Chance", 20, 320, 240, 342),
        _ln("64.5%", 345, 321, 415, 342),
        _ln("Attack Speed Bonus", 20, 360, 230, 382),
        _ln("38.2%", 345, 361, 415, 382),
        _ln("Cooldown Reduction", 20, 400, 230, 422),
        _ln("41.0%", 345, 401, 415, 422),
    ]
    snap = parse_character_stats_ocr(OcrResult(lines=lines, engine="mock", elapsed_ms=1.0))
    assert snap.found_any
    assert snap.armor == 915
    assert snap.maximum_life == 18450
    assert snap.resistances["Fire"] == pytest.approx(70.0)
    assert snap.resistances["Cold"] == pytest.approx(42.5)
    assert snap.resistances["Poison"] == pytest.approx(58.0)
    assert snap.critical_strike_chance == pytest.approx(64.5)
    assert snap.attack_speed_bonus == pytest.approx(38.2)
    assert snap.cooldown_reduction == pytest.approx(41.0)
    assert snap.parsed_field_count >= 10
    assert "Armor: 915" in snap.format_summary("tr")

    # End-to-end OCR on a clean synthetic dark panel image via WinRT
    panel = np.full((460, 620, 3), 18, dtype=np.uint8)
    rows = [
        ("Armor", "1,040"),
        ("Maximum Life", "22,500"),
        ("Fire Resistance", "70.0%"),
        ("Cold Resistance", "52.5%"),
        ("Lightning Resistance", "70.0%"),
        ("Poison Resistance", "44.5%"),
        ("Shadow Resistance", "70.0%"),
        ("Cooldown Reduction", "35.5%"),
    ]
    for i, (k, v) in enumerate(rows):
        y = 52 + i * 48
        cv2.putText(panel, k, (24, y), cv2.FONT_HERSHEY_DUPLEX, 0.85, (235, 228, 215), 2, cv2.LINE_AA)
        cv2.putText(panel, v, (440, y), cv2.FONT_HERSHEY_DUPLEX, 0.85, (235, 228, 215), 2, cv2.LINE_AA)

    from d4companion.ocr import create_ocr_backend

    backend = create_ocr_backend("winrt")
    live_snap = scan_character_stats_image(panel, backend)
    assert live_snap.armor == 1040
    assert live_snap.resistances.get("Cold") == pytest.approx(52.5, abs=0.5)
    assert live_snap.resistances.get("Poison") == pytest.approx(44.5, abs=0.5)


# ---------------------------------------------------------------------------
# V3-1: Localhost 1-Click Browser Bookmarklet Bridge
# ---------------------------------------------------------------------------
def test_localhost_bridge_health_and_import(tmp_path: Path):
    bm = generate_bookmarklet_js(18444)
    assert bm.startswith("javascript:") and "127.0.0.1:18444/import-build" in bm

    received = []
    bridge = LocalImportBridge(builds_dir=tmp_path, on_imported=received.append, port=0)
    assert bridge.start()
    try:
        port = bridge.bound_port
        assert port > 0 and bridge.is_running

        # GET /health
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as resp:
            hdata = json.loads(resp.read().decode("utf-8"))
            assert hdata["ok"] is True and hdata["app"] == "d4companion"

        # POST /import-build with Mobalytics-style extracted page text
        payload = json.dumps(
            {
                "url": "https://mobalytics.gg/diablo-4/builds/rogue/dance-of-knives",
                "title": "Dance of Knives Rogue - Diablo 4 Build Guide",
                "text": (
                    "Dance of Knives Rogue Endgame\n"
                    "Helm: Harlequin Crest\n"
                    "Chest: Shroud of False Death\n"
                    "Gloves: Aspect of Star Shards — Dexterity, Critical Strike Chance, Attack Speed\n"
                    "Pants: Tibault's Will\n"
                    "Boots: Aspect of Frostbitten — Movement Speed, Dexterity, Armor\n"
                    "Amulet: Aspect of Synergy — Cooldown Reduction, Movement Speed\n"
                    "Ring 1: Ring of Starless Skies\n"
                ),
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/import-build",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            rdata = json.loads(resp.read().decode("utf-8"))
            assert rdata["ok"] is True
            assert rdata["slots"] >= 4
            assert len(received) == 1
            assert received[0].output_path is not None and received[0].output_path.exists()
    finally:
        bridge.stop()


# ---------------------------------------------------------------------------
# V3-5: Progression Milestones & ProgressStore
# ---------------------------------------------------------------------------
def test_progression_milestones_and_store(tmp_path: Path):
    assert len(PROGRESSION_MILESTONES) == 8
    for m in PROGRESSION_MILESTONES:
        assert m.title("en") and m.title("tr")
        assert m.action("en") and m.action("tr")

    ps = ProgressStore(tmp_path / "progress.json")
    assert ps.get_milestones_done() == set()
    ps.set_milestone_done("lv60_campaign", True)
    ps.set_milestone_done("pit20_torment1", True)
    reloaded = ProgressStore(tmp_path / "progress.json")
    assert reloaded.get_milestones_done() == {"lv60_campaign", "pit20_torment1"}


# ---------------------------------------------------------------------------
# V3-7: Multi-Resolution Tooltip Detection (1080p / 1440p / 4K / Ultrawide)
# ---------------------------------------------------------------------------
def _make_synthetic_tooltip(width: int, height: int) -> np.ndarray:
    """Create a realistic dark Diablo IV tooltip panel with sharp metallic border, dividers & bright text."""
    tt = np.full((height, width, 3), 16, dtype=np.uint8)
    cv2.rectangle(tt, (1, 1), (width - 2, height - 2), (125, 118, 108), 2)
    cv2.line(tt, (6, int(height * 0.16)), (width - 6, int(height * 0.16)), (140, 128, 110), 2)
    cv2.line(tt, (6, int(height * 0.34)), (width - 6, int(height * 0.34)), (120, 112, 100), 2)
    cv2.line(tt, (6, int(height * 0.78)), (width - 6, int(height * 0.78)), (120, 112, 100), 2)
    scale = width / 388.0
    for r in range(12):
        y = int((42 + r * 36) * scale)
        if y < height - 16:
            cv2.putText(
                tt,
                "+18.5% Critical Strike Chance",
                (int(18 * scale), y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56 * scale,
                (230, 224, 212),
                max(1, int(round(1.6 * scale))),
                cv2.LINE_AA,
            )
    return tt


@pytest.mark.parametrize(
    "res_w,res_h",
    [
        (1920, 1080),  # Full HD 16:9
        (2560, 1440),  # QHD 1440p 16:9
        (3840, 2160),  # 4K UHD 16:9
        (3440, 1440),  # 21:9 Ultrawide
    ],
)
def test_multi_resolution_fullscreen_detection(res_w: int, res_h: int):
    scale = res_h / 1080.0
    tw = int(round(388 * scale))
    th = int(round(520 * scale))

    rng = np.random.default_rng(42)
    canvas = rng.integers(58, 92, size=(res_h, res_w, 3), dtype=np.uint8)
    tt = _make_synthetic_tooltip(tw, th)
    ox = int(res_w * 0.58)
    oy = int(res_h * 0.20)
    canvas[oy : oy + th, ox : ox + tw] = tt

    det = detect_tooltips(canvas, mode="fullscreen")
    assert det.found and det.primary is not None, f"Failed at {res_w}x{res_h}: {det.failure_reason}"
    assert abs(det.primary.box.width - tw) <= int(24 * scale)
    assert abs(det.primary.box.x1 - ox) <= int(18 * scale)


def test_cropped_detection_handles_4k_tooltip_and_dpi_helper():
    crop_4k = _make_synthetic_tooltip(776, 1040)
    assert _is_likely_cropped(crop_4k) is True
    fullscreen_1080 = np.zeros((1080, 1920, 3), dtype=np.uint8)
    assert _is_likely_cropped(fullscreen_1080) is False
    assert get_system_dpi_scale() >= 1.0


# ---------------------------------------------------------------------------
# V3-8 & V3-10: Portable Build, Autostart & User Manuals
# ---------------------------------------------------------------------------
def test_v3_packaging_settings_and_user_guides(tmp_path: Path):
    cmd = build_autostart_command()
    assert "d4companion.overlay" in cmd or ".exe" in cmd
    assert (ROOT / "d4companion.spec").exists()
    assert (ROOT / "build-portable.bat").exists()

    sp = tmp_path / "user_settings.json"
    s = UserSettings(active_character="Sezon Rogue", triage_full_card=True, event_alerts=False, bridge_port=18445)
    s.save(sp)
    s2 = UserSettings.load(sp)
    assert s2.active_character == "Sezon Rogue"
    assert s2.triage_full_card is True
    assert s2.event_alerts is False
    assert s2.bridge_port == 18445

    for guide in ("USER_GUIDE_TR.md", "USER_GUIDE_EN.md"):
        txt = (ROOT / guide).read_text(encoding="utf-8")
        for token in ("F2", "F3", "F4", "F5", "127.0.0.1:18444", "ToS"):
            assert token in txt, f"Missing '{token}' in {guide}"


# ---------------------------------------------------------------------------
# V3-9 & UI Smoke Test: ControlCenterDialog & OverlayCard V3 Banners
# ---------------------------------------------------------------------------
def test_v3_ui_control_center_and_overlay_banners(tmp_path: Path):
    from PySide6.QtWidgets import QApplication
    from d4companion.data import DlcConfig
    from d4companion.overlay.control_center import ControlCenterDialog
    from d4companion.overlay.overlay_window import OverlayCard
    from d4companion.state import TownChecklist

    app = QApplication.instance() or QApplication([])
    profile = load_build_profile(BARB_BUILD)
    ledger = GearLedger(tmp_path / "gear.json")
    progress = ProgressStore(tmp_path / "progress.json")
    codex = CodexTracker(tmp_path / "codex.json")
    codex.check_and_record("Aspect of Fierce Winds", 18.0)

    dlg = ControlCenterDialog(
        builds_dir=ROOT / "builds",
        active_build=profile,
        dlc_config=DlcConfig(),
        progress=progress,
        ledger=ledger,
        town_checklist=TownChecklist(),
        lang="tr",
        active_character="Sezon Barb",
        triage_full_card=True,
        bridge_enabled=True,
        bridge_running=True,
        on_scan_stats_c=lambda: None,
    )
    for page_idx in range(6):
        dlg._switch_page(page_idx)
        app.processEvents()
    dlg.close()

    # OverlayCard renders both purple Trade Alert and blue Codex Upgrade banners cleanly
    item = Item(
        name="Boneweave Gauntlets",
        rarity="legendary",
        slot="gloves",
        item_type="Ancestral Legendary Gloves",
        item_power=800,
        affixes=[
            Affix("intelligence", "Intelligence", "* +160 Intelligence", is_greater_affix=True),
            Affix("critical_strike_chance", "Critical Strike Chance", "* +12.0% Critical Strike Chance", is_greater_affix=True),
            Affix("attack_speed", "Attack Speed", "* +13.5% Attack Speed", is_greater_affix=True),
        ],
        aspect=Aspect(
            text="War Cry boosts damage by 28% [15 - 35]%.",
            matched_name="Aspect of Fierce Winds",
            values=[28.0],
        ),
    )
    ev = evaluate_item(item, profile, lang="tr", codex_tracker=codex)
    card = OverlayCard(hotkey_label="F2", lang="tr")
    body_html = card.render_evaluation_html(ev, elapsed_ms=72.0)
    assert "TİCARET DEĞERİ" in body_html
    assert "CODEX YÜKSELTME" in body_html
    card.show_evaluation(ev, elapsed_ms=72.0, duration_ms=0)
    app.processEvents()
    card.hide()
