from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from d4companion.builds import AffixPriority, BuildProfile, SlotRules, UniqueTarget, evaluate_item
from d4companion.ocr import BBox, OcrLine, OcrResult, WinRtOcrBackend, is_winrt_language_available
from d4companion.parsing.affix_catalog import (
    infer_rarity,
    infer_slot,
    match_affix_label,
    normalize_item_name,
    tr_fold,
    tr_lower,
)
from d4companion.parsing.tooltip_parser import _to_float, parse_tooltip
from d4companion.pipeline import TooltipScanner


def _make_ocr_result(lines: list[str], *, x1: float = 28.0) -> OcrResult:
    ocr_lines = [
        OcrLine(
            text=txt,
            raw_text=txt,
            confidence=1.0,
            bbox=BBox(x1=x1, y1=16.0 + i * 24.0, x2=390.0, y2=36.0 + i * 24.0),
        )
        for i, txt in enumerate(lines)
    ]
    return OcrResult(lines=ocr_lines, engine="synthetic_tr", elapsed_ms=1.0, language="tr-TR")


def test_turkish_case_folding_and_number_parsing() -> None:
    # Classic Python 'İ'.lower() combining dot bug must be completely avoided
    assert tr_lower("İSİMSİZLERİN KUKULETASI") == "isimsizlerin kukuletası"
    assert tr_fold("İSİMSİZLERİN KUKULETASI") == "isimsizlerin kukuletasi"
    assert tr_fold("Şanslı Vuruş: Zekâ & Güç") == "sansli vurus: zeka & guc"

    # Turkish thousands '.' vs decimal ',' vs APS '0.90'
    assert _to_float("1.040", ocr_lang="tr") == 1040.0
    assert _to_float("12,5", ocr_lang="tr") == 12.5
    assert _to_float("1.040,5", ocr_lang="tr") == 1040.5
    assert _to_float("0.90", ocr_lang="tr") == 0.90
    assert _to_float("1,10", ocr_lang="tr") == 1.10
    # English behavior unchanged
    assert _to_float("1,040", ocr_lang="en") == 1040.0
    assert _to_float("12.5", ocr_lang="en") == 12.5


def test_turkish_rarities_and_slots_mapping() -> None:
    assert infer_rarity("Mitik İki Elli Kılıç", ocr_lang="tr") == "mythic"
    assert infer_rarity("Eşsiz Miğfer", ocr_lang="tr") == "unique"
    assert infer_rarity("Atasal Efsanevi Eldiven", ocr_lang="tr") == "legendary"
    assert infer_rarity("Nadir Yüzük", ocr_lang="tr") == "rare"
    assert infer_rarity("Sihirli Muska", ocr_lang="tr") == "magic"

    assert infer_slot("İki Elli Efsanevi Arbalet", ocr_lang="tr") == "two_handed_weapon"
    assert infer_slot("Atasal Efsanevi Yay", ocr_lang="tr") == "two_handed_weapon"
    assert infer_slot("Mitik İki Elli Kılıç", ocr_lang="tr") == "two_handed_weapon"
    assert infer_slot("Efsanevi Kılıç", ocr_lang="tr") == "one_handed_weapon"
    assert infer_slot("Efsanevi Hançer", ocr_lang="tr") == "one_handed_weapon"
    assert infer_slot("Eşsiz Miğfer", ocr_lang="tr") == "helm"
    assert infer_slot("Efsanevi Göğüs Zırhı", ocr_lang="tr") == "chest"
    assert infer_slot("Efsanevi Eldiven", ocr_lang="tr") == "gloves"
    assert infer_slot("Efsanevi Pantolon", ocr_lang="tr") == "pants"
    assert infer_slot("Efsanevi Çizme", ocr_lang="tr") == "boots"
    assert infer_slot("Efsanevi Muska", ocr_lang="tr") == "amulet"
    assert infer_slot("Efsanevi Yüzük", ocr_lang="tr") == "ring"
    assert infer_slot("Efsanevi Kalkan", ocr_lang="tr") == "offhand"


