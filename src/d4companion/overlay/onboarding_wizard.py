from __future__ import annotations

import html
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    AffixPriority,
    BuildProfile,
    EvaluationResult,
    ImportResult,
    SlotRules,
    evaluate_item,
    import_build,
)
from d4companion.data import DlcConfig, adapt_build_for_dlc
from d4companion.live import DEFAULT_BRIDGE_PORT, generate_bookmarklet_js
from d4companion.models import Affix, Item
from d4companion.overlay.monitor_utils import find_secondary_screen
from d4companion.overlay.overlay_window import OverlayCard
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.poe2 import (
    Poe2BuildProfile,
    Poe2EvaluationResult,
    Poe2ModPriority,
    Poe2SlotTarget,
    evaluate_poe2_item,
    parse_poe2_clipboard,
)


class _WizardImportThread(QThread):
    completed = Signal(object)

    def __init__(self, raw: str, builds_dir: Path) -> None:
        super().__init__()
        self._raw = raw
        self._builds_dir = builds_dir

    def run(self) -> None:
        try:
            res = import_build(self._raw, builds_dir=self._builds_dir)
        except Exception as exc:
            res = ImportResult(success=False, error=str(exc))
        self.completed.emit(res)


def build_sample_demo_evaluation(lang: str = "tr") -> EvaluationResult:
    """Create a realistic sample Diablo IV drop evaluation for live in-wizard card previews & screen tests."""
    demo_build = BuildProfile(
        id="demo_shadow_rogue",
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
                recommended_gems=["Grand Emerald"],
            )
        },
    )
    demo_item = Item(
        name="COWL OF THE NAMELESS",
        rarity="unique",
        slot="helm",
        item_type="Unique Helm",
        item_power=850,
        affixes=[
            Affix("dexterity", "Dexterity", "+96 Dexterity", value=96.0, is_greater_affix=True),
            Affix("maximum_life", "Maximum Life", "+1,120 Maximum Life", value=1120.0),
            Affix("to_imbuement_skills", "to Imbuement Skills", "+2 to Imbuement Skills", value=2.0),
            Affix("cooldown_reduction", "Cooldown Reduction", "+8.2% Cooldown Reduction", value=8.2, is_percent=True),
        ],
    )
    weak_equipped = Item(
        name="STALKER HOOD",
        rarity="legendary",
        slot="helm",
        item_type="Legendary Helm",
        item_power=780,
        is_equipped=True,
        affixes=[
            Affix("dexterity", "Dexterity", "+70 Dexterity", value=70.0),
            Affix("life_on_hit", "Life On Hit", "+90 Life On Hit", value=90.0),
            Affix("fire_resistance", "Fire Resistance", "+400 Fire Resistance", value=400.0),
        ],
    )
    return evaluate_item(
        demo_item,
        demo_build,
        equipped_item=weak_equipped,
        lang=lang,
        strictness="balanced",
    )


def build_sample_poe2_demo_evaluation(lang: str = "tr") -> Poe2EvaluationResult:
    """Create a realistic sample Path of Exile 2 Ctrl+Alt+C drop evaluation for live wizard previews."""
    sample_clip = (
        "Item Class: Boots\n"
        "Rarity: Rare\n"
        "Storm Stride\n"
        "Laced Boots\n"
        "--------\n"
        "Quality: +14%\n"
        "Evasion Rating: 148\n"
        "--------\n"
        "Sockets: S\n"
        "--------\n"
        "Item Level: 81\n"
        "--------\n"
        '{ Prefix Modifier "Cheetah\'s" (Tier: 1) — Speed }\n'
        "35% increased Movement Speed\n"
        '{ Prefix Modifier "Vigorous" (Tier: 2) — Life }\n'
        "+88 to maximum Life\n"
        '{ Suffix Modifier "of the Drake" (Tier: 2) — Resistance }\n'
        "+38% to Fire Resistance\n"
        '{ Suffix Modifier "of the Storm" (Tier: 3) — Resistance }\n'
        "+32% to Lightning Resistance\n"
    )
    demo_build = Poe2BuildProfile(
        id="demo_poe2_deadeye",
        name="Lightning Arrow Deadeye",
        class_name="Ranger",
        ascendancy="Deadeye",
        min_item_level=75,
        slots={
            "boots": Poe2SlotTarget(
                slot="boots",
                recommended_runes=["Desert Rune (+Fire Res)"],
                mods=[
                    Poe2ModPriority("movement_speed", "Movement Speed", "core", "prefix"),
                    Poe2ModPriority("maximum_life", "Maximum Life", "core", "prefix"),
                    Poe2ModPriority("all_elemental_resistances", "Elemental Resistances", "high", "suffix"),
                ],
            )
        },
    )
    return evaluate_poe2_item(parse_poe2_clipboard(sample_clip), build=demo_build, lang=lang)


