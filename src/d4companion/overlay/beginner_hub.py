from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import BuildProfile
from d4companion.builds.cap_checker import RESIST_ELEMENTS, check_torment_caps, estimate_stats_from_ledger
from d4companion.data import DlcConfig, analyze_build_dlc_gaps
from d4companion.data.beginner_guides import BOSS_LADDER, GLOSSARY_ENTRIES, SETUP_CHECKLIST
from d4companion.i18n import tr
from d4companion.state import GearLedger, ProgressStore, TownChecklist


class BeginnerHubDialog(QDialog):
    """6-Tab Beginner Hub: Setup Checklist, No-DLC Alternatives, Boss Ladder, Torment Caps, Glossary & Town Checklist."""

    def __init__(
        self,
        build: BuildProfile | None,
        dlc_config: DlcConfig,
        progress: ProgressStore,
        ledger: GearLedger,
        town_checklist: TownChecklist,
        lang: str = "en",
        torment_tier: int = 1,
        initial_tab: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.build = build
        self.dlc_config = dlc_config
        self.progress = progress
        self.ledger = ledger
        self.town_checklist = town_checklist
        self.lang = lang
        self.torment_tier = torment_tier

        self.setWindowTitle(tr("beginner_hub_title", self.lang))
        self.resize(840, 660)
        self.setStyleSheet(
            """
            QDialog, QWidget, QScrollArea { background-color: #141210; color: #e8e0d5; font-family: "Segoe UI", sans-serif; }
            QTabWidget::pane { border: 1px solid #3c3329; background-color: #191613; border-radius: 4px; }
            QTabBar::tab { background: #221d18; color: #bfb4a4; padding: 7px 12px; border: 1px solid #3c3329; border-bottom: none; margin-right: 2px; font-weight: 600; }
            QTabBar::tab:selected { background: #33291f; color: #f5e6c8; border-color: #c89b3c; }
            QFrame#card { background-color: #1f1b18; border: 1px solid #3a3128; border-radius: 6px; }
            QFrame#warnCard { background-color: #2e2014; border: 1px solid #c97a2b; border-radius: 6px; }
            QFrame#okCard { background-color: #182b20; border: 1px solid #2e8b57; border-radius: 6px; }
            QLabel { background: transparent; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit { background: #12100e; color: #f0e6d8; border: 1px solid #4e4235; border-radius: 4px; padding: 4px; }
            QPushButton { background-color: #26201b; border: 1px solid #5a4b3c; padding: 6px 12px; border-radius: 4px; color: #f0e6d8; font-weight: 600; }
            QPushButton:hover { background-color: #362d25; }
            QCheckBox { font-weight: 700; color: #f5e6c8; spacing: 8px; background: transparent; }
            QCheckBox::indicator { width: 16px; height: 16px; border-radius: 3px; border: 1px solid #8a7355; background: #141210; }
            QCheckBox::indicator:checked { background: #2ecc71; border-color: #2ecc71; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel(f"<b>{tr('beginner_hub_title', self.lang)}</b>")
        title.setStyleSheet("font-size: 16px; color: #f5e6c8;")
        hdr.addWidget(title, 1)
        badge = QLabel(f"  {self.dlc_config.label(self.lang)}  ")
        badge.setStyleSheet("background: #2f2419; border: 1px solid #c89b3c; color: #fde3a7; border-radius: 4px; padding: 3px 8px; font-weight: 700;")
        hdr.addWidget(badge)
        root.addLayout(hdr)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_setup_tab(), tr("tab_setup", self.lang).replace("&", "&&"))
        self.tabs.addTab(self._build_nodlc_tab(), tr("tab_nodlc", self.lang).replace("&", "&&"))
        self.tabs.addTab(self._build_boss_tab(), tr("tab_bosses", self.lang).replace("&", "&&"))
        self.tabs.addTab(self._build_caps_tab(), tr("tab_caps", self.lang).replace("&", "&&"))
        self.tabs.addTab(self._build_glossary_tab(), tr("tab_glossary", self.lang).replace("&", "&&"))
        self.tabs.addTab(self._build_town_tab(), tr("tab_town", self.lang).replace("&", "&&"))
        self.tabs.setCurrentIndex(max(0, min(5, initial_tab)))
        root.addWidget(self.tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = QPushButton("Kapat" if self.lang == "tr" else "Close")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

    def _scroll_wrap(self, widget: QWidget) -> QScrollArea:
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.Shape.NoFrame)
        sc.setWidget(widget)
        return sc

    # --- Tab 1: Beginner Setup Checklist ---
    def _build_setup_tab(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setSpacing(8)
        done_set = self.progress.get_setup_checklist_done()

        intro = QLabel(
            "Yeni oyuncuların en sık atladığı 7 kritik Diablo IV ayarı & kuralı:"
            if self.lang == "tr"
            else "7 essential Diablo IV settings & beginner habits most new players miss:"
        )
        intro.setStyleSheet("color: #d9b878; font-weight: 700; font-size: 13px;")
        vl.addWidget(intro)

        for item in SETUP_CHECKLIST:
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cb = QCheckBox(item.title(self.lang))
            cb.setChecked(item.id in done_set)
            cb.toggled.connect(lambda state, iid=item.id: self.progress.set_setup_item_done(iid, state))
            cl.addWidget(cb)
            det = QLabel(item.detail(self.lang))
            det.setWordWrap(True)
            det.setStyleSheet("color: #bfb5a8; font-size: 11.5px; margin-left: 24px;")
            cl.addWidget(det)
            vl.addWidget(card)

        vl.addStretch(1)
        return self._scroll_wrap(inner)

    # --- Tab 2: No-DLC Alternatives & Active DLC Advisor ---
    def _build_nodlc_tab(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setSpacing(8)

        audit = analyze_build_dlc_gaps(self.build, self.dlc_config, lang=self.lang) if self.build else None
        if audit is not None and audit.build_specific:
            hdr = QLabel(
                f"Aktif Build ({self.build.name}) İçin DLC Analizi & Alternatifler:"
                if self.lang == "tr"
                else f"Active Build ({self.build.name}) DLC Items, Skills & Runes:"
            )
            hdr.setStyleSheet("color: #f5e6c8; font-weight: 700; font-size: 13px;")
            vl.addWidget(hdr)

            for adv in audit.build_specific:
                card = QFrame()
                card.setObjectName("okCard" if adv.is_owned else "warnCard")
                cl = QVBoxLayout(card)
                tag = "ACTIVE DLC" if adv.is_owned else ("DLC'SİZ ALTERNATİF" if self.lang == "tr" else "NO-DLC ALTERNATIVE")
                lbl = QLabel(
                    f"<b style='color:#fde3a7;'>[{tag}] {adv.title}</b><br>"
                    f"<span style='color:#e8e0d5;'>{adv.alternative}</span>"
                )
                lbl.setWordWrap(True)
                lbl.setStyleSheet("font-size: 11.5px;")
                cl.addWidget(lbl)
                vl.addWidget(card)

        sys_hdr = QLabel(
            "DLC Sistemleri -> Temel Oyun Alternatifleri (Farm, Bufflama, Affix Değiştirme, Ticaret):"
            if self.lang == "tr"
            else "DLC Systems -> Base-Game Alternatives (Farming, Buffing, Affix Modification, Trading):"
        )
        sys_hdr.setStyleSheet("color: #d9b878; font-weight: 700; font-size: 13px; margin-top: 6px;")
        vl.addWidget(sys_hdr)

        cat_labels = {
            "farming": ("FARM / KASMA" if self.lang == "tr" else "FARMING"),
            "buffing": ("BUFFLAMA / GÜÇLENDİRME" if self.lang == "tr" else "BUFFING"),
            "affix_mod": ("AFFİX DEĞİŞTİRME / CRAFT" if self.lang == "tr" else "AFFIX MOD & CRAFTING"),
            "trading": ("TİCARET / ALTIN" if self.lang == "tr" else "TRADING & GOLD"),
        }
        sys_guides = audit.system_guides if audit is not None else []
        if not sys_guides:
            from d4companion.data import get_system_dlc_guides

            sys_guides = get_system_dlc_guides(self.dlc_config, lang=self.lang)

        for sg in sys_guides:
            card = QFrame()
            card.setObjectName("okCard" if sg.is_owned else "card")
            cl = QVBoxLayout(card)
            cat_str = cat_labels.get(sg.category, sg.category.upper())
            dlc_badge = "Vessel of Hatred" if sg.dlc == "voh" else "Lord of Hatred"
            prefix = (
                "DLC Aktif Rehber:" if self.lang == "tr" else "Owned DLC Guide:"
            ) if sg.is_owned else (
                "No-DLC Alternatif:" if self.lang == "tr" else "Base-Game Alternative:"
            )
            lbl = QLabel(
                f"<span style='color:#c89b3c; font-weight:700;'>[{cat_str} • {dlc_badge}]</span> "
                f"<b style='color:#f5e6c8;'>{sg.title}</b><br>"
                f"<b style='color:#7ef5b1;'>{prefix}</b> <span style='color:#ddd4c7;'>{sg.alternative}</span>"
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 11.5px;")
            cl.addWidget(lbl)
            vl.addWidget(card)

        vl.addStretch(1)
        return self._scroll_wrap(inner)

    # --- Tab 3: Boss Ladder & Summoning Material Flow ---
    def _build_boss_tab(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setSpacing(8)

        intro = QLabel(
            "Temel Oyun Lair Boss Zinciri (Hangi Aktivite -> Hangi Materyal -> Hangi Boss):"
            if self.lang == "tr"
            else "Base-Game Lair Boss Ladder (Activity -> Summon Mat -> Boss -> Pinnacle Boss):"
        )
        intro.setStyleSheet("color: #d9b878; font-weight: 700; font-size: 13px;")
        vl.addWidget(intro)

        for row in BOSS_LADDER:
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            act = row.activity_tr if self.lang == "tr" else row.activity_en
            txt = QLabel(
                f"<b style='color:#7cc4f5;'>1. {act}</b> &rarr; "
                f"<b style='color:#fde3a7;'>{row.material}</b> &rarr; "
                f"<b style='color:#f5e6c8;'>{row.summon_boss}</b><br>"
                f"&nbsp;&nbsp;&nbsp;&nbsp;&rarr; <b style='color:#ff9f43;'>{row.pinnacle_mat}</b> &rarr; "
                f"<b style='color:#ff6b6b;'>{row.pinnacle_boss}</b><br>"
                f"<span style='color:#b5aa9c; font-size:11px;'>Drops: {row.key_drops}</span>"
            )
            txt.setWordWrap(True)
            txt.setStyleSheet("font-size: 12px;")
            cl.addWidget(txt)
            vl.addWidget(card)

        mythic_card = QFrame()
        mythic_card.setObjectName("okCard")
        ml = QVBoxLayout(mythic_card)
        m_txt = (
            "<b>Mythic Unique (Mor Eşya) Üretimi:</b><br>"
            "• <b>DLC'siz (Base Game):</b> Blacksmith -> Forge Equipment -> <b>2 Resplendent Spark + 50M Gold</b> ile Mythic Unique Cache bas!<br>"
            "• <b>Vessel of Hatred DLC ile:</b> Jeweler -> Craft Mythics -> 2 Spark + 18 ilgili Rune ile doğrudan istediğin Mythic'i seçip bas."
            if self.lang == "tr"
            else "<b>Mythic Unique Crafting:</b><br>"
            "• <b>Base Game (No DLC):</b> Blacksmith -> Forge Equipment -> craft a random <b>Mythic Unique Cache (2 Resplendent Sparks + 50M Gold)</b>.<br>"
            "• <b>With Vessel of Hatred DLC:</b> Jeweler -> Craft Mythics -> pick an exact Mythic using 2 Sparks + 18 matching Runes."
        )
        mlbl = QLabel(m_txt)
        mlbl.setWordWrap(True)
        mlbl.setStyleSheet("font-size: 11.5px; color: #d8f5e3;")
        ml.addWidget(mlbl)
        vl.addWidget(mythic_card)

        vl.addStretch(1)
        return self._scroll_wrap(inner)

    # --- Tab 4: Torment Survival Cap Checker ---
    def _build_caps_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setSpacing(8)

        intro = QLabel(
            "Karakter ekranındaki ('C' -> Stats & Materials) Armor ve 5 Direnç değerini girerek Torment sınırlarını kontrol et:"
            if self.lang == "tr"
            else "Enter Armor & 5 Resistances from Character Stats ('C') — or pre-fill from scanned equipped Gear Ledger:"
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #d9b878; font-weight: 600; font-size: 12px;")
        vl.addWidget(intro)

        grid = QGridLayout()
        grid.addWidget(QLabel("Torment Tier:"), 0, 0)
        self._tier_combo = QComboBox()
        self._tier_combo.addItems(
            [
                "Pre-Torment (0 penalty)",
                "Torment 1 (-250 Armor, -25% Res)",
                "Torment 2 (-500 Armor, -50% Res)",
                "Torment 3 (-750 Armor, -75% Res)",
                "Torment 4 (-1,000 Armor, -100% Res)",
            ]
        )
        self._tier_combo.setCurrentIndex(self.torment_tier)
        grid.addWidget(self._tier_combo, 0, 1, 1, 2)

        est_arm, est_res, scanned_n = (
            estimate_stats_from_ledger(self.build.id, self.ledger)
            if self.build
            else (850, {lbl: 55.0 for _, lbl in RESIST_ELEMENTS}, 0)
        )

        grid.addWidget(QLabel("Current Armor (Target: 1,000):"), 1, 0)
        self._armor_spin = QSpinBox()
        self._armor_spin.setRange(0, 20000)
        self._armor_spin.setValue(est_arm if scanned_n > 0 else 850)
        grid.addWidget(self._armor_spin, 1, 1)

        self._res_spins: dict[str, QDoubleSpinBox] = {}
        for idx, (_rk, lbl) in enumerate(RESIST_ELEMENTS):
            grid.addWidget(QLabel(f"{lbl} Resistance % (Target: 70%):"), 2 + idx, 0)
            sp = QDoubleSpinBox()
            sp.setRange(-100.0, 100.0)
            sp.setDecimals(1)
            sp.setValue(est_res.get(lbl, 55.0) if scanned_n > 0 else 55.0)
            grid.addWidget(sp, 2 + idx, 1)
            self._res_spins[lbl] = sp

        check_btn = QPushButton("Sınırları Kontrol Et" if self.lang == "tr" else "Check Survival Caps")
        check_btn.clicked.connect(self._run_cap_check)
        grid.addWidget(check_btn, 1, 2)
        vl.addLayout(grid)

        self._cap_result = QTextEdit()
        self._cap_result.setReadOnly(True)
        vl.addWidget(self._cap_result, 1)
        self._run_cap_check()
        return w

    def _run_cap_check(self) -> None:
        tier = self._tier_combo.currentIndex()
        armor = self._armor_spin.value()
        res_map = {lbl: sp.value() for lbl, sp in self._res_spins.items()}
        rep = check_torment_caps(tier, armor, res_map, already_penalized=True, lang=self.lang)
        lines = [
            f"=== Torment {rep.torment_tier} Survival Check ===",
            f"Armor: {rep.effective_armor} / {rep.armor_cap}" + (f" (DEFICIT: -{rep.armor_deficit})" if rep.armor_deficit else " (CAPPED!)"),
            "Resistances: " + " | ".join(f"{k}: {v:.0f}%" for k, v in rep.resistances.items()),
            "",
        ]
        for r in rep.recommendations:
            lines.append(f"• {r}")
        self._cap_result.setPlainText("\n".join(lines))

    # --- Tab 5: Interactive Searchable Glossary ---
    def _build_glossary_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        self._gloss_search = QLineEdit()
        self._gloss_search.setPlaceholderText(
            "Terim ara (örn: Lucky Hit, Brick, Obducite, Vulnerable, Overpower)..."
            if self.lang == "tr"
            else "Search jargon (e.g. Lucky Hit, Brick, Obducite, Vulnerable, Overpower)..."
        )
        self._gloss_search.textChanged.connect(self._render_glossary)
        vl.addWidget(self._gloss_search)

        self._gloss_out = QTextEdit()
        self._gloss_out.setReadOnly(True)
        vl.addWidget(self._gloss_out, 1)
        self._render_glossary("")
        return w

    def _render_glossary(self, query: str) -> None:
        q = query.strip().lower()
        blocks: list[str] = []
        for entry in GLOSSARY_ENTRIES:
            body = entry.text(self.lang)
            if q and q not in entry.term.lower() and q not in body.lower():
                continue
            blocks.append(f"<b style='color:#f5e6c8;'>{entry.term}</b><br><span style='color:#cfc6b8;'>{body}</span><br><br>")
        if not blocks:
            blocks.append("<span style='color:#9e9283;'>No matching terms found.</span>")
        self._gloss_out.setHtml("".join(blocks))

    # --- Tab 6: Smart Town Return Checklist ---
    def _build_town_tab(self) -> QWidget:
        w = QWidget()
        vl = QVBoxLayout(w)
        self._town_view = QTextEdit()
        self._town_view.setReadOnly(True)
        self._town_view.setPlainText(self.town_checklist.format_text(lang=self.lang))
        vl.addWidget(self._town_view, 1)

        row = QHBoxLayout()
        clr = QPushButton("Listeyi Temizle" if self.lang == "tr" else "Clear Session Checklist")
        clr.clicked.connect(self._clear_town)
        row.addWidget(clr)
        row.addStretch(1)
        vl.addLayout(row)
        return w

    def _clear_town(self) -> None:
        self.town_checklist.clear()
        self._town_view.setPlainText(self.town_checklist.format_text(lang=self.lang))