def test_turkish_affixes_and_diacritic_resilience() -> None:
    cases = [
        ("Güç", "strength"),
        ("Çeviklik", "dexterity"),
        ("Zekâ", "intelligence"),
        ("Zeka", "intelligence"),
        ("İrade", "willpower"),
        ("Tüm Nitelikler", "all_stats"),
        ("Maksimum Can", "maximum_life"),
        ("Kritik Vuruş Şansı", "critical_strike_chance"),
        ("Kritik Vuruş İhtimali", "critical_strike_chance"),
        ("Kritik Vurus Sansi", "critical_strike_chance"),  # OCR dropped ş/ı
        ("Kritik Vuruş Hasarı", "critical_strike_damage"),
        ("Savunmasız Hasarı", "vulnerable_damage"),
        ("Hassas Hasar", "vulnerable_damage"),
        ("Aşırı Güç Hasarı", "overpower_damage"),
        ("Bekleme Süresi Azaltma", "cooldown_reduction"),
        ("Bekleme Suresi Azaltma", "cooldown_reduction"),  # OCR dropped ü
        ("Saldırı Hızı", "attack_speed"),
        ("Hareket Hızı", "movement_speed"),
        ("Tüm Elementlere Direnç", "resistance_to_all_elements"),
        ("Şanslı Vuruş: +%40 ihtimalle 2.500 Ateş Hasarı verir", "lucky_hit_deal_fire_damage"),
        ("Gölge Aşılama yeteneğine", "to_shadow_imbuement"),
        ("Aşılama Becerilerine (Sadece Haydut)", "to_imbuement_skills"),
        ("Tüm Becerilere", "to_all_skills"),
    ]
    for tr_label, expected_key in cases:
        key, _disp, score = match_affix_label(tr_label, ocr_lang="tr")
        assert key == expected_key, f"{tr_label!r} mapped to {key!r} (score={score}), expected {expected_key!r}"
        assert score >= 82.0


def test_turkish_unique_and_mythic_name_canonicalization() -> None:
    assert normalize_item_name("BÜYÜKBABA", rarity="mythic", ocr_lang="tr") == "THE GRANDFATHER"
    assert normalize_item_name("KIYAMET GETİREN", rarity="mythic", ocr_lang="tr") == "DOOMBRINGER"
    assert normalize_item_name("TYRAEL'İN GÜCÜ", rarity="mythic", ocr_lang="tr") == "TYRAEL'S MIGHT"
    assert normalize_item_name("İSİMSİZLERİN KUKULETASI", rarity="unique", ocr_lang="tr") == "COWL OF THE NAMELESS"
    assert normalize_item_name("ISIMSIZLERIN KUKULETASI", rarity="unique", ocr_lang="tr") == "COWL OF THE NAMELESS"


def test_parse_turkish_legendary_gloves_with_suffix_skills_and_footer_stop() -> None:
    ocr = _make_ocr_result(
        [
            "KUŞANILDI",
            "GÖLGE AVCI ELDİVENİ",
            "Atasal Efsanevi Eldiven",
            "850 Eşya Gücü",
            "420 Zırh (+%3,2 Dayanıklılık)",
            "+98 Çeviklik [83 - 105]",
            "+%11,5 Kritik Vuruş Şansı [%8,0 - %12,0]",
            "+1.040 Maksimum Can [873 - 1.070]",
            "Gölge Aşılama yeteneğine +2 [1 - 2] (Sadece Haydut)",
            "İşlenmiş: Çekirdek beceriler %35 daha fazla hasar verir.",
            "Boş Yuva",
            "Kuşanıldığında kaybedilen özellikler:",
            "+850 Zehir Direnci",
            "Gereken Seviye 60",
            "Hesaba Bağlı",
            "Satış Değeri: 24.500",
        ]
    )
    item = parse_tooltip(ocr, ocr_lang="tr")

    assert item.is_equipped is True
    assert item.rarity == "legendary"
    assert item.is_ancestral is True
    assert item.slot == "gloves"
    assert item.item_power == 850
    assert item.required_level == 60
    assert len(item.stats) == 1
    assert item.stats[0].kind == "armor"
    assert item.stats[0].value == 420.0

    # Verify footer stopped cleanly BEFORE '+850 Zehir Direnci' inside 'Kuşanıldığında kaybedilen özellikler'
    keys = [a.canonical_name for a in item.affixes]
    assert keys == ["dexterity", "critical_strike_chance", "maximum_life", "to_shadow_imbuement"]
    assert "poison_resistance" not in keys

    # Verify exact Turkish numeric parsing
    assert item.affixes[0].value == 98.0
    assert item.affixes[1].value == 11.5
    assert item.affixes[1].is_percent is True
    assert item.affixes[1].roll_range is not None
    assert item.affixes[1].roll_range.min_value == 8.0
    assert item.affixes[1].roll_range.max_value == 12.0
    assert item.affixes[2].value == 1040.0
    assert item.affixes[3].value == 2.0

    assert item.aspect is not None
    assert item.aspect.is_imprinted is True