class OnboardingWizardDialog(QDialog):
    """Interactive 5-step Diablo IV In-App Onboarding & Tutorial Wizard (auto-runs once, re-openable anytime)."""

    STEP_COUNT = 5

    def __init__(
        self,
        *,
        builds_dir: Path,
        lang: str = "tr",
        game_ocr_language: str = "en",
        game_mode: str = "auto",
        effective_game: str = "d4",
        dlc_config: DlcConfig | None = None,
        loot_strictness: str = "balanced",
        prefer_secondary_monitor: bool = True,
        bridge_port: int = DEFAULT_BRIDGE_PORT,
        scan_hotkey: str = "F2",
        triage_hotkey: str = "F3",
        skill_hotkey: str = "F4",
        paragon_hotkey: str = "F5",
        next_skill_hotkey: str = "F6",
        on_set_language: Callable[[str], None] | None = None,
        on_set_game_ocr_language: Callable[[str], None] | None = None,
        on_set_game_mode: Callable[[str], None] | None = None,
        on_toggle_voh: Callable[[bool], None] | None = None,
        on_toggle_loh: Callable[[bool], None] | None = None,
        on_toggle_prefer_secondary: Callable[[bool], None] | None = None,
        on_set_strictness: Callable[[str], None] | None = None,
        on_activate_build: Callable[[BuildProfile], None] | None = None,
        on_test_demo_card: Callable[[EvaluationResult], None] | None = None,
        on_test_poe2_demo_card: Callable[[Poe2EvaluationResult], None] | None = None,
        on_finished_onboarding: Callable[[bool], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint,
        )
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.builds_dir = builds_dir
        self.lang = lang if lang in ("en", "tr") else "tr"
        self.game_ocr_language = game_ocr_language if game_ocr_language in ("en", "tr") else "en"
        self.game_mode = game_mode if game_mode in ("auto", "d4", "poe2") else "auto"
        self.effective_game = effective_game if effective_game in ("d4", "poe2") else "d4"
        self.dlc_config = dlc_config or DlcConfig()
        self.loot_strictness = (
            loot_strictness if loot_strictness in ("relaxed", "balanced", "strict") else "balanced"
        )
        self.prefer_secondary_monitor = bool(prefer_secondary_monitor)
        self.bridge_port = bridge_port
        self.scan_hotkey = scan_hotkey
        self.triage_hotkey = triage_hotkey
        self.skill_hotkey = skill_hotkey
        self.paragon_hotkey = paragon_hotkey
        self.next_skill_hotkey = next_skill_hotkey

        self._cb_set_language = on_set_language
        self._cb_set_ocr_lang = on_set_game_ocr_language
        self._cb_set_game_mode = on_set_game_mode
        self._cb_toggle_voh = on_toggle_voh
        self._cb_toggle_loh = on_toggle_loh
        self._cb_toggle_sec_mon = on_toggle_prefer_secondary
        self._cb_set_strictness = on_set_strictness
        self._cb_activate_build = on_activate_build
        self._cb_test_demo_card = on_test_demo_card
        self._cb_test_poe2_demo_card = on_test_poe2_demo_card
        self._cb_finished = on_finished_onboarding

        self._step_idx: int = 0
        self._import_thread: _WizardImportThread | None = None
        self._finished_notified: bool = False

        self.setStyleSheet(DESKTOP_THEME_QSS)
        self.resize(780, 580)
        self.setMinimumSize(700, 520)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)
        self._build_ui()

    @property
    def current_step(self) -> int:
        return self._step_idx

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _build_ui(self) -> None:
        self._clear_layout(self._root)
        tr_mode = self.lang == "tr"
        self.setWindowTitle(
            "SanctumForge — Hızlı Başlangıç & Eğitim"
            if tr_mode
            else "SanctumForge — Interactive Onboarding & Tutorial"
        )

        # Header Bar with Brand + Step Progress Pills
        hdr = QFrame()
        hdr.setObjectName("topBar")
        hdr.setFixedHeight(58)
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(18, 0, 18, 0)
        hl.setSpacing(10)

        brand = QLabel(
            "<b style='color:#ecc77d; font-size:15px;'>SANCTUMFORGE</b> "
            + (
                "<span style='color:#9e9488; font-size:12px;'>• Diablo IV Etkileşimli Eğitim</span>"
                if tr_mode
                else "<span style='color:#9e9488; font-size:12px;'>• Diablo IV Interactive Guide</span>"
            )
        )
        hl.addWidget(brand, 1)

        self._step_pills: list[QLabel] = []
        step_titles = (
            ["1. Tercihler", "2. D4 Ayarları", "3. Build Ekle", "4. F2/F3 Kart", "5. Skill & Paragon"]
            if tr_mode
            else ["1. Setup", "2. D4 Options", "3. Build", "4. F2/F3 Cards", "5. Skills & Paragon"]
        )
        for i_s, st_lbl in enumerate(step_titles):
            pl = QLabel(st_lbl)
            pl.setStyleSheet(self._pill_style(i_s == self._step_idx, i_s < self._step_idx))
            self._step_pills.append(pl)
            hl.addWidget(pl)
        self._root.addWidget(hdr)

        # Stacked 5 Steps
        self._stack = QStackedWidget()
        self._stack.addWidget(self._page_step1_preferences())
        self._stack.addWidget(self._page_step2_d4_settings())
        self._stack.addWidget(self._page_step3_import_build())
        self._stack.addWidget(self._page_step4_cards_preview())
        self._stack.addWidget(self._page_step5_skills_paragon())
        self._stack.setCurrentIndex(self._step_idx)
        self._root.addWidget(self._stack, 1)

        # Footer Navigation Bar
        ftr = QFrame()
        ftr.setObjectName("topBar")
        ftr.setFixedHeight(56)
        fl = QHBoxLayout(ftr)
        fl.setContentsMargins(18, 0, 18, 0)
        fl.setSpacing(10)

        self._btn_skip = QPushButton("Şimdilik Atla" if tr_mode else "Skip for Now")
        self._btn_skip.clicked.connect(lambda: self._complete_wizard(open_hub=False))
        fl.addWidget(self._btn_skip)
        fl.addStretch(1)

        self._btn_prev = QPushButton("← Geri" if tr_mode else "← Back")
        self._btn_prev.clicked.connect(self.prev_step)
        fl.addWidget(self._btn_prev)

        self._btn_next = QPushButton()
        self._btn_next.setObjectName("primaryBtn")
        self._btn_next.clicked.connect(self._on_next_or_finish)
        fl.addWidget(self._btn_next)
        self._root.addWidget(ftr)

        self._sync_nav_state()

    def _pill_style(self, active: bool, done: bool) -> str:
        if active:
            return (
                "background: #523b16; color: #ffe59e; border: 1px solid #e8b654; "
                "border-radius: 10px; padding: 3px 9px; font-size: 10.5px; font-weight: 700;"
            )
        if done:
            return (
                "background: #183d29; color: #8af0b8; border: 1px solid #2ecc71; "
                "border-radius: 10px; padding: 3px 8px; font-size: 10.5px; font-weight: 600;"
            )
        return (
            "background: #1c1815; color: #7f756b; border: 1px solid #302923; "
            "border-radius: 10px; padding: 3px 8px; font-size: 10.5px;"
        )

    def _sync_nav_state(self) -> None:
        tr_mode = self.lang == "tr"
        self._stack.setCurrentIndex(self._step_idx)
        for i_s, pl in enumerate(self._step_pills):
            pl.setStyleSheet(self._pill_style(i_s == self._step_idx, i_s < self._step_idx))
        self._btn_prev.setEnabled(self._step_idx > 0)
        if self._step_idx >= self.STEP_COUNT - 1:
            self._btn_next.setText(
                "✓ Eğitimi Bitir ve Kontrol Merkezini Aç"
                if tr_mode
                else "✓ Finish & Open Control Center"
            )
        else:
            self._btn_next.setText("İleri →" if tr_mode else "Next →")

    def go_to_step(self, idx: int) -> None:
        self._step_idx = max(0, min(self.STEP_COUNT - 1, idx))
        self._sync_nav_state()

    def next_step(self) -> None:
        if self._step_idx < self.STEP_COUNT - 1:
            self._step_idx += 1
            self._sync_nav_state()

    def prev_step(self) -> None:
        if self._step_idx > 0:
            self._step_idx -= 1
            self._sync_nav_state()

    def _on_next_or_finish(self) -> None:
        if self._step_idx < self.STEP_COUNT - 1:
            self.next_step()
        else:
            self._complete_wizard(open_hub=True)

    def _complete_wizard(self, *, open_hub: bool) -> None:
        if not self._finished_notified:
            self._finished_notified = True
            if self._cb_finished is not None:
                self._cb_finished(open_hub)
        self.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._finished_notified:
            self._finished_notified = True
            if self._cb_finished is not None:
                self._cb_finished(False)
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # STEP 1: Welcome, UI Language, Game OCR Language, DLC & Monitor 2
    # ------------------------------------------------------------------
    def _page_step1_preferences(self) -> QWidget:
        tr_mode = self.lang == "tr"
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(24, 18, 24, 16)
        vl.setSpacing(12)

        t = QLabel(
            "SanctumForge'a Hoş Geldin! (30 Saniyede Hazır)"
            if tr_mode
            else "Welcome to SanctumForge! (Ready in 30 Seconds)"
        )
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        sub = QLabel(
            "%100 Salt Okunur (ToS Güvenli): Bellek okumaz, oyun dosyalarına dokunmaz, otomatik tıklamaz. "
            "Hızlıca temel tercihlerini seç — her ayarı sonradan Ayarlar'dan değiştirebilirsin."
            if tr_mode
            else "100% Read-Only (ToS Safe): Zero memory reading, zero injection, zero automated inputs. "
            "Pick your preferences below — you can change anything anytime in Settings."
        )
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #b8afa2; font-size: 12px;")
        vl.addWidget(sub)

        # Card 1: UI Language & Independent Game OCR Language
        c1 = QFrame()
        c1.setObjectName("card")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(16, 12, 16, 12)
        c1l.setSpacing(8)

        lrow = QHBoxLayout()
        lrow.addWidget(QLabel("Arayüz Dili:" if tr_mode else "App Interface Language:"))
        b_tr = QPushButton("Türkçe")
        b_tr.setObjectName("primaryBtn" if self.lang == "tr" else "")
        b_tr.clicked.connect(lambda: self._pick_ui_lang("tr"))
        b_en = QPushButton("English")
        b_en.setObjectName("primaryBtn" if self.lang == "en" else "")
        b_en.clicked.connect(lambda: self._pick_ui_lang("en"))
        lrow.addWidget(b_tr)
        lrow.addWidget(b_en)
        lrow.addStretch(1)
        c1l.addLayout(lrow)

        grow = QHBoxLayout()
        grow.addWidget(QLabel("Oyun Modu (D4 / PoE 2):" if tr_mode else "Active Game Mode (D4 / PoE 2):"))
        self._wiz_game_cb = QComboBox()
        self._wiz_game_cb.addItem("Otomatik Algıla (Diablo IV + PoE 2)" if tr_mode else "Auto-Detect (Diablo IV + PoE 2)", "auto")
        self._wiz_game_cb.addItem("Diablo IV", "d4")
        self._wiz_game_cb.addItem("Path of Exile 2", "poe2")
        self._wiz_game_cb.setCurrentIndex({"auto": 0, "d4": 1, "poe2": 2}.get(self.game_mode, 0))
        self._wiz_game_cb.currentIndexChanged.connect(
            lambda _i: self._pick_game_mode(str(self._wiz_game_cb.currentData() or "auto"))
        )
        grow.addWidget(self._wiz_game_cb)
        grow.addStretch(1)
        c1l.addLayout(grow)

        orow = QHBoxLayout()
        orow.addWidget(
            QLabel(
                "Diablo IV Oyun Dili (Kart Okuma / OCR):"
                if tr_mode
                else "Diablo IV In-Game Text Language (OCR):"
            )
        )
        self._ocr_lang_cb = QComboBox()
        self._ocr_lang_cb.addItem("İngilizce / English (Önerilen — %100 Doğruluk)" if tr_mode else "English (Recommended — 100% Accuracy)", "en")
        self._ocr_lang_cb.addItem("Türkçe / Turkish (Beta — WinRT tr-TR)" if tr_mode else "Turkish (Beta — WinRT tr-TR)", "tr")
        self._ocr_lang_cb.setCurrentIndex(0 if self.game_ocr_language == "en" else 1)
        self._ocr_lang_cb.currentIndexChanged.connect(
            lambda _i: self._pick_ocr_lang(str(self._ocr_lang_cb.currentData() or "en"))
        )
        orow.addWidget(self._ocr_lang_cb)
        orow.addStretch(1)
        c1l.addLayout(orow)

        ocr_note = QLabel(
            "Not: Arayüz dilin ile oyun dilin tamamen bağımsızdır (örn. Türkçe arayüz + İngilizce oyun VEYA ikisi de Türkçe)."
            if tr_mode
            else "Note: App UI language and in-game OCR language are fully independent."
        )
        ocr_note.setWordWrap(True)
        ocr_note.setStyleSheet("color: #968c80; font-size: 11px;")
        c1l.addWidget(ocr_note)
        vl.addWidget(c1)

        # Card 2: DLC Ownership & Dual-Monitor Support
        c2 = QFrame()
        c2.setObjectName("card")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(16, 12, 16, 12)
        c2l.setSpacing(7)

        dlc_hdr = QLabel(
            "DLC Sahipliği (Kapalıysa buildler otomatik %100 Temel Oyuna uyarlanır!)"
            if tr_mode
            else "Expansion Ownership (When unchecked, builds auto-adapt to 100% Base Game!)"
        )
        dlc_hdr.setStyleSheet("color: #ecc77d; font-weight: 700; font-size: 12px;")
        c2l.addWidget(dlc_hdr)

        cb_voh = QCheckBox("Vessel of Hatred (VoH) sahibiyim (Rune'lar, Mercenary, Spiritborn)" if tr_mode else "I own Vessel of Hatred (Runewords, Mercenaries, Spiritborn)")
        cb_voh.setChecked(self.dlc_config.vessel_of_hatred)
        cb_voh.toggled.connect(self._on_voh_toggle)
        c2l.addWidget(cb_voh)

        cb_loh = QCheckBox("Lord of Hatred (LoH) sahibiyim (Talisman, Charm, Horadric Cube)" if tr_mode else "I own Lord of Hatred (Talisman, Charms, Horadric Cube)")
        cb_loh.setChecked(self.dlc_config.lord_of_hatred)
        cb_loh.toggled.connect(self._on_loh_toggle)
        c2l.addWidget(cb_loh)

        n_screens = len(QGuiApplication.screens())
        sec_found = find_secondary_screen() is not None
        cb_sec = QCheckBox(
            (
                f"Yardımcı pencereleri 2. monitörde aç ({n_screens} monitör algılandı — F2 kartı & Paragon overlay hep Monitör 1'de kalır)"
                if sec_found
                else "Çift monitör varsa yardımcı pencereleri 2. monitörde aç (Oyun overlay'leri Monitör 1'de kalır)"
            )
            if tr_mode
            else (
                f"Open helper windows on Monitor 2 ({n_screens} monitors detected — F2 card & Paragon overlay stay on Monitor 1)"
                if sec_found
                else "Open helper windows on Monitor 2 when available (Game overlays stay on Monitor 1)"
            )
        )
        cb_sec.setChecked(self.prefer_secondary_monitor)
        cb_sec.toggled.connect(self._on_sec_mon_toggle)
        c2l.addWidget(cb_sec)
        vl.addWidget(c2)

        vl.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # STEP 2: 3 Required D4 Settings + Live Sample Card Test
    # ------------------------------------------------------------------
    def _page_step2_d4_settings(self) -> QWidget:
        tr_mode = self.lang == "tr"
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(24, 18, 24, 16)
        vl.setSpacing(12)

        t = QLabel("Diablo IV İçinde Açman Gereken 3 Ayar" if tr_mode else "3 Required Diablo IV Settings")
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        card = QFrame()
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)

        checks = (
            [
                "1.  Options → Graphics → Display:  'Windowed (Fullscreen)' seç (Exclusive Fullscreen'de overlay çizilemez)",
                "2.  Options → Gameplay:  'Advanced Tooltip Information' → AÇIK (stat aralıklarını görmek için)",
                "3.  Options → Gameplay:  'Advanced Tooltip Compare' → AÇIK (Shift + F2 karşılaştırma için)",
            ]
            if tr_mode
            else [
                "1.  Options → Graphics → Display:  Set 'Windowed (Fullscreen)' (required for click-through overlays)",
                "2.  Options → Gameplay:  Enable 'Advanced Tooltip Information'",
                "3.  Options → Gameplay:  Enable 'Advanced Tooltip Compare' (enables Shift + F2 head-to-head)",
            ]
        )
        for txt in checks:
            cb = QCheckBox(txt)
            cb.setStyleSheet("font-size: 12.5px; color: #f0e8dc;")
            cl.addWidget(cb)
        vl.addWidget(card)

        # Live Sample Overlay Test Box
        test_card = QFrame()
        test_card.setObjectName("okCard")
        tl = QHBoxLayout(test_card)
        tl.setContentsMargins(16, 12, 16, 12)
        tl.setSpacing(12)

        t_info = QLabel(
            "<b>Oyun açmadan canlı test et!</b><br>"
            "<span style='color:#c7d9ce; font-size:11.5px;'>Örnek bir eşya tarama kartını hemen Monitör 1'de gösterip görünümü kontrol edebilirsin.</span>"
            if tr_mode
            else "<b>Test Live Without Launching Diablo IV!</b><br>"
            "<span style='color:#c7d9ce; font-size:11.5px;'>Project a sample evaluation card on Monitor 1 right now to see how it looks in-game.</span>"
        )
        t_info.setWordWrap(True)
        tl.addWidget(t_info, 1)

        self._btn_demo_card = QPushButton(
            "🧪 Örnek Kartı Ekranda Gör" if tr_mode else "🧪 Preview Sample Card"
        )
        self._btn_demo_card.setObjectName("primaryBtn")
        self._btn_demo_card.clicked.connect(self._on_demo_card_click)
        tl.addWidget(self._btn_demo_card)
        vl.addWidget(test_card)

        self._demo_status_lbl = QLabel("")
        self._demo_status_lbl.setStyleSheet("color: #7ef5b1; font-size: 11.5px;")
        vl.addWidget(self._demo_status_lbl)

        vl.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # STEP 3: Import Your Build (URL or 1-Click Bookmarklet)
    # ------------------------------------------------------------------
    def _page_step3_import_build(self) -> QWidget:
        tr_mode = self.lang == "tr"
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(24, 18, 24, 16)
        vl.setSpacing(12)

        t = QLabel("Buildini Ekle (İstersen Şimdi, İstersen Sonra)" if tr_mode else "Add Your Build (Optional Now)")
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Box A: Direct Maxroll / D4Builds URL
        c_url = QFrame()
        c_url.setObjectName("card")
        ul = QVBoxLayout(c_url)
        ul.setContentsMargins(16, 12, 16, 12)
        ul.setSpacing(8)
        ul.addWidget(
            QLabel(
                "<b>Yöntem 1 — Maxroll / D4Builds Linki Yapıştır:</b>"
                if tr_mode
                else "<b>Option 1 — Paste a Maxroll or D4Builds Link:</b>"
            )
        )
        row = QHBoxLayout()
        self._url_input = QLineEdit()
        self._url_input.setPlaceholderText("https://maxroll.gg/d4/build-guides/...")
        row.addWidget(self._url_input, 1)
        self._btn_import_url = QPushButton("Hemen Aktar" if tr_mode else "Import Now")
        self._btn_import_url.setObjectName("primaryBtn")
        self._btn_import_url.clicked.connect(self._on_wizard_import_click)
        row.addWidget(self._btn_import_url)
        ul.addLayout(row)

        self._import_status = QLabel(
            "Aktardığın build otomatik olarak DLC ayarlarına göre Temel Oyuna uyarlanır."
            if tr_mode
            else "Imported builds automatically adapt to your Base-Game / DLC settings."
        )
        self._import_status.setWordWrap(True)
        self._import_status.setStyleSheet("color: #9e9488; font-size: 11px;")
        ul.addWidget(self._import_status)
        vl.addWidget(c_url)

        # Box B: Mobalytics / Cloudflare 1-Click Bookmarklet
        c_bm = QFrame()
        c_bm.setObjectName("card")
        bl = QVBoxLayout(c_bm)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.setSpacing(6)
        bl.addWidget(
            QLabel(
                "<b>Yöntem 2 — Mobalytics İçin 1-Tık Tarayıcı Yer İmi (Skill + 21×21 Paragon Dahil!):</b>"
                if tr_mode
                else "<b>Option 2 — 1-Click Browser Bookmarklet (Best for Mobalytics Skills & Paragon!):</b>"
            )
        )
        bm_steps = QLabel(
            "1. Aşağıdaki butona basıp yer imi kodunu kopyala.<br>"
            "2. Tarayıcında yer imleri çubuğuna sağ tıkla → <b>Sayfa Ekle</b> → URL kutusuna yapıştır.<br>"
            "3. Herhangi bir Mobalytics / Maxroll rehberini açıp o yer imine <b>1 kez tıkla</b>!"
            if tr_mode
            else "1. Click the button below to copy the bookmarklet code.<br>"
            "2. Right-click your browser bookmarks bar → <b>Add Page</b> → paste into URL.<br>"
            "3. Open any Mobalytics / Maxroll guide and click your bookmark <b>once</b>!"
        )
        bm_steps.setWordWrap(True)
        bm_steps.setStyleSheet("color: #cfc6b9; font-size: 11.5px;")
        bl.addWidget(bm_steps)

        bm_row = QHBoxLayout()
        self._btn_copy_bm = QPushButton(
            "📋 1-Tık Yer İmi Kodunu Kopyala" if tr_mode else "📋 Copy 1-Click Bookmarklet"
        )
        self._btn_copy_bm.clicked.connect(self._on_copy_bookmarklet)
        bm_row.addWidget(self._btn_copy_bm)
        self._bm_status = QLabel("")
        self._bm_status.setStyleSheet("color: #5fe39d; font-size: 11px;")
        bm_row.addWidget(self._bm_status, 1)
        bl.addLayout(bm_row)
        vl.addWidget(c_bm)

        vl.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # STEP 4: Interactive F2 / F2x2 / F3 Card Simulator + Strictness
    # ------------------------------------------------------------------
    def _page_step4_cards_preview(self) -> QWidget:
        tr_mode = self.lang == "tr"
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(24, 16, 24, 14)
        vl.setSpacing(10)

        t = QLabel(
            f"Eşya Tarama ({self.scan_hotkey}) & Çanta Temizleme ({self.triage_hotkey})"
            if tr_mode
            else f"Scanning Items ({self.scan_hotkey}) & Town Triage ({self.triage_hotkey})"
        )
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        tip = QLabel(
            f"<b>{self.scan_hotkey} Manuel Kontrol:</b> 1. basış = <b>Kompakt Kart</b> (süre dolup kapanmaz!) → "
            f"Aynı eşyada 2. basış = <b>Detaylı Kart</b> (Boss/Temper/Craft) → 3. basış veya boş alanda = <b>Kapat</b>.  "
            f"<b>{self.triage_hotkey}</b> ise çanta temizlerken imleç yanında tek satırlık renkli rozet çıkarır."
            if tr_mode
            else f"<b>{self.scan_hotkey} Manual Control:</b> 1st press = <b>Compact Card</b> (stays open!) → "
            f"2nd press on same item = <b>Detailed View</b> → 3rd press or off-tooltip = <b>Close</b>.  "
            f"<b>{self.triage_hotkey}</b> shows a 1-line color badge beside your cursor for fast bag sweeps."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #cfc6b9; font-size: 11.5px;")
        vl.addWidget(tip)

        # Interactive 3-Tab Live HTML Card Simulator
        demo_ev = build_sample_demo_evaluation(self.lang)
        probe_card = OverlayCard(
            hotkey_label=self.scan_hotkey,
            lang=self.lang,
            compact_mode=True,
            manual_dismiss=True,
        )
        compact_html = probe_card.render_evaluation_html(demo_ev, elapsed_ms=54.0, compact=True)
        detailed_html = probe_card.render_evaluation_html(demo_ev, elapsed_ms=54.0, compact=False)
        triage_html = probe_card.render_triage_badge_html(demo_ev)
        p2_ev = build_sample_poe2_demo_evaluation(self.lang)
        p2_html = probe_card.render_poe2_evaluation_html(p2_ev, elapsed_ms=2.4)
        probe_card.close()
        probe_card.deleteLater()

        tabs = QTabWidget()
        for tab_title, body_html in (
            (
                f"1. {self.scan_hotkey} → Kompakt Kart" if tr_mode else f"1st {self.scan_hotkey} → Compact Card",
                compact_html,
            ),
            (
                f"2. {self.scan_hotkey} → Detay Kartı" if tr_mode else f"2nd {self.scan_hotkey} → Detailed Card",
                detailed_html,
            ),
            (
                f"{self.triage_hotkey} → İmleç Rozeti" if tr_mode else f"{self.triage_hotkey} → Cursor Badge",
                triage_html,
            ),
        ):
            tb = QTextBrowser()
            tb.setStyleSheet(
                "QTextBrowser { background: #100e0d; border: 1.5px solid #2ecc71; border-radius: 6px; padding: 10px; }"
            )
            tb.setHtml(body_html)
            tabs.addTab(tb, tab_title)
        self._preview_tabs = tabs
        # Add Path of Exile 2 Ctrl+Alt+C live demo preview tab
        p2_tb = QTextBrowser()
        p2_tb.setStyleSheet(
            "QTextBrowser { background: #100e0d; border: 1.5px solid #3fb984; border-radius: 6px; padding: 10px; }"
        )
        p2_tb.setHtml(p2_html)
        tabs.addTab(p2_tb, "PoE 2 — Ctrl+Alt+C Kartı" if tr_mode else "PoE 2 — Ctrl+Alt+C Card")
        if self.effective_game == "poe2":
            tabs.setCurrentWidget(p2_tb)
        vl.addWidget(tabs, 1)

        # Strictness Picker right below simulator
        srow = QHBoxLayout()
        srow.addWidget(QLabel("<b>Loot Katılık Modu:</b>" if tr_mode else "<b>Loot Strictness:</b>"))
        self._wiz_strict_cb = QComboBox()
        opts = (
            [
                ("Rahat — Leveling / Esnek", "relaxed"),
                ("Dengeli — Önerilen (Semantik + Yararlı Stat)", "balanced"),
                ("Sıkı — Endgame BiS (Sadece Tam Hedefler)", "strict"),
            ]
            if tr_mode
            else [
                ("Relaxed — Leveling / Flexible", "relaxed"),
                ("Balanced — Recommended (Semantic + Synergy)", "balanced"),
                ("Strict — Endgame BiS Only", "strict"),
            ]
        )
        sel_i = 1
        for i_o, (lbl_o, key_o) in enumerate(opts):
            self._wiz_strict_cb.addItem(lbl_o, key_o)
            if key_o == self.loot_strictness:
                sel_i = i_o
        self._wiz_strict_cb.setCurrentIndex(sel_i)
        self._wiz_strict_cb.currentIndexChanged.connect(
            lambda _i: self._on_strictness_pick(str(self._wiz_strict_cb.currentData() or "balanced"))
        )
        srow.addWidget(self._wiz_strict_cb, 1)
        vl.addLayout(srow)
        return page

    # ------------------------------------------------------------------
    # STEP 5: Skill Tree (F4/F6) & 2-Point Paragon Overlay (F5)
    # ------------------------------------------------------------------
    def _page_step5_skills_paragon(self) -> QWidget:
        tr_mode = self.lang == "tr"
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(24, 18, 24, 16)
        vl.setSpacing(12)

        t = QLabel(
            f"Yetenek ({self.skill_hotkey}) & Oyun Üstü Paragon ({self.paragon_hotkey})"
            if tr_mode
            else f"Skills ({self.skill_hotkey}) & In-Game Paragon ({self.paragon_hotkey})"
        )
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Skill Tree card
        c_sk = QFrame()
        c_sk.setObjectName("card")
        sl = QVBoxLayout(c_sk)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(6)
        sk_body = QLabel(
            f"<b style='color:#ecc77d; font-size:13px;'>{self.skill_hotkey} — Adım Adım Yetenek Yardımcısı</b><br>"
            f"• Oyunda <b>A</b> ile Yetenek Ağacını açtığında sıradaki puanı gösterir.<br>"
            f"• <b>{self.next_skill_hotkey}</b> tuşuyla Alt-Tab yapmadan puanı <i>Verdim ✓</i> olarak işaretle!"
            if tr_mode
            else f"<b style='color:#ecc77d; font-size:13px;'>{self.skill_hotkey} — Step-by-Step Skill Tree Helper</b><br>"
            f"• Shows your exact next point while Diablo's Skill Tree (<b>A</b>) is open.<br>"
            f"• Press <b>{self.next_skill_hotkey}</b> in-game to mark +1 point done without Alt-Tabbing!"
        )
        sk_body.setWordWrap(True)
        sl.addWidget(sk_body)
        vl.addWidget(c_sk)

        # Paragon 2-Point Overlay card
        c_pg = QFrame()
        c_pg.setObjectName("okCard")
        pl = QVBoxLayout(c_pg)
        pl.setContentsMargins(16, 12, 16, 12)
        pl.setSpacing(6)
        pg_body = QLabel(
            f"<b style='color:#7ef5b1; font-size:13px;'>{self.paragon_hotkey} — Oyun Üstü Şeffaf Paragon Overlay (2-Nokta Hizala)</b><br>"
            "1. Kontrol Merkezi → <b>Yetenek & Paragon</b> içinden <b>🎯 Oyun Üstü Şeffaf Paragon Overlay</b>'i aç.<br>"
            "2. Üst çubuktan <b>🎯 2 Noktayla Hizala</b>'ya tıkla (slider / manuel ölçekleme yok!).<br>"
            "3. Oyundaki <b>Başlangıç / Giriş Kapısı</b> ve <b>Kırmızı Glyph Yuvası</b>na tıkla → rota milimetrik oturur ve otomatik kilitlenir!<br>"
            "4. Oyunda <b>Ctrl + Sol Tık</b> ile numaralı hedeflere (① → ② → ③) tıkla; bitince <b>▶🎯 Sonraki & Hizala</b> ile sonraki tahtaya geç!"
            if tr_mode
            else f"<b style='color:#7ef5b1; font-size:13px;'>{self.paragon_hotkey} — Transparent Paragon Overlay (2-Point Align)</b><br>"
            "1. Open <b>🎯 In-Game Paragon</b> from <b>Skills & Paragon</b> or F5.<br>"
            "2. Click <b>🎯 2-Point Align</b> on the top bar (no manual scaling!).<br>"
            "3. Click your in-game <b>Start / Entry Gate</b> and <b>Red Glyph Socket</b> → snaps pixel-exact & auto-locks click-through!<br>"
            "4. <b>Ctrl + Left Click</b> through numbered waypoints (① → ② → ③), then click <b>▶🎯 Next & Align</b>!"
        )
        pg_body.setWordWrap(True)
        pl.addWidget(pg_body)
        vl.addWidget(c_pg)

        note = QLabel(
            "Bu eğitime istediğin zaman Kontrol Merkezi üst çubuğundaki '? Eğitim' butonundan tekrar ulaşabilirsin."
            if tr_mode
            else "You can reopen this tutorial anytime via the '? Tutorial' button in the Control Center top bar."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #9e9488; font-size: 11px;")
        vl.addWidget(note)

        vl.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Live Callbacks
    # ------------------------------------------------------------------
    def _pick_ui_lang(self, code: str) -> None:
        if code == self.lang:
            return
        self.lang = code
        if self._cb_set_language is not None:
            self._cb_set_language(code)
        self._build_ui()

    def _pick_game_mode(self, mode: str) -> None:
        clean = mode if mode in ("auto", "d4", "poe2") else "auto"
        self.game_mode = clean
        if clean in ("d4", "poe2"):
            self.effective_game = clean
        if self._cb_set_game_mode is not None:
            self._cb_set_game_mode(clean)

    def _pick_ocr_lang(self, code: str) -> None:
        clean = code if code in ("en", "tr") else "en"
        if clean == self.game_ocr_language:
            return
        self.game_ocr_language = clean
        if self._cb_set_ocr_lang is not None:
            self._cb_set_ocr_lang(clean)

    def _on_voh_toggle(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=checked, lord_of_hatred=self.dlc_config.lord_of_hatred)
        if self._cb_toggle_voh is not None:
            self._cb_toggle_voh(checked)

    def _on_loh_toggle(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=self.dlc_config.vessel_of_hatred, lord_of_hatred=checked)
        if self._cb_toggle_loh is not None:
            self._cb_toggle_loh(checked)

    def _on_sec_mon_toggle(self, checked: bool) -> None:
        self.prefer_secondary_monitor = bool(checked)
        if self._cb_toggle_sec_mon is not None:
            self._cb_toggle_sec_mon(self.prefer_secondary_monitor)

    def _on_strictness_pick(self, mode: str) -> None:
        clean = mode if mode in ("relaxed", "balanced", "strict") else "balanced"
        self.loot_strictness = clean
        if self._cb_set_strictness is not None:
            self._cb_set_strictness(clean)

    def _on_demo_card_click(self) -> None:
        if self.effective_game == "poe2" and self._cb_test_poe2_demo_card is not None:
            p2_ev = build_sample_poe2_demo_evaluation(self.lang)
            self._cb_test_poe2_demo_card(p2_ev)
        else:
            ev = build_sample_demo_evaluation(self.lang)
            if self._cb_test_demo_card is not None:
                self._cb_test_demo_card(ev)
        self._demo_status_lbl.setText(
            "✓ Örnek kart Monitör 1'de gösterildi! (Oyun içinde aynı böyle görünecek.)"
            if self.lang == "tr"
            else "✓ Sample card displayed on Monitor 1!"
        )

    def _on_copy_bookmarklet(self) -> None:
        js = generate_bookmarklet_js(port=self.bridge_port)
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(js)
        self._bm_status.setText(
            "✓ Yer imi kodu panoya kopyalandı!" if self.lang == "tr" else "✓ Bookmarklet copied to clipboard!"
        )

    def _on_wizard_import_click(self) -> None:
        raw = self._url_input.text().strip()
        if not raw:
            self._import_status.setStyleSheet("color: #ff8b80; font-size: 11px;")
            self._import_status.setText(
                "Lütfen bir Maxroll veya D4Builds linki yapıştır."
                if self.lang == "tr"
                else "Please paste a Maxroll or D4Builds URL."
            )
            return
        self._btn_import_url.setEnabled(False)
        self._import_status.setStyleSheet("color: #f5c26b; font-size: 11px;")
        self._import_status.setText("Build aktarılıyor..." if self.lang == "tr" else "Importing build...")
        self._import_thread = _WizardImportThread(raw, self.builds_dir)
        self._import_thread.completed.connect(self._on_wizard_import_done)
        self._import_thread.start()

    def _on_wizard_import_done(self, res: ImportResult) -> None:
        self._btn_import_url.setEnabled(True)
        if not res.success or res.profile is None:
            self._import_status.setStyleSheet("color: #ff8b80; font-size: 11px;")
            self._import_status.setText(
                f"Aktarım başarısız: {res.error or 'Bilinmeyen hata'} (Mobalytics ise Yöntem 2'yi kullan)"
                if self.lang == "tr"
                else f"Import failed: {res.error or 'Unknown error'} (Use Option 2 for Mobalytics)"
            )
            return
        _adapted, adapt_info = adapt_build_for_dlc(res.profile, self.dlc_config, lang=self.lang)
        if self._cb_activate_build is not None:
            self._cb_activate_build(res.profile)
        self._import_status.setStyleSheet("color: #5fe39d; font-size: 11.5px;")
        self._import_status.setText(
            f"✓ '{res.profile.name}' aktarıldı ve aktif edildi! ({adapt_info.badge_text})"
            if self.lang == "tr"
            else f"✓ Imported & activated '{res.profile.name}'! ({adapt_info.badge_text})"
        )
