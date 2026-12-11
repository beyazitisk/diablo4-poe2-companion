from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication

from d4companion.data import DlcConfig
from d4companion.overlay.control_center import ControlCenterDialog
from d4companion.overlay.onboarding_wizard import (
    OnboardingWizardDialog,
    build_sample_demo_evaluation,
)
from d4companion.state import GearLedger, ProgressStore, TownChecklist, UserSettings


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_settings_persists_independent_game_ocr_language(tmp_path: Path) -> None:
    cfg_path = tmp_path / "user_settings.json"
    s = UserSettings.load(cfg_path)
    assert s.language == "en"
    assert s.game_ocr_language == "en"
    assert s.onboarding_seen is False

    # UI language TR + Game OCR language EN (independent!)
    s.language = "tr"
    s.game_ocr_language = "en"
    s.onboarding_seen = True
    s.save()

    s2 = UserSettings.load(cfg_path)
    assert s2.language == "tr"
    assert s2.game_ocr_language == "en"
    assert s2.onboarding_seen is True

    # UI language EN + Game OCR language TR (also independent!)
    s2.language = "en"
    s2.game_ocr_language = "tr"
    s2.save()

    s3 = UserSettings.load(cfg_path)
    assert s3.language == "en"
    assert s3.game_ocr_language == "tr"


def test_onboarding_wizard_five_steps_and_callbacks(tmp_path: Path) -> None:
    _ensure_qapp()
    events: dict[str, object] = {}

    wiz = OnboardingWizardDialog(
        builds_dir=tmp_path / "builds",
        lang="tr",
        game_ocr_language="en",
        dlc_config=DlcConfig(vessel_of_hatred=False, lord_of_hatred=False),
        loot_strictness="balanced",
        prefer_secondary_monitor=True,
        on_set_language=lambda code: events.setdefault("langs", []).append(code),  # type: ignore[attr-defined]
        on_set_game_ocr_language=lambda code: events.setdefault("ocr_langs", []).append(code),  # type: ignore[attr-defined]
        on_toggle_voh=lambda v: events.update({"voh": v}),
        on_toggle_loh=lambda v: events.update({"loh": v}),
        on_toggle_prefer_secondary=lambda v: events.update({"sec_mon": v}),
        on_set_strictness=lambda m: events.update({"strict": m}),
        on_test_demo_card=lambda ev: events.update({"demo_verdict": ev.verdict}),
        on_finished_onboarding=lambda open_hub: events.update({"finished_open_hub": open_hub}),
    )

    try:
        assert wiz.current_step == 0
        assert wiz.STEP_COUNT == 5

        # Step 1: Independent OCR language switch does NOT change UI language
        wiz._ocr_lang_cb.setCurrentIndex(1)  # "tr"
        assert wiz.game_ocr_language == "tr"
        assert wiz.lang == "tr"
        assert events["ocr_langs"] == ["tr"]

        # Switch UI language to EN while keeping OCR language TR
        wiz._pick_ui_lang("en")
        assert wiz.lang == "en"
        assert wiz.game_ocr_language == "tr"
        assert events["langs"] == ["en"]

        # Step 2: Live demo card button triggers on_test_demo_card
        wiz.next_step()
        assert wiz.current_step == 1
        wiz._on_demo_card_click()
        assert events["demo_verdict"] == "KEEP"

        # Step 3: Bookmarklet copy works
        wiz.next_step()
        assert wiz.current_step == 2
        wiz._on_copy_bookmarklet()
        assert "18444" in (QApplication.clipboard().text() or "")

        # Step 4: 4-tab simulator (D4 Compact, Detailed, Triage + PoE 2 Ctrl+Alt+C) + strictness picker
        wiz.next_step()
        assert wiz.current_step == 3
        assert wiz._preview_tabs.count() == 4
        wiz._wiz_strict_cb.setCurrentIndex(0)  # relaxed
        assert events["strict"] == "relaxed"

        # Step 5: Finish button invokes on_finished_onboarding(open_hub=True)
        wiz.next_step()
        assert wiz.current_step == 4
        wiz._on_next_or_finish()
        assert events["finished_open_hub"] is True
    finally:
        wiz.close()


def test_sample_demo_evaluation_produces_upgrade_keep() -> None:
    ev_tr = build_sample_demo_evaluation("tr")
    ev_en = build_sample_demo_evaluation("en")
    assert ev_tr.verdict == "KEEP"
    assert ev_en.verdict == "KEEP"
    assert ev_tr.upgrade_comparison is not None
    assert ev_tr.upgrade_comparison.status == "UPGRADE"


def test_control_center_tutorial_button_and_independent_ocr_lang_selector(tmp_path: Path) -> None:
    _ensure_qapp()
    captured: dict[str, object] = {"opened_tutorial": 0, "ocr_lang": None}

    dlg = ControlCenterDialog(
        builds_dir=tmp_path / "builds",
        active_build=None,
        dlc_config=DlcConfig(),
        progress=ProgressStore(tmp_path / "progress.json"),
        ledger=GearLedger(tmp_path / "ledger.json"),
        town_checklist=TownChecklist(),
        lang="tr",
        game_ocr_language="en",
        effective_game="d4",
        initial_page=2,  # Settings page
        on_set_game_ocr_language=lambda c: captured.update({"ocr_lang": c}),
        on_open_onboarding=lambda: captured.update({"opened_tutorial": int(captured["opened_tutorial"]) + 1}),  # type: ignore[arg-type]
    )
    try:
        # Top bar '? Eğitim' button is wired
        assert hasattr(dlg, "_tutorial_btn")
        assert "Eğitim" in dlg._tutorial_btn.text()
        dlg._tutorial_btn.click()
        assert captured["opened_tutorial"] == 1

        # Settings OCR language dropdown is independent of UI language
        assert hasattr(dlg, "_ocr_lang_cb")
        assert dlg._ocr_lang_cb.currentData() == "en"
        dlg._ocr_lang_cb.setCurrentIndex(1)
        assert dlg.game_ocr_language == "tr"
        assert captured["ocr_lang"] == "tr"
        assert dlg.lang == "tr"
    finally:
        dlg.close()