def test_parse_turkish_two_handed_crossbow_and_wrapped_affixes() -> None:
    ocr = _make_ocr_result(
        [
            "EZİCİ GÖLGE ARBALETİ",
            "Atasal İki Elli Efsanevi Arbalet",
            "Eşya Gücü: 800",
            "2.640 Saniye Başına Hasar",
            "[2.100 - 2.900] Vuruş Başına Hasar",
            "0,90 Saniyede Saldırı (Yavaş",
            "Silah)",
            "+%110 Kritik Vuruş",
            "Hasarı [%90 - %130]",
            "+186 Çeviklik [153 - 205]",
            "+1.680 Maksimum Can [1.400 - 1.850]",
            "x%20 Gölge Hasarı Çarpanı [%15 - %25]",
            "Tavlama: 2/5",
            "Gereken Seviye 60",
        ]
    )
    item = parse_tooltip(ocr, ocr_lang="tr")

    assert item.slot == "two_handed_weapon"
    assert item.rarity == "legendary"
    assert item.item_power == 800
    assert item.tempers_current == 2
    assert item.tempers_max == 5

    stat_kinds = {s.kind: s for s in item.stats}
    assert stat_kinds["dps"].value == 2640.0
    assert stat_kinds["damage_per_hit"].range is not None
    assert stat_kinds["damage_per_hit"].range.min_value == 2100.0
    assert stat_kinds["damage_per_hit"].range.max_value == 2900.0
    assert stat_kinds["attacks_per_second"].value == 0.90

    keys = [a.canonical_name for a in item.affixes]
    assert keys == ["critical_strike_damage", "dexterity", "maximum_life", "shadow_damage_multiplier"]
    assert item.affixes[0].value == 110.0 and item.affixes[0].is_percent is True
    assert item.affixes[3].value == 20.0 and item.affixes[3].is_multiplicative is True and item.affixes[3].is_percent is True


def test_turkish_tooltip_evaluates_identically_against_english_maxroll_build() -> None:
    """Turkish in-game tooltip MUST produce the exact same KEEP / ENCHANT / SALVAGE decision
    against an English Maxroll build YAML with zero build translation."""
    en_build = BuildProfile(
        id="shadow_rogue_en",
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
                    AffixPriority("maximum_life", "high", display_name="Maximum Life"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                    AffixPriority("to_shadow_imbuement", "core", display_name="to Shadow Imbuement"),
                ],
                preferred_uniques=[UniqueTarget(name="Cowl of the Nameless")],
            )
        },
    )

    tr_good_helm = parse_tooltip(
        _make_ocr_result(
            [
                "İSİMSİZLERİN KUKULETASI",
                "Eşsiz Miğfer",
                "850 Eşya Gücü",
                "480 Zırh",
                "+94 Çeviklik [83 - 99]",
                "+1.080 Maksimum Can [873 - 1.120]",
                "+%8,5 Bekleme Süresi Azaltma [%6,0 - %10,0]",
                "Aşılama Becerilerine +2 [1 - 2]",
                "Gereken Seviye 60",
            ]
        ),
        ocr_lang="tr",
    )
    assert tr_good_helm.name == "COWL OF THE NAMELESS"
    ev_good = evaluate_item(tr_good_helm, en_build, lang="tr", strictness="balanced")
    assert ev_good.verdict == "KEEP"

    # Turkish Mythic auto-protection even on an unrelated Rogue build!
    tr_mythic = parse_tooltip(
        _make_ocr_result(
            [
                "BÜYÜKBABA",
                "Mitik Eşsiz İki Elli Kılıç",
                "800 Eşya Gücü",
                "+380 Tüm Nitelikler",
                "+3.200 Maksimum Can",
                "+%150 Hasar",
                "Gereken Seviye 35",
            ]
        ),
        ocr_lang="tr",
    )
    assert tr_mythic.name == "THE GRANDFATHER"
    assert tr_mythic.rarity == "mythic"
    ev_mythic = evaluate_item(tr_mythic, en_build, lang="tr", strictness="strict")
    assert ev_mythic.verdict == "KEEP"

    # Turkish trash helm should SALVAGE
    tr_junk = parse_tooltip(
        _make_ocr_result(
            [
                "PASLI BAŞLIK",
                "Nadir Miğfer",
                "780 Eşya Gücü",
                "310 Zırh",
                "+45 Dikenler",
                "+%4,0 İyileştirme Alımı",
                "+220 Zehir Direnci",
                "Gereken Seviye 60",
            ]
        ),
        ocr_lang="tr",
    )
    ev_junk = evaluate_item(tr_junk, en_build, lang="tr", strictness="balanced")
    assert ev_junk.verdict == "SALVAGE"


_KEEP_QAPP: QApplication | None = None
_LOADED_TTF_FAMILY: str | None = None


def _render_turkish_tooltip_bgr(
    lines: list[tuple[str, str, int, bool]],
    *,
    border_hex: str = "#c96f28",
    width: int = 560,
) -> np.ndarray:
    """Render a realistic dark Diablo IV-styled tooltip card as a BGR numpy array using Qt QPainter.
    Loads Windows TrueType Segoe UI explicitly so QT_QPA_PLATFORM=offscreen renders crisp Turkish glyphs
    with ZERO windows popping up on any monitor."""
    global _KEEP_QAPP, _LOADED_TTF_FAMILY
    app = QApplication.instance()
    if app is None:
        _KEEP_QAPP = QApplication([])
    if _LOADED_TTF_FAMILY is None:
        for ttf in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/tahoma.ttf"):
            if Path(ttf).is_file():
                fid = QFontDatabase.addApplicationFont(ttf)
                fams = QFontDatabase.applicationFontFamilies(fid)
                if fams:
                    _LOADED_TTF_FAMILY = fams[0]
                    break
        if _LOADED_TTF_FAMILY is None:
            _LOADED_TTF_FAMILY = "Segoe UI"

    height = 44 + len(lines) * 34 + 24
    img = QImage(width, height, QImage.Format.Format_RGBA8888)
    img.fill(QColor("#110f0d"))

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    # Dark outer frame with D4 rarity border
    p.setPen(QPen(QColor(border_hex), 4))
    p.drawRect(3, 3, width - 7, height - 7)

    y = 38
    for text, color_hex, pt_size, is_bold in lines:
        font = QFont(_LOADED_TTF_FAMILY, pt_size)
        font.setBold(is_bold)
        p.setFont(font)
        p.setPen(QColor(color_hex))
        p.drawText(26, y, text)
        y += 34
    p.end()

    ptr = img.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape((height, width, 4))
    return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)


@pytest.mark.skipif(
    not is_winrt_language_available("tr-TR"),
    reason="Windows WinRT Turkish ('tr-TR') OCR language pack is not installed on this machine.",
)
def test_real_winrt_turkish_ocr_end_to_end_on_rendered_tooltips(tmp_path: Path) -> None:
    """CRITICAL TEST PHASE: Run REAL Windows WinRT (tr-TR) OCR on rendered dark Diablo IV Turkish tooltip PNGs
    and verify end-to-end Detection -> WinRT tr-TR OCR -> Parser -> English Build Evaluation."""
    backend = WinRtOcrBackend(preferred_language="tr-TR")
    assert backend._fold_diacritics is False
    assert backend._language.lower().startswith("tr")

    # 1. Rendered Turkish Legendary Gloves (tests ğ, ş, ı, İ, ö, ü, ç, +%12,5, +1.040, Eşya Gücü, Gereken Seviye)
    gloves_bgr = _render_turkish_tooltip_bgr(
        [
            ("GÖLGE AVCI ELDİVENİ", "#e87a24", 15, True),
            ("Atasal Efsanevi Eldiven", "#c98b59", 12, False),
            ("850 Eşya Gücü", "#dcd3c4", 12, False),
            ("420 Zırh", "#f2ece4", 12, False),
            ("+96 Çeviklik [83 - 105]", "#e8e3dc", 12, False),
            ("+%11,5 Kritik Vuruş Şansı [%8,0 - %12,0]", "#e8e3dc", 12, False),
            ("+1.040 Maksimum Can [873 - 1.070]", "#e8e3dc", 12, False),
            ("+%8,5 Bekleme Süresi Azaltma [%6,0 - %10,0]", "#e8e3dc", 12, False),
            ("Gereken Seviye 60", "#a89f94", 11, False),
        ],
        border_hex="#d46a1c",
    )
    gloves_path = tmp_path / "tr_gloves.png"
    cv2.imwrite(str(gloves_path), gloves_bgr)

    en_build = BuildProfile(
        id="shadow_rogue_test",
        name="Shadow Rogue",
        class_name="Rogue",
        min_item_power=750,
        slots={
            "gloves": SlotRules(
                slot="gloves",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("critical_strike_chance", "core", display_name="Critical Strike Chance"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                    AffixPriority("maximum_life", "high", display_name="Maximum Life"),
                    AffixPriority("cooldown_reduction", "core", display_name="Cooldown Reduction"),
                ],
            ),
            "helm": SlotRules(
                slot="helm",
                min_rarity="rare",
                min_matches_keep=3,
                affixes=[
                    AffixPriority("cooldown_reduction", "core", display_name="Cooldown Reduction"),
                    AffixPriority("dexterity", "high", display_name="Dexterity"),
                    AffixPriority("maximum_life", "high", display_name="Maximum Life"),
                ],
                preferred_uniques=[UniqueTarget(name="Cowl of the Nameless")],
            ),
        },
    )

    scanner = TooltipScanner(engine="winrt", build=en_build, lang="tr", ocr_lang="tr")
    res = scanner.scan_file(gloves_path, mode="cropped")
    assert res.found and res.primary is not None and res.primary_evaluation is not None
    it = res.primary
    assert it.rarity == "legendary", f"raw lines: {it.raw_ocr_lines}"
    assert it.slot == "gloves", f"raw lines: {it.raw_ocr_lines}"
    assert it.item_power == 850, f"raw lines: {it.raw_ocr_lines}"
    assert it.required_level == 60
    parsed_keys = {a.canonical_name for a in it.affixes}
    assert {"dexterity", "critical_strike_chance", "maximum_life", "cooldown_reduction"}.issubset(
        parsed_keys
    ), f"parsed_keys={parsed_keys}, raw={it.raw_ocr_lines}"
    assert res.primary_evaluation.verdict == "KEEP"
    # Verify WinRT '+9611,5' -> '+%11,5' fix recovered exact percentage value!
    csc = next(a for a in it.affixes if a.canonical_name == "critical_strike_chance")
    assert csc.value == 11.5 and csc.is_percent is True
    life = next(a for a in it.affixes if a.canonical_name == "maximum_life")
    assert life.value == 1040.0

    # 2. Rendered Turkish Unique Helm (İSİMSİZLERİN KUKULETASI -> COWL OF THE NAMELESS)
    unique_bgr = _render_turkish_tooltip_bgr(
        [
            ("İSİMSİZLERİN KUKULETASI", "#d8b46c", 15, True),
            ("Eşsiz Miğfer", "#c7a35a", 12, False),
            ("850 Eşya Gücü", "#dcd3c4", 12, False),
            ("480 Zırh", "#f2ece4", 12, False),
            ("+94 Çeviklik [83 - 99]", "#e8e3dc", 12, False),
            ("+%9,0 Bekleme Süresi Azaltma [%6,0 - %10,0]", "#e8e3dc", 12, False),
            ("+1.080 Maksimum Can [873 - 1.120]", "#e8e3dc", 12, False),
            ("Gereken Seviye 60", "#a89f94", 11, False),
        ],
        border_hex="#b58d46",
    )
    unique_path = tmp_path / "tr_unique_helm.png"
    cv2.imwrite(str(unique_path), unique_bgr)

    res_u = scanner.scan_file(unique_path, mode="cropped")
    assert res_u.found and res_u.primary is not None and res_u.primary_evaluation is not None
    assert res_u.primary.rarity == "unique", f"raw={res_u.primary.raw_ocr_lines}"
    assert res_u.primary.slot == "helm", f"raw={res_u.primary.raw_ocr_lines}"
    assert res_u.primary.name == "COWL OF THE NAMELESS", f"name={res_u.primary.name}, raw={res_u.primary.raw_ocr_lines}"
    assert res_u.primary_evaluation.verdict == "KEEP"

    # 3. Rendered Turkish Mythic 2H Sword (BÜYÜKBABA -> THE GRANDFATHER -> auto-protected KEEP even on Rogue build!)
    mythic_bgr = _render_turkish_tooltip_bgr(
        [
            ("BÜYÜKBABA", "#c77dff", 16, True),
            ("Mitik Eşsiz İki Elli Kılıç", "#b388eb", 12, False),
            ("800 Eşya Gücü", "#dcd3c4", 12, False),
            ("2.950 Saniye Başına Hasar", "#f2ece4", 12, False),
            ("+380 Tüm Nitelikler", "#e8e3dc", 12, False),
            ("+3.200 Maksimum Can", "#e8e3dc", 12, False),
            ("Gereken Seviye 35", "#a89f94", 11, False),
        ],
        border_hex="#9b5de5",
    )
    mythic_path = tmp_path / "tr_mythic_grandfather.png"
    cv2.imwrite(str(mythic_path), mythic_bgr)

    res_m = scanner.scan_file(mythic_path, mode="cropped")
    assert res_m.found and res_m.primary is not None and res_m.primary_evaluation is not None
    assert res_m.primary.rarity == "mythic", f"raw={res_m.primary.raw_ocr_lines}"
    assert res_m.primary.slot == "two_handed_weapon", f"raw={res_m.primary.raw_ocr_lines}"
    assert res_m.primary.name == "THE GRANDFATHER", f"name={res_m.primary.name}, raw={res_m.primary.raw_ocr_lines}"
    assert res_m.primary_evaluation.verdict == "KEEP"

    # 4. Rendered Turkish 2H Crossbow with multiplicative 'x%20', Turkish suffix skill rank, & footer stop
    xbow_bgr = _render_turkish_tooltip_bgr(
        [
            ("EZİCİ GÖLGE ARBALETİ", "#e87a24", 15, True),
            ("Atasal İki Elli Efsanevi Arbalet", "#c98b59", 12, False),
            ("800 Eşya Gücü", "#dcd3c4", 12, False),
            ("2.640 Saniye Başına Hasar", "#f2ece4", 12, False),
            ("+186 Çeviklik [153 - 205]", "#e8e3dc", 12, False),
            ("x%20 Gölge Hasarı Çarpanı [%15 - %25]", "#e8e3dc", 12, False),
            ("Gölge Aşılama yeteneğine +2 [1 - 2]", "#e8e3dc", 12, False),
            ("Kuşanıldığında kaybedilen özellikler:", "#a89f94", 11, False),
            ("+850 Zehir Direnci", "#a89f94", 11, False),
        ],
        border_hex="#d46a1c",
    )
    xbow_path = tmp_path / "tr_2h_crossbow.png"
    cv2.imwrite(str(xbow_path), xbow_bgr)

    res_x = scanner.scan_file(xbow_path, mode="cropped")
    assert res_x.found and res_x.primary is not None
    ix = res_x.primary
    assert ix.slot == "two_handed_weapon", f"raw={ix.raw_ocr_lines}"
    assert ix.rarity == "legendary", f"raw={ix.raw_ocr_lines}"
    assert ix.item_power == 800, f"raw={ix.raw_ocr_lines}"
    x_keys = [a.canonical_name for a in ix.affixes]
    assert "dexterity" in x_keys and "shadow_damage_multiplier" in x_keys and "to_shadow_imbuement" in x_keys, (
        f"x_keys={x_keys}, raw={ix.raw_ocr_lines}"
    )
    assert "poison_resistance" not in x_keys


def test_turkish_winrt_quirk_resilience_unit() -> None:
    """Verify resilience against real-world WinRT tr-TR OCR quirks observed during live testing:
    '+9611,5' (% -> 96), '+0/01 iş ...' (% -> 0/0 + mangled decimal), and dropped leading '+%11,5'."""
    ocr = _make_ocr_result(
        [
            "GÖLGE ELDİVENİ",
            "Efsanevi Eldiven",
            "800 Eşya Gücü",
            "+9611,5 Kritik Vuruş Şansı [%8,0 - %12,0]",
            "+0/01 iş Bekleme Süresi Azaltma [%6,0 - %10,0]",
            "Saldırı Hızı [%7,0 - %10,0]",
            "Gereken Seviye 60",
        ]
    )
    item = parse_tooltip(ocr, ocr_lang="tr")
    keys = [a.canonical_name for a in item.affixes]
    assert keys == ["critical_strike_chance", "cooldown_reduction", "attack_speed"]
    assert item.affixes[0].value == 11.5 and item.affixes[0].is_percent is True
