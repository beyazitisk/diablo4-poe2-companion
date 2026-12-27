from __future__ import annotations

import html
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import yaml
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    ActivityNodeAlloc,
    ActivityTreeSpec,
    BuildProfile,
    SkillComboRecommendation,
    SkillPhase,
    SkillStep,
    recommend_skill_combo,
)
from d4companion.data import (
    DlcConfig,
    build_season_blessing_trees,
    get_season_blessings_profiles,
    lookup_dlc_class,
    lookup_dlc_skill,
)
from d4companion.i18n import cluster_label, tr
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.state import ProgressStore

_SKILL_NOTES_PATH = Path(__file__).resolve().parents[1] / "data" / "skill_notes.yaml"
_BAR_KEYS = ["LMB", "RMB", "1", "2", "3", "4"]
_CLUSTER_ORDER = [
    "Basic",
    "Core",
    "Fury",
    "Spirit",
    "Minor Destruction",
    "Major Destruction",
    "Combat",
    "Essence",
    "Focus",
    "Aura",
    "Defensive",
    "Brawling",
    "Subterfuge",
    "Conjuration",
    "Wrath",
    "Summoning",
    "Archfiend",
    "Valor",
    "Potency",
    "Macabre",
    "Weapon Mastery",
    "Mastery",
    "Imbuement",
    "Agility",
    "Companion",
    "Corruption",
    "Sigil",
    "Justice",
    "Ultimate",
    "Key Passive",
    "Passive",
    "Active Skill",
]


def _esc_qt(text: str) -> str:
    """Escape '&' for Qt widgets (QPushButton / QCheckBox / QTabWidget) that interpret mnemonics."""
    return text.replace("&", "&&")


def _esc_html(text: str) -> str:
    return html.escape(text, quote=True)


@lru_cache(maxsize=1)
def _load_skill_notes() -> dict[str, dict[str, str]]:
    if not _SKILL_NOTES_PATH.exists():
        return {}
    raw = yaml.safe_load(_SKILL_NOTES_PATH.read_text(encoding="utf-8")) or {}
    return dict(raw.get("skills") or {})


def lookup_skill_note(skill_name: str, explicit_note: str | None = None, lang: str = "en") -> str | None:
    notes = _load_skill_notes()
    entry = notes.get(skill_name.strip().lower())
    if entry:
        if lang == "tr" and entry.get("tr"):
            return str(entry["tr"])
        if entry.get("en"):
            return str(entry["en"])
    return explicit_note


class SkillTreeHelperWindow(QWidget):
    """Always-on-top dockable Step-by-Step Skill Tree Assistant (hotkey F4)."""

    def __init__(
        self,
        progress: ProgressStore,
        dlc_config: DlcConfig | None = None,
        lang: str = "en",
        on_layout_changed: Callable[[dict[str, int]], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        self.progress = progress
        self.dlc_config = dlc_config or DlcConfig()
        self.lang = lang
        self._on_layout_changed = on_layout_changed
        self._applying_layout: bool = False
        self._mini_mode: bool = False
        self._expanded_size: tuple[int, int] = (524, 860)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.setInterval(350)
        self._layout_timer.timeout.connect(self._emit_layout_saved)
        self._build: BuildProfile | None = None
        self._last_build_id: str | None = None

        # Multi-phase step-by-step state
        self._phases: list[SkillPhase] = []
        self._active_phase_idx: int = 0
        self._has_official_order: bool = False
        self._phase_buttons: list[QPushButton] = []
        self._step_rows: dict[int, dict[str, Any]] = {}
        self._steps_scroll: QScrollArea | None = None

        # Summary tab checkboxes (backwards-compatible attribute)
        self._checkboxes: list[tuple[str, QCheckBox]] = []

        # Seasonal & Activity Trees tab state
        self._activity_trees: list[ActivityTreeSpec] = []
        self._active_tree_idx: int = 0
        self._activity_rows: dict[str, dict[str, Any]] = {}

        # Live Best Combo state + Action Bar slot tracking
        self._combo_show_full: bool = False
        self._last_combo: SkillComboRecommendation | None = None
        self._bar_slot_widgets: list[tuple[str, QLabel]] = []

        self.setWindowTitle(tr("skill_helper_title", self.lang))
        self.resize(524, 860)
        self.setStyleSheet(DESKTOP_THEME_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        # Header bar
        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self._title_lbl = QLabel(tr("skill_helper_title", self.lang))
        self._title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #f5ecde;")
        hdr.addWidget(self._title_lbl, 1)

        self._op_lbl = QLabel(tr("opacity_label", self.lang))
        self._op_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hdr.addWidget(self._op_lbl)
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(55, 100)
        self._opacity.setValue(95)
        self._opacity.setFixedWidth(64)
        self._opacity.valueChanged.connect(self._on_opacity_changed)
        hdr.addWidget(self._opacity)

        self._btn_mini = QPushButton(tr("btn_mini_mode", self.lang))
        self._btn_mini.setToolTip(
            "Sadece Sıradaki Puan + En İyi Kombo şeridine küçült / genişlet"
            if self.lang == "tr"
            else "Collapse to compact Next Skill + Best Combo combat strip"
        )
        self._btn_mini.clicked.connect(lambda: self.set_mini_mode(not self._mini_mode))
        hdr.addWidget(self._btn_mini)

        self._btn_reset = QPushButton(tr("reset_btn", self.lang))
        self._btn_reset.clicked.connect(self._reset_progress)
        hdr.addWidget(self._btn_reset)
        root.addLayout(hdr)

        self._sub_lbl = QLabel("")
        self._sub_lbl.setStyleSheet("font-size: 11.5px; color: #a89e92;")
        self._sub_lbl.setWordWrap(True)
        root.addWidget(self._sub_lbl)

        self._prog = QProgressBar()
        root.addWidget(self._prog)

        # Compact Mini Combat Bar (shown ONLY in Mini Mode: Next Skill + Best Combo)
        self._mini_panel = QFrame()
        self._mini_panel.setObjectName("accentCard")
        mpl = QVBoxLayout(self._mini_panel)
        mpl.setContentsMargins(10, 8, 10, 8)
        mpl.setSpacing(6)

        mini_top = QHBoxLayout()
        mini_top.setSpacing(6)
        self._mini_lvl_pill = QLabel("")
        self._mini_lvl_pill.setObjectName("pillGold")
        mini_top.addWidget(self._mini_lvl_pill)
        self._mini_next_lbl = QLabel("")
        self._mini_next_lbl.setWordWrap(True)
        self._mini_next_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #fff6e5;")
        mini_top.addWidget(self._mini_next_lbl, 1)
        self._btn_mini_done = QPushButton(tr("mini_next_done_btn", self.lang))
        self._btn_mini_done.setObjectName("primaryBtn")
        self._btn_mini_done.clicked.connect(self._on_mark_next_done)
        mini_top.addWidget(self._btn_mini_done)
        self._btn_mini_undo = QPushButton("←")
        self._btn_mini_undo.setFixedWidth(36)
        self._btn_mini_undo.setStyleSheet("padding: 4px 0px; font-weight: 700; font-size: 13px;")
        self._btn_mini_undo.clicked.connect(self._on_undo_last_step)
        mini_top.addWidget(self._btn_mini_undo)
        mpl.addLayout(mini_top)

        self._mini_combo_lbl = QLabel("")
        self._mini_combo_lbl.setWordWrap(True)
        self._mini_combo_lbl.setStyleSheet(
            "background-color: #131c18; border: 1px solid #2b5944; border-radius: 5px; "
            "padding: 5px 7px; font-size: 11px; color: #f5ecde;"
        )
        mpl.addWidget(self._mini_combo_lbl)
        self._mini_panel.hide()
        root.addWidget(self._mini_panel)

        # Top banners container (DLC class alert + compact Action Bar + Class Mechanic)
        self._top_box = QWidget()
        self._top_layout = QVBoxLayout(self._top_box)
        self._top_layout.setContentsMargins(0, 0, 0, 0)
        self._top_layout.setSpacing(6)
        root.addWidget(self._top_box)

        # Empty-state placeholder (hidden when build has skills)
        self._empty_card = QFrame()
        self._empty_card.setObjectName("card")
        el = QVBoxLayout(self._empty_card)
        self._empty_lbl = QLabel(tr("no_skills_msg", self.lang))
        self._empty_lbl.setWordWrap(True)
        self._empty_lbl.setStyleSheet("color: #c4b9aa; font-size: 12px;")
        el.addWidget(self._empty_lbl)
        self._empty_card.hide()
        root.addWidget(self._empty_card)

        # Main 3-tab workspace: Step-by-Step Leveling Order (Default) + Total Summary + Seasonal & Activity
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet("QTabBar::tab { padding: 7px 11px; font-size: 11.5px; }")
        self._tabs.currentChanged.connect(lambda _idx: self._update_progress_bar())

        # --- Tab 0: Step-by-Step Order ---
        self._steps_tab = QWidget()
        steps_tab_layout = QVBoxLayout(self._steps_tab)
        steps_tab_layout.setContentsMargins(8, 8, 8, 8)
        steps_tab_layout.setSpacing(7)

        # Phase selector strip (shown when build has >1 Maxroll phases)
        self._phase_bar = QWidget()
        self._phase_bar_layout = QHBoxLayout(self._phase_bar)
        self._phase_bar_layout.setContentsMargins(0, 0, 0, 0)
        self._phase_bar_layout.setSpacing(5)
        self._phase_bar.hide()
        steps_tab_layout.addWidget(self._phase_bar)

        # Phase Respec Transition alert banner
        self._respec_card = QFrame()
        self._respec_card.setObjectName("warnCard")
        rl = QVBoxLayout(self._respec_card)
        rl.setContentsMargins(10, 6, 10, 6)
        self._respec_lbl = QLabel("")
        self._respec_lbl.setWordWrap(True)
        self._respec_lbl.setStyleSheet("color: #f5c26b; font-size: 11px;")
        rl.addWidget(self._respec_lbl)
        self._respec_card.hide()
        steps_tab_layout.addWidget(self._respec_card)

        # Hero "NEXT SKILL POINT" Card
        self._hero_card = QFrame()
        self._hero_card.setObjectName("accentCard")
        hl = QVBoxLayout(self._hero_card)
        hl.setContentsMargins(11, 9, 11, 9)
        hl.setSpacing(6)

        hero_meta = QHBoxLayout()
        hero_meta.setSpacing(6)
        self._hero_kicker = QLabel(tr("skill_next_point_hdr", self.lang))
        self._hero_kicker.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
        )
        hero_meta.addWidget(self._hero_kicker)
        self._hero_pill = QLabel("")
        self._hero_pill.setObjectName("pillGold")
        hero_meta.addWidget(self._hero_pill)
        hero_meta.addStretch(1)
        self._hero_cluster = QLabel("")
        self._hero_cluster.setStyleSheet("font-size: 11px; color: #b8ad9f; font-weight: 600;")
        hero_meta.addWidget(self._hero_cluster)
        hl.addLayout(hero_meta)

        self._hero_action_lbl = QLabel("")
        self._hero_action_lbl.setWordWrap(True)
        self._hero_action_lbl.setStyleSheet("font-size: 15.5px; font-weight: 700; color: #fff6e5;")
        hl.addWidget(self._hero_action_lbl)

        self._hero_note_lbl = QLabel("")
        self._hero_note_lbl.setWordWrap(True)
        self._hero_note_lbl.setStyleSheet("font-size: 11.5px; color: #c7bdb0;")
        self._hero_note_lbl.hide()
        hl.addWidget(self._hero_note_lbl)

        self._hero_dlc_lbl = QLabel("")
        self._hero_dlc_lbl.setWordWrap(True)
        self._hero_dlc_lbl.setStyleSheet(
            "background-color: #3a2612; color: #fde3a7; font-size: 11px; padding: 5px 7px; border-radius: 4px;"
        )
        self._hero_dlc_lbl.hide()
        hl.addWidget(self._hero_dlc_lbl)

        hero_btns = QHBoxLayout()
        hero_btns.setSpacing(6)
        self._btn_done_next = QPushButton(tr("skill_btn_done_next", self.lang))
        self._btn_done_next.setObjectName("primaryBtn")
        self._btn_done_next.clicked.connect(self._on_mark_next_done)
        hero_btns.addWidget(self._btn_done_next)

        self._btn_undo = QPushButton(tr("skill_btn_undo", self.lang))
        self._btn_undo.clicked.connect(self._on_undo_last_step)
        hero_btns.addWidget(self._btn_undo)

        hero_btns.addStretch(1)

        self._jump_lbl = QLabel(tr("skill_jump_lvl_lbl", self.lang))
        self._jump_lbl.setStyleSheet("font-size: 11px; color: #a89e92;")
        hero_btns.addWidget(self._jump_lbl)

        self._jump_spin = QSpinBox()
        self._jump_spin.setRange(2, 60)
        self._jump_spin.setValue(2)
        self._jump_spin.setFixedWidth(56)
        hero_btns.addWidget(self._jump_spin)

        self._btn_jump = QPushButton(tr("skill_btn_jump", self.lang))
        self._btn_jump.clicked.connect(self._on_jump_to_level)
        hero_btns.addWidget(self._btn_jump)
        hl.addLayout(hero_btns)

        steps_tab_layout.addWidget(self._hero_card)

        # Live "BEST COMBO WITH CURRENT SKILLS" Card
        self._combo_card = QFrame()
        self._combo_card.setObjectName("comboCard")
        self._combo_card.setStyleSheet(
            "QFrame#comboCard { background-color: #131c18; border: 1px solid #2b5944; border-radius: 7px; }"
        )
        cbl = QVBoxLayout(self._combo_card)
        cbl.setContentsMargins(10, 7, 10, 7)
        cbl.setSpacing(4)

        combo_hdr_row = QHBoxLayout()
        combo_hdr_row.setSpacing(6)
        self._combo_kicker = QLabel(tr("combo_hdr_current", self.lang))
        self._combo_kicker.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #5fe39d; letter-spacing: 0.5px; border: none;"
        )
        combo_hdr_row.addWidget(self._combo_kicker)

        self._combo_pill = QLabel("")
        self._combo_pill.setStyleSheet(
            "background-color: #1b3629; color: #8af0b8; border: 1px solid #2f694e; "
            "border-radius: 4px; padding: 1px 6px; font-size: 9.5px; font-weight: 700;"
        )
        combo_hdr_row.addWidget(self._combo_pill)
        combo_hdr_row.addStretch(1)

        self._btn_combo_mode = QPushButton(tr("combo_btn_show_full", self.lang))
        self._btn_combo_mode.setStyleSheet(
            "background-color: #192620; color: #b8e8cf; border: 1px solid #2d5944; "
            "border-radius: 4px; padding: 2px 7px; font-size: 10px; font-weight: 600;"
        )
        self._btn_combo_mode.clicked.connect(self._on_toggle_combo_mode)
        self._btn_combo_mode.hide()
        combo_hdr_row.addWidget(self._btn_combo_mode)
        cbl.addLayout(combo_hdr_row)

        self._combo_chain_lbl = QLabel("")
        self._combo_chain_lbl.setWordWrap(True)
        self._combo_chain_lbl.setStyleSheet("font-size: 11.5px; color: #f5ecde; border: none;")
        cbl.addWidget(self._combo_chain_lbl)

        self._combo_tip_lbl = QLabel("")
        self._combo_tip_lbl.setWordWrap(True)
        self._combo_tip_lbl.setStyleSheet("font-size: 10.5px; color: #bfd6c9; border: none;")
        cbl.addWidget(self._combo_tip_lbl)

        self._combo_meta_lbl = QLabel("")
        self._combo_meta_lbl.setWordWrap(True)
        self._combo_meta_lbl.setStyleSheet("font-size: 10px; color: #96ada0; border: none;")
        self._combo_meta_lbl.hide()
        cbl.addWidget(self._combo_meta_lbl)

        self._combo_card.hide()
        steps_tab_layout.addWidget(self._combo_card)

        self._order_source_lbl = QLabel("")
        self._order_source_lbl.setWordWrap(True)
        self._order_source_lbl.setStyleSheet("font-size: 10.5px; color: #8c8276; padding: 0 2px;")
        steps_tab_layout.addWidget(self._order_source_lbl)

        # Scrollable 1-point-per-row step list
        self._steps_scroll = QScrollArea()
        self._steps_scroll.setWidgetResizable(True)
        self._steps_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._steps_scroll.setWidget(QWidget())
        steps_tab_layout.addWidget(self._steps_scroll, 1)

        # --- Tab 1: Total Summary (By Cluster) ---
        self._summary_tab = QWidget()
        summary_tab_layout = QVBoxLayout(self._summary_tab)
        summary_tab_layout.setContentsMargins(6, 6, 6, 6)
        summary_tab_layout.setSpacing(6)

        self._summary_scroll = QScrollArea()
        self._summary_scroll.setWidgetResizable(True)
        self._summary_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._summary_scroll.setWidget(QWidget())
        summary_tab_layout.addWidget(self._summary_scroll, 1)

        # --- Tab 2: Seasonal & Activity Trees (War Plans / Tyrael's Boons) ---
        self._activity_tab = QWidget()
        act_tab_layout = QVBoxLayout(self._activity_tab)
        act_tab_layout.setContentsMargins(8, 8, 8, 8)
        act_tab_layout.setSpacing(7)

        # Tree selector bar
        act_sel_row = QHBoxLayout()
        act_sel_row.setSpacing(6)
        self._act_sel_lbl = QLabel(tr("activity_select_lbl", self.lang))
        self._act_sel_lbl.setStyleSheet("font-size: 11.5px; color: #cfa254; font-weight: 700;")
        act_sel_row.addWidget(self._act_sel_lbl)
        self._act_combo = QComboBox()
        self._act_combo.currentIndexChanged.connect(self._on_select_activity_tree)
        act_sel_row.addWidget(self._act_combo, 1)
        act_tab_layout.addLayout(act_sel_row)

        self._act_empty_card = QFrame()
        self._act_empty_card.setObjectName("card")
        ael = QVBoxLayout(self._act_empty_card)
        self._act_empty_lbl = QLabel(tr("activity_empty_msg", self.lang))
        self._act_empty_lbl.setWordWrap(True)
        self._act_empty_lbl.setStyleSheet("color: #c4b9aa; font-size: 11.5px;")
        ael.addWidget(self._act_empty_lbl)
        self._act_empty_card.hide()
        act_tab_layout.addWidget(self._act_empty_card)

        # Hero "NEXT ACTIVITY NODE" card
        self._act_hero_card = QFrame()
        self._act_hero_card.setObjectName("accentCard")
        ahl = QVBoxLayout(self._act_hero_card)
        ahl.setContentsMargins(11, 9, 11, 9)
        ahl.setSpacing(6)

        act_meta = QHBoxLayout()
        act_meta.setSpacing(6)
        self._act_hero_kicker = QLabel(tr("activity_next_node_hdr", self.lang))
        self._act_hero_kicker.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
        )
        act_meta.addWidget(self._act_hero_kicker)
        self._act_hero_pill = QLabel("")
        self._act_hero_pill.setObjectName("pillGold")
        act_meta.addWidget(self._act_hero_pill)
        act_meta.addStretch(1)
        self._act_hero_cat = QLabel("")
        self._act_hero_cat.setStyleSheet("font-size: 10.5px; color: #b8ad9f; font-weight: 700;")
        act_meta.addWidget(self._act_hero_cat)
        ahl.addLayout(act_meta)

        self._act_hero_title = QLabel("")
        self._act_hero_title.setWordWrap(True)
        self._act_hero_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #fff6e5;")
        ahl.addWidget(self._act_hero_title)

        self._act_hero_desc = QLabel("")
        self._act_hero_desc.setWordWrap(True)
        self._act_hero_desc.setStyleSheet("font-size: 11.5px; color: #c7bdb0;")
        ahl.addWidget(self._act_hero_desc)

        act_btns = QHBoxLayout()
        act_btns.setSpacing(6)
        self._btn_act_done = QPushButton(tr("skill_btn_done_next", self.lang))
        self._btn_act_done.setObjectName("primaryBtn")
        self._btn_act_done.clicked.connect(self._on_mark_next_activity_done)
        act_btns.addWidget(self._btn_act_done)

        self._btn_act_undo = QPushButton(tr("skill_btn_undo", self.lang))
        self._btn_act_undo.clicked.connect(self._on_undo_last_activity)
        act_btns.addWidget(self._btn_act_undo)
        act_btns.addStretch(1)
        ahl.addLayout(act_btns)

        act_tab_layout.addWidget(self._act_hero_card)

        self._act_tip_lbl = QLabel("")
        self._act_tip_lbl.setWordWrap(True)
        self._act_tip_lbl.setStyleSheet(
            "background-color: #1c1813; border: 1px solid #3c3123; border-radius: 5px; "
            "padding: 5px 8px; font-size: 10.5px; color: #d4c4a8;"
        )
        self._act_tip_lbl.hide()
        act_tab_layout.addWidget(self._act_tip_lbl)

        # Active War Plan Strict-Order Sequence Tracker Card
        self._wp_card = QFrame()
        self._wp_card.setObjectName("card")
        wpl = QVBoxLayout(self._wp_card)
        wpl.setContentsMargins(9, 7, 9, 7)
        wpl.setSpacing(5)

        wp_hdr_row = QHBoxLayout()
        wp_hdr_row.setSpacing(6)
        self._wp_kicker = QLabel(tr("warplan_seq_hdr", self.lang))
        self._wp_kicker.setStyleSheet(
            "font-size: 10px; font-weight: 800; color: #ecc77d; letter-spacing: 0.4px;"
        )
        wp_hdr_row.addWidget(self._wp_kicker, 1)
        self._wp_pill = QLabel("0/5")
        self._wp_pill.setObjectName("pillGold")
        wp_hdr_row.addWidget(self._wp_pill)
        self._btn_wp_reset = QPushButton(tr("reset_btn", self.lang))
        self._btn_wp_reset.setStyleSheet("padding: 2px 7px; font-size: 10px;")
        self._btn_wp_reset.clicked.connect(self._on_reset_warplan_seq)
        wp_hdr_row.addWidget(self._btn_wp_reset)
        wpl.addLayout(wp_hdr_row)

        self._wp_steps_row = QHBoxLayout()
        self._wp_steps_row.setSpacing(4)
        self._wp_buttons: list[QPushButton] = []
        wpl.addLayout(self._wp_steps_row)

        self._wp_note_lbl = QLabel("")
        self._wp_note_lbl.setWordWrap(True)
        self._wp_note_lbl.setStyleSheet("font-size: 10px; color: #b5a999;")
        wpl.addWidget(self._wp_note_lbl)

        self._wp_warn_lbl = QLabel("")
        self._wp_warn_lbl.setWordWrap(True)
        self._wp_warn_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #f5c26b;")
        self._wp_warn_lbl.hide()
        wpl.addWidget(self._wp_warn_lbl)
        act_tab_layout.addWidget(self._wp_card)

        self._act_scroll = QScrollArea()
        self._act_scroll.setWidgetResizable(True)
        self._act_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._act_scroll.setWidget(QWidget())
        act_tab_layout.addWidget(self._act_scroll, 1)

        self._tabs.addTab(self._steps_tab, _esc_qt(tr("skill_tab_steps", self.lang)))
        self._tabs.addTab(self._summary_tab, _esc_qt(tr("skill_tab_summary", self.lang)))
        self._tabs.addTab(self._activity_tab, _esc_qt(tr("skill_tab_activity", self.lang)))
        root.addWidget(self._tabs, 1)

        self._footer_lbl = QLabel(tr("skill_footer", self.lang, hotkey="F4"))
        self._footer_lbl.setStyleSheet("font-size: 10.5px; color: #7c7267;")
        root.addWidget(self._footer_lbl)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_context(self, build: BuildProfile | None, dlc_config: DlcConfig, lang: str) -> None:
        new_id = build.id if build is not None else None
        if new_id != self._last_build_id:
            self._active_phase_idx = 0
            self._active_tree_idx = 0
            self._combo_show_full = False
            self._last_build_id = new_id

        self._build = build
        self.dlc_config = dlc_config
        self.lang = lang

        self.setWindowTitle(tr("skill_helper_title", self.lang))
        self._title_lbl.setText(tr("skill_helper_title", self.lang))
        self._op_lbl.setText(tr("opacity_label", self.lang))
        self._btn_mini.setText(tr("btn_expand_mode" if self._mini_mode else "btn_mini_mode", self.lang))
        self._btn_mini_done.setText(tr("mini_next_done_btn", self.lang))
        self._btn_reset.setText(tr("reset_btn", self.lang))
        self._empty_lbl.setText(tr("no_skills_msg", self.lang))
        self._tabs.setTabText(0, _esc_qt(tr("skill_tab_steps", self.lang)))
        self._tabs.setTabText(1, _esc_qt(tr("skill_tab_summary", self.lang)))
        self._tabs.setTabText(2, _esc_qt(tr("skill_tab_activity", self.lang)))
        self._btn_done_next.setText(tr("skill_btn_done_next", self.lang))
        self._btn_undo.setText(tr("skill_btn_undo", self.lang))
        self._jump_lbl.setText(tr("skill_jump_lvl_lbl", self.lang))
        self._btn_jump.setText(tr("skill_btn_jump", self.lang))
        self._act_sel_lbl.setText(tr("activity_select_lbl", self.lang))
        self._act_empty_lbl.setText(tr("activity_empty_msg", self.lang))
        self._btn_act_done.setText(tr("skill_btn_done_next", self.lang))
        self._btn_act_undo.setText(tr("skill_btn_undo", self.lang))
        self._wp_kicker.setText(tr("warplan_seq_hdr", self.lang))
        self._btn_wp_reset.setText(tr("reset_btn", self.lang))
        self._footer_lbl.setText(tr("skill_footer", self.lang, hotkey="F4"))
        self._rebuild()

    def mark_next_step_from_hotkey(
        self,
        build: BuildProfile | None,
        dlc_config: DlcConfig,
        lang: str,
    ) -> tuple[SkillStep | None, SkillStep | None, str]:
        """Advance the next Skill Point via global F6 hotkey even if F4 window has never been opened.

        Returns (completed_step, new_next_step, combo_chain_plain_text).
        """
        if build is None:
            return None, None, ""
        if self._build is None or self._build.id != build.id or self.lang != lang:
            self.set_context(build, dlc_config, lang)
        phase = self.active_phase
        if phase is None:
            return None, None, ""
        done_set = self.progress.get_skill_steps_done(build.id, phase=phase.name)
        done_step = self._find_next_step(phase, done_set)
        if done_step is None:
            return None, None, ""
        self.progress.set_skill_step_done(build.id, done_step.step, True, phase=phase.name)
        self._refresh_step_visuals(scroll_to_next=True)
        new_done = self.progress.get_skill_steps_done(build.id, phase=phase.name)
        new_next = self._find_next_step(phase, new_done)
        combo_plain = ""
        if self._last_combo is not None and self._last_combo.combo_steps:
            chain = " → ".join(s.skill for s in self._last_combo.combo_steps[:4])
            lbl = "Kombo" if lang == "tr" else "Combo"
            combo_plain = f"{lbl}: {chain}"
        return done_step, new_next, combo_plain

    @property
    def active_activity_tree(self) -> ActivityTreeSpec | None:
        if not self._activity_trees:
            return None
        idx = max(0, min(self._active_tree_idx, len(self._activity_trees) - 1))
        return self._activity_trees[idx]

    @property
    def active_phase(self) -> SkillPhase | None:
        if not self._phases:
            return None
        idx = max(0, min(self._active_phase_idx, len(self._phases) - 1))
        return self._phases[idx]

    def _active_phase_key(self) -> str:
        ph = self.active_phase
        return ph.name if ph is not None else "default"

    # ------------------------------------------------------------------
    # Layout builders
    # ------------------------------------------------------------------
    @staticmethod
    def _clear_layout(layout: QVBoxLayout | QHBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _rebuild(self) -> None:
        self._clear_layout(self._top_layout)
        self._clear_layout(self._phase_bar_layout)
        self._phase_buttons.clear()
        self._step_rows.clear()
        self._checkboxes.clear()
        self._phases = []
        self._activity_trees = []
        self._activity_rows.clear()
        self._bar_slot_widgets.clear()
        self._last_combo = None
        self._has_official_order = False
        if self._steps_scroll is not None:
            self._steps_scroll.setWidget(QWidget())
        self._summary_scroll.setWidget(QWidget())
        self._act_scroll.setWidget(QWidget())

        if self._build is None:
            self._sub_lbl.setText("No build selected." if self.lang == "en" else "Aktif build seçilmedi.")
            self._empty_card.hide()
            self._tabs.hide()
            self._prog.setRange(0, 1)
            self._prog.setValue(0)
            return

        self._sub_lbl.setText(
            f"{self._build.name} ({self._build.class_name}) • {self.dlc_config.label(self.lang)}"
        )

        # DLC Class alert (e.g. Spiritborn / Warlock when No-DLC)
        cls_adv = lookup_dlc_class(self._build.class_name, self.dlc_config, lang=self.lang)
        if cls_adv is not None and not cls_adv.is_owned:
            warn_card = QFrame()
            warn_card.setObjectName("warnCard")
            wl = QVBoxLayout(warn_card)
            wl.setContentsMargins(10, 6, 10, 6)
            lbl = QLabel(
                f"<b>{_esc_html(tr('no_dlc_alert', self.lang))}: {_esc_html(cls_adv.title)}</b>"
                f"<br>{_esc_html(cls_adv.alternative)}"
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #f5c26b; font-size: 11px;")
            wl.addWidget(lbl)
            self._top_layout.addWidget(warn_card)

        skills = self._build.skills
        if skills is None or (
            not skills.skill_bar
            and not skills.allocations
            and not skills.leveling_order
            and not skills.phases
        ):
            self._empty_card.show()
            self._tabs.hide()
            self._prog.setRange(0, 1)
            self._prog.setValue(0)
            return

        self._empty_card.hide()
        self._tabs.show()

        # Compact Action Bar (6 Slots)
        if skills.skill_bar:
            bar_card = QFrame()
            bar_card.setObjectName("card")
            bl = QVBoxLayout(bar_card)
            bl.setContentsMargins(8, 6, 8, 6)
            bl.setSpacing(4)
            hdr = QLabel(f"<b>{_esc_html(tr('action_bar', self.lang))}</b>")
            hdr.setStyleSheet("color: #cfa254; font-size: 11px;")
            bl.addWidget(hdr)

            bar_keys = ["Sol", "Sağ", "1", "2", "3", "4"] if self.lang == "tr" else _BAR_KEYS
            row = QHBoxLayout()
            row.setSpacing(4)
            for idx, sk_name in enumerate(skills.skill_bar[:6]):
                key_lbl = bar_keys[idx] if idx < len(bar_keys) else str(idx + 1)
                slot_box = QLabel(
                    f"<div style='text-align:center;'><span style='color:#9e9283;font-size:9px;'>{_esc_html(key_lbl)}</span>"
                    f"<br><b style='color:#f5ecde;font-size:10px;'>{_esc_html(sk_name)}</b></div>"
                )
                slot_box.setWordWrap(True)
                slot_box.setStyleSheet(
                    "background-color: #211d19; border: 1px solid #3c342c; border-radius: 5px; padding: 3px 4px;"
                )
                row.addWidget(slot_box, 1)
                self._bar_slot_widgets.append((sk_name, slot_box))
            bl.addLayout(row)
            self._top_layout.addWidget(bar_card)

        # Compact Character Specialization Card (supports ALL 8 Diablo IV classes!)
        spec = self._build.specialization
        if spec is not None and (spec.choices or spec.weapon_assignments):
            sp_card = QFrame()
            sp_card.setObjectName("card")
            spl = QVBoxLayout(sp_card)
            spl.setContentsMargins(9, 6, 9, 6)
            spl.setSpacing(3)
            hdr_line = (
                f"<b style='color:#cfa254;'>{_esc_html(tr('spec_header', self.lang))}</b>"
                f" <span style='color:#8f8579; font-size:10.5px;'>• {_esc_html(spec.system_name)}</span>"
            )
            spl.addWidget(QLabel(hdr_line))

            lines: list[str] = []
            bond_lbl = tr("spec_bond_tag", self.lang)
            for ch in spec.choices:
                bond_badge = (
                    f" <span style='color:#ecc77d;'>★ ({_esc_html(bond_lbl)})</span>" if ch.is_bonded else ""
                )
                line = f"<span style='color:#a89e92;'>{_esc_html(ch.slot)}:</span> <b style='color:#f5ecde;'>{_esc_html(ch.name)}</b>{bond_badge}"
                if ch.detail and len(spec.choices) <= 2:
                    line += f"<br><span style='color:#9c9286; font-size:10.5px;'>{_esc_html(ch.detail)}</span>"
                lines.append(line)
            if spec.weapon_assignments:
                assigns = ", ".join(
                    f"{_esc_html(str(k))} → {_esc_html(str(v))}"
                    for k, v in spec.weapon_assignments.items()
                )
                lines.append(
                    f"<span style='color:#a89e92;'>{_esc_html(tr('weapon_assignments', self.lang))}:</span> {assigns}"
                )
            sep = "<br>" if len(spec.choices) <= 3 else " &nbsp;•&nbsp; "
            body_lbl = QLabel(sep.join(lines))
            body_lbl.setWordWrap(True)
            body_lbl.setStyleSheet("font-size: 11px; color: #e2d9cb;")
            spl.addWidget(body_lbl)
            self._top_layout.addWidget(sp_card)
        elif skills.class_mechanic:
            cm_card = QFrame()
            cm_card.setObjectName("card")
            cl = QVBoxLayout(cm_card)
            cl.setContentsMargins(9, 6, 9, 6)
            details: list[str] = []
            if skills.class_mechanic.get("technique"):
                details.append(
                    f"{_esc_html(tr('technique_slot', self.lang))}: <b>{_esc_html(str(skills.class_mechanic['technique']))}</b>"
                )
            if isinstance(skills.class_mechanic.get("weapon_assignments"), dict):
                assigns = ", ".join(
                    f"{_esc_html(str(k))} → {_esc_html(str(v))}"
                    for k, v in skills.class_mechanic["weapon_assignments"].items()
                )
                details.append(f"{_esc_html(tr('weapon_assignments', self.lang))}: {assigns}")
            for k, v in skills.class_mechanic.items():
                if k not in ("technique", "weapon_assignments"):
                    details.append(f"{_esc_html(k.replace('_', ' ').title())}: <b>{_esc_html(str(v))}</b>")
            hdr_html = f"<b style='color:#cfa254;'>{_esc_html(tr('class_mechanic', self.lang))}:</b> "
            lbl = QLabel(hdr_html + " &nbsp;•&nbsp; ".join(details))
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size: 11px; color: #e2d9cb;")
            cl.addWidget(lbl)
            self._top_layout.addWidget(cm_card)

        # Resolve leveling phases (official Maxroll phases -> leveling_order -> smart 1-by-1 order)
        self._has_official_order = bool(skills.phases or skills.leveling_order)
        self._phases = skills.resolve_phases(lang=self.lang)
        if self._active_phase_idx >= len(self._phases):
            self._active_phase_idx = 0

        # Build Phase selector pills if multiple phases exist
        if len(self._phases) > 1:
            for idx, ph in enumerate(self._phases):
                btn = QPushButton(_esc_qt(f"{ph.name} ({len(ph.steps)})"))
                btn.setCheckable(True)
                btn.setChecked(idx == self._active_phase_idx)
                btn.clicked.connect(lambda _chk, i=idx: self._select_phase(i))
                self._phase_bar_layout.addWidget(btn, 1)
                self._phase_buttons.append(btn)
            self._style_phase_buttons()
            self._phase_bar.show()
        else:
            self._phase_bar.hide()

        # Build Tab 0 (Step-by-Step), Tab 1 (Total Summary), and Tab 2 (Seasonal & Activity Trees)
        self._rebuild_active_phase_rows()
        self._rebuild_summary_tab()
        self._rebuild_activity_tab()
        self._refresh_warplan_sequence_card()
        self._update_progress_bar()
        self._apply_mini_visibility()

    def _style_phase_buttons(self) -> None:
        for idx, btn in enumerate(self._phase_buttons):
            active = idx == self._active_phase_idx
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    "background-color: #362815; border: 1px solid #cfa254; color: #ecc77d; "
                    "border-radius: 6px; padding: 5px 8px; font-size: 11px; font-weight: 700;"
                )
            else:
                btn.setStyleSheet(
                    "background-color: #191613; border: 1px solid #332c25; color: #a89e92; "
                    "border-radius: 6px; padding: 5px 8px; font-size: 11px; font-weight: 600;"
                )

    def _select_phase(self, idx: int) -> None:
        if 0 <= idx < len(self._phases) and idx != self._active_phase_idx:
            self._active_phase_idx = idx
            self._style_phase_buttons()
            self._rebuild_active_phase_rows()
            self._update_progress_bar()

    def _rebuild_active_phase_rows(self) -> None:
        self._step_rows.clear()

        container = QWidget()
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 2, 4, 6)
        list_layout.setSpacing(4)

        phase = self.active_phase
        if phase is None or self._build is None:
            if self._steps_scroll is not None:
                self._steps_scroll.setWidget(container)
            self._respec_card.hide()
            self._hero_card.hide()
            self._combo_card.hide()
            self._order_source_lbl.setText("")
            return

        self._hero_card.show()

        # Respec alert banner if switching phase refunds earlier skills
        if phase.respec_removed:
            removed_str = ", ".join(phase.respec_removed)
            self._respec_lbl.setText(
                f"<b>{_esc_html(tr('skill_phase_respec', self.lang))}</b> {_esc_html(removed_str)}"
            )
            self._respec_card.show()
        else:
            self._respec_card.hide()

        # Source caption
        if self._has_official_order:
            self._order_source_lbl.setText(tr("skill_order_official_note", self.lang, phase=phase.name))
        else:
            self._order_source_lbl.setText(tr("skill_order_fallback_note", self.lang))

        done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)

        for st in phase.steps:
            row_frame = QFrame()
            row_frame.setObjectName("stepRow")
            row_layout = QHBoxLayout(row_frame)
            row_layout.setContentsMargins(8, 5, 8, 5)
            row_layout.setSpacing(7)

            cb = QCheckBox("")
            cb.setChecked(st.step in done_set)
            cb.setFixedWidth(22)
            cb.toggled.connect(lambda checked, s_num=st.step: self._on_toggle_step(s_num, checked))
            row_layout.addWidget(cb)

            lvl_lbl = QLabel(st.level_label(self.lang))
            lvl_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lvl_lbl.setFixedWidth(60)
            row_layout.addWidget(lvl_lbl)

            title_lbl = QLabel(st.action_title(self.lang))
            title_lbl.setWordWrap(True)
            row_layout.addWidget(title_lbl, 1)

            cl_lbl = QLabel(cluster_label(st.cluster, self.lang))
            cl_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row_layout.addWidget(cl_lbl)

            list_layout.addWidget(row_frame)
            self._step_rows[st.step] = {
                "step": st,
                "frame": row_frame,
                "cb": cb,
                "lvl": lvl_lbl,
                "title": title_lbl,
                "cluster": cl_lbl,
            }

        list_layout.addStretch(1)
        if self._steps_scroll is not None:
            self._steps_scroll.setWidget(container)
            self._steps_scroll.verticalScrollBar().setValue(0)
        self._refresh_step_visuals(scroll_to_next=False)

    def _find_next_step(self, phase: SkillPhase, done_set: set[int]) -> SkillStep | None:
        for st in phase.steps:
            if st.step not in done_set:
                return st
        return None

    def _refresh_step_visuals(self, scroll_to_next: bool = False) -> None:
        phase = self.active_phase
        if phase is None or self._build is None:
            return

        done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)
        nxt = self._find_next_step(phase, done_set)
        nxt_num = nxt.step if nxt is not None else -1

        # Update Hero Card
        if nxt is None:
            self._hero_card.setObjectName("okCard")
            self._hero_kicker.setText(tr("skill_all_done_title", self.lang).upper())
            self._hero_kicker.setStyleSheet(
                "font-size: 10.5px; font-weight: 800; color: #5fe39d; letter-spacing: 0.6px;"
            )
            self._hero_pill.setObjectName("pillGreen")
            self._hero_pill.setText(f"{len(phase.steps)}/{len(phase.steps)}")
            self._hero_cluster.setText(phase.name)
            self._hero_action_lbl.setText(tr("skill_all_done_title", self.lang))
            self._hero_note_lbl.setText(tr("skill_all_done_body", self.lang, total=len(phase.steps)))
            self._hero_note_lbl.show()
            self._hero_dlc_lbl.hide()
            self._btn_done_next.setEnabled(False)
        else:
            self._hero_card.setObjectName("accentCard")
            self._hero_kicker.setText(tr("skill_next_point_hdr", self.lang))
            self._hero_kicker.setStyleSheet(
                "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
            )
            self._hero_pill.setObjectName("pillGold")
            self._hero_pill.setText(
                f"{nxt.level_label(self.lang)} • {tr('skill_step_num', self.lang, n=nxt.step)}"
            )
            kind_key = f"skill_kind_{nxt.action}"
            kind_lbl = tr(kind_key, self.lang)
            self._hero_cluster.setText(f"{cluster_label(nxt.cluster, self.lang)} • {kind_lbl}")
            self._hero_action_lbl.setText(nxt.action_title(self.lang))

            note = lookup_skill_note(nxt.skill, None, lang=self.lang)
            if note:
                self._hero_note_lbl.setText(note)
                self._hero_note_lbl.show()
            else:
                self._hero_note_lbl.hide()

            sk_adv = lookup_dlc_skill(nxt.skill, self.dlc_config, lang=self.lang)
            if sk_adv is not None and not sk_adv.is_owned:
                self._hero_dlc_lbl.setText(
                    f"<b>{_esc_html(tr('no_dlc_alert', self.lang))}:</b> {_esc_html(sk_adv.alternative)}"
                )
                self._hero_dlc_lbl.show()
            else:
                self._hero_dlc_lbl.hide()
            self._btn_done_next.setEnabled(True)

        # Re-polish dynamic objectName changes on Hero Card / Pill
        for widget in (self._hero_card, self._hero_pill):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

        self._btn_undo.setEnabled(bool(done_set))

        # Update Jump-to-Level spinbox hint
        if nxt is not None and nxt.step <= 59:
            self._jump_spin.blockSignals(True)
            self._jump_spin.setValue(min(60, nxt.step + 1))
            self._jump_spin.blockSignals(False)

        # Style each row cleanly in-place
        for s_num, row in self._step_rows.items():
            st: SkillStep = row["step"]
            frame: QFrame = row["frame"]
            cb: QCheckBox = row["cb"]
            lvl: QLabel = row["lvl"]
            title: QLabel = row["title"]
            cl: QLabel = row["cluster"]

            is_done = s_num in done_set
            is_next = s_num == nxt_num

            cb.blockSignals(True)
            cb.setChecked(is_done)
            cb.blockSignals(False)

            if is_next:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #271f14; border: 1px solid #cfa254; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #5c3e14; color: #fff6e5; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10.5px; font-weight: 700;"
                )
                title.setStyleSheet("border: none; color: #fff6e5; font-size: 12px; font-weight: 700;")
                cl.setStyleSheet("border: none; color: #ecc77d; font-size: 10.5px; font-weight: 600;")
            elif is_done:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #131c16; border: 1px solid #1f3d2b; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #162b1f; color: #5fe39d; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                title.setStyleSheet(
                    "border: none; color: #7c8c82; font-size: 11.5px; text-decoration: line-through;"
                )
                cl.setStyleSheet("border: none; color: #5f6e64; font-size: 10px;")
            else:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #181512; border: 1px solid #28221d; border-radius: 6px; }"
                )
                lvl.setStyleSheet(
                    "background-color: #221d18; color: #c9aa71; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                if st.action == "upgrade":
                    title_color = "#7cc4f5"
                elif st.action == "key_passive":
                    title_color = "#ecc77d"
                elif st.action == "passive":
                    title_color = "#cfc5b8"
                else:
                    title_color = "#f0eae1"
                title.setStyleSheet(f"border: none; color: {title_color}; font-size: 11.5px; font-weight: 600;")
                cl.setStyleSheet("border: none; color: #8c8276; font-size: 10px;")

        if scroll_to_next and nxt_num in self._step_rows and self._steps_scroll is not None:
            self._steps_scroll.ensureWidgetVisible(self._step_rows[nxt_num]["frame"], 0, 70)

        self._refresh_combo_card()
        self._refresh_mini_panel()
        self._update_progress_bar()

    def _compute_unlocked_skill_state(
        self,
    ) -> tuple[set[str], dict[str, set[str]], tuple[str, str] | None, int | None, bool]:
        """Inspect user's checked progress to extract currently unlocked active skills, upgrades & next unlock."""
        if self._build is None or self._build.skills is None:
            return set(), {}, None, None, False

        phase = self.active_phase
        unlocked_actives: set[str] = set()
        unlocked_upgrades: dict[str, set[str]] = {}
        next_unlock: tuple[str, str] | None = None
        current_level: int | None = None
        has_any_progress = False

        if phase is not None:
            done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)
            if done_set:
                has_any_progress = True
                current_level = min(60, max(done_set) + 1)
                for st in phase.steps:
                    if st.step in done_set:
                        if st.action == "active":
                            unlocked_actives.add(st.skill)
                        elif st.action == "upgrade":
                            unlocked_actives.add(st.skill)
                            if st.upgrade_name:
                                unlocked_upgrades.setdefault(st.skill, set()).add(st.upgrade_name)
                for st in phase.steps:
                    if st.step not in done_set and st.action == "active" and st.skill not in unlocked_actives:
                        next_unlock = (st.skill, st.level_label(self.lang))
                        break

        if not has_any_progress:
            checked_summary = self.progress.get_checked_skills(self._build.id)
            if checked_summary:
                bar_low = {s.lower() for s in self._build.skills.skill_bar}
                active_alloc_low = {a.name.lower() for a in self._build.skills.allocations if a.kind == "active"}
                for nm in checked_summary:
                    if nm.lower() in bar_low or nm.lower() in active_alloc_low:
                        unlocked_actives.add(nm)
                if unlocked_actives:
                    has_any_progress = True

        return unlocked_actives, unlocked_upgrades, next_unlock, current_level, has_any_progress

    def _on_toggle_combo_mode(self) -> None:
        self._combo_show_full = not self._combo_show_full
        self._refresh_combo_card()

    def _refresh_combo_card(self) -> None:
        if self._build is None or self._build.skills is None:
            self._combo_card.hide()
            self._last_combo = None
            return

        unlocked_actives, unlocked_upgrades, next_unlock, current_level, has_progress = (
            self._compute_unlocked_skill_state()
        )
        bar_low = {s.lower() for s in self._build.skills.skill_bar[:6]}
        unlocked_low = {s.lower() for s in unlocked_actives}
        can_filter_partial = bool(unlocked_actives) and (not bar_low or not bar_low.issubset(unlocked_low))

        # Update Action Bar slot highlights when partially leveling
        for sk_name, slot_box in self._bar_slot_widgets:
            if can_filter_partial:
                if sk_name.lower() in unlocked_low:
                    slot_box.setStyleSheet(
                        "background-color: #162820; border: 1px solid #4ca87a; border-radius: 5px; padding: 3px 4px;"
                    )
                else:
                    slot_box.setStyleSheet(
                        "background-color: #181512; border: 1px dashed #332c25; border-radius: 5px; padding: 3px 4px; color: #756c63;"
                    )
            else:
                slot_box.setStyleSheet(
                    "background-color: #211d19; border: 1px solid #3c342c; border-radius: 5px; padding: 3px 4px;"
                )

        use_current = bool(unlocked_actives) and not self._combo_show_full
        rec = recommend_skill_combo(
            self._build,
            unlocked_skills=unlocked_actives if use_current else None,
            unlocked_upgrades=unlocked_upgrades if use_current else None,
            next_unlock_hint=next_unlock if use_current else None,
            current_level=current_level if use_current else None,
            lang=self.lang,
        )
        self._last_combo = rec
        if rec is None or not rec.combo_steps:
            self._combo_card.hide()
            return

        self._combo_card.show()
        if rec.is_partial:
            self._combo_kicker.setText(tr("combo_hdr_current", self.lang))
            self._combo_pill.setText(
                tr("combo_badge_unlocked", self.lang, n=rec.unlocked_count, total=rec.total_bar_count)
            )
        else:
            self._combo_kicker.setText(tr("combo_hdr_full", self.lang))
            self._combo_pill.setText(tr("combo_badge_full", self.lang, n=len(rec.current_skills)))

        if can_filter_partial:
            self._btn_combo_mode.setText(
                tr("combo_btn_show_current", self.lang)
                if self._combo_show_full
                else tr("combo_btn_show_full", self.lang)
            )
            self._btn_combo_mode.show()
        else:
            self._btn_combo_mode.hide()

        # Render visual arrow chain
        chips: list[str] = []
        for st in rec.combo_steps:
            kb = (
                f"<span style='color:#cfa254; font-weight:700;'>[{_esc_html(st.keybind)}]</span> "
                if st.keybind
                else ""
            )
            tag_html = (
                f" <span style='color:#7bdcb5; font-size:10px;'>({_esc_html(st.tag)})</span>"
                if st.tag
                else ""
            )
            chips.append(f"{kb}<b style='color:#fff6e5;'>{_esc_html(st.skill)}</b>{tag_html}")
        self._combo_chain_lbl.setText(
            " <span style='color:#cfa254; font-weight:800;'>➜</span> ".join(chips)
        )

        if rec.synergy_tip:
            self._combo_tip_lbl.setText(rec.synergy_tip)
            self._combo_tip_lbl.show()
        else:
            self._combo_tip_lbl.hide()

        meta_bits: list[str] = []
        if rec.boss_burst:
            b_str = ", ".join(
                f"[{_esc_html(s.keybind)}] {_esc_html(s.skill)}" if s.keybind else _esc_html(s.skill)
                for s in rec.boss_burst
            )
            meta_bits.append(f"<b style='color:#ecc77d;'>{_esc_html(tr('combo_boss_lbl', self.lang))}</b> {b_str}")
        if rec.reactive_skills:
            m_str = ", ".join(
                f"[{_esc_html(s.keybind)}] {_esc_html(s.skill)}" if s.keybind else _esc_html(s.skill)
                for s in rec.reactive_skills
            )
            meta_bits.append(
                f"<b style='color:#8ec5e8;'>{_esc_html(tr('combo_reactive_lbl', self.lang))}</b> {m_str}"
            )
        meta_lines: list[str] = []
        if meta_bits:
            meta_lines.append(" &nbsp;•&nbsp; ".join(meta_bits))
        if rec.next_unlock_text:
            meta_lines.append(f"<span style='color:#cfa254;'>★ {_esc_html(rec.next_unlock_text)}</span>")
        elif not has_progress:
            meta_lines.append(
                f"<span style='color:#7f968a;'>{_esc_html(tr('combo_check_hint', self.lang))}</span>"
            )
        if rec.guide_tips:
            meta_lines.append(
                f"<b style='color:#9dd6b8;'>{_esc_html(tr('combo_guide_lbl', self.lang))}</b> {_esc_html(rec.guide_tips[0])}"
            )

        if meta_lines:
            self._combo_meta_lbl.setText("<br>".join(meta_lines))
            self._combo_meta_lbl.show()
        else:
            self._combo_meta_lbl.hide()
        self._refresh_mini_panel()

    # ------------------------------------------------------------------
    # Mini Combat Bar Mode & Window Layout Persistence
    # ------------------------------------------------------------------
    def _refresh_mini_panel(self) -> None:
        phase = self.active_phase
        if self._build is None or phase is None:
            self._mini_lvl_pill.setText("—")
            self._mini_next_lbl.setText(
                "Aktif build yeteneği yok." if self.lang == "tr" else "No active skill steps."
            )
            self._btn_mini_done.setEnabled(False)
            self._btn_mini_undo.setEnabled(False)
            self._mini_combo_lbl.hide()
            return

        done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)
        nxt = self._find_next_step(phase, done_set)
        if nxt is None:
            self._mini_lvl_pill.setObjectName("pillGreen")
            self._mini_lvl_pill.setText(f"{len(phase.steps)}/{len(phase.steps)}")
            self._mini_next_lbl.setText(tr("skill_all_done_title", self.lang))
            self._btn_mini_done.setEnabled(False)
        else:
            self._mini_lvl_pill.setObjectName("pillGold")
            self._mini_lvl_pill.setText(nxt.level_label(self.lang))
            self._mini_next_lbl.setText(nxt.action_title(self.lang))
            self._btn_mini_done.setEnabled(True)
        self._mini_lvl_pill.style().unpolish(self._mini_lvl_pill)
        self._mini_lvl_pill.style().polish(self._mini_lvl_pill)
        self._btn_mini_undo.setEnabled(bool(done_set))

        if self._last_combo is not None and self._last_combo.combo_steps:
            kicker = "KOMBO:" if self.lang == "tr" else "COMBO:"
            chain = self._combo_chain_lbl.text()
            self._mini_combo_lbl.setText(
                f"<b style='color:#5fe39d; font-size:10px;'>{kicker}</b> {chain}"
            )
            self._mini_combo_lbl.show()
        else:
            self._mini_combo_lbl.hide()

    def _apply_mini_visibility(self) -> None:
        has_skills = bool(
            self._build is not None
            and self._build.skills is not None
            and (
                self._build.skills.skill_bar
                or self._build.skills.allocations
                or self._build.skills.leveling_order
                or self._build.skills.phases
            )
        )
        if self._mini_mode:
            self._sub_lbl.hide()
            self._top_box.hide()
            self._empty_card.hide()
            self._tabs.hide()
            self._footer_lbl.hide()
            self._btn_reset.hide()
            self._mini_panel.show()
            self._refresh_mini_panel()
        else:
            self._mini_panel.hide()
            self._sub_lbl.show()
            self._top_box.show()
            self._footer_lbl.show()
            self._btn_reset.show()
            self._tabs.setVisible(has_skills)
            self._empty_card.setVisible(self._build is not None and not has_skills)

    def set_mini_mode(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._mini_mode:
            self._apply_mini_visibility()
            return
        if enabled:
            if self.height() > 260:
                self._expanded_size = (max(440, self.width()), max(520, self.height()))
            self._mini_mode = True
            self._btn_mini.setText(tr("btn_expand_mode", self.lang))
            self._apply_mini_visibility()
            self.setMinimumHeight(140)
            mini_w = max(440, min(self._expanded_size[0], 560))
            self.resize(mini_w, 192)
        else:
            self._mini_mode = False
            self._btn_mini.setText(tr("btn_mini_mode", self.lang))
            self._apply_mini_visibility()
            self.resize(self._expanded_size[0], self._expanded_size[1])
        self._schedule_layout_save(immediate=True)

    @property
    def is_mini_mode(self) -> bool:
        return self._mini_mode

    def _on_opacity_changed(self, value: int) -> None:
        self.setWindowOpacity(value / 100.0)
        self._schedule_layout_save()

    def export_layout(self) -> dict[str, int]:
        w, h = self._expanded_size if self._mini_mode else (self.width(), self.height())
        return {
            "x": int(self.x()),
            "y": int(self.y()),
            "w": max(420, int(w)),
            "h": max(480, int(h)),
            "opacity": int(self._opacity.value()),
            "mini": 1 if self._mini_mode else 0,
        }

    def apply_saved_layout(self, layout: dict[str, int] | None) -> None:
        if not isinstance(layout, dict) or not layout:
            return
        self._applying_layout = True
        try:
            w = max(420, min(1400, int(layout.get("w", 524))))
            h = max(480, min(1400, int(layout.get("h", 860))))
            self._expanded_size = (w, h)
            op = max(55, min(100, int(layout.get("opacity", 95))))
            self._opacity.setValue(op)
            self.setWindowOpacity(op / 100.0)
            mini = bool(layout.get("mini", 0))
            if mini:
                self._mini_mode = True
                self._btn_mini.setText(tr("btn_expand_mode", self.lang))
                self._apply_mini_visibility()
                self.resize(max(440, min(w, 560)), 192)
            else:
                self._mini_mode = False
                self._btn_mini.setText(tr("btn_mini_mode", self.lang))
                self._apply_mini_visibility()
                self.resize(w, h)
            if "x" in layout and "y" in layout:
                x, y = int(layout["x"]), int(layout["y"])
                screens = QGuiApplication.screens()
                if screens:
                    on_any = any(
                        s.availableGeometry().contains(x + 40, y + 40) for s in screens
                    )
                    if not on_any:
                        g = screens[0].availableGeometry()
                        x = max(g.x() + 12, min(x, g.x() + g.width() - self.width() - 12))
                        y = max(g.y() + 12, min(y, g.y() + g.height() - self.height() - 12))
                self.move(x, y)
        finally:
            self._applying_layout = False

    def _schedule_layout_save(self, immediate: bool = False) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        if immediate:
            self._layout_timer.stop()
            self._emit_layout_saved()
        else:
            self._layout_timer.start()

    def _emit_layout_saved(self) -> None:
        if self._applying_layout or self._on_layout_changed is None:
            return
        self._on_layout_changed(self.export_layout())

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if self.isVisible():
            self._schedule_layout_save()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if not self._mini_mode and not self._applying_layout and self.height() > 260:
            self._expanded_size = (self.width(), self.height())
        if self.isVisible():
            self._schedule_layout_save()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._schedule_layout_save(immediate=True)
        super().hideEvent(event)

    def _rebuild_summary_tab(self) -> None:
        container = QWidget()
        summary_layout = QVBoxLayout(container)
        summary_layout.setContentsMargins(2, 2, 6, 8)
        summary_layout.setSpacing(7)

        if self._build is None or self._build.skills is None:
            self._summary_scroll.setWidget(container)
            return
        skills = self._build.skills
        checked_set = self.progress.get_checked_skills(self._build.id)
        by_cluster: dict[str, list[Any]] = {}
        for alloc in skills.allocations:
            by_cluster.setdefault(alloc.cluster or "Core", []).append(alloc)

        def _cluster_sort_key(c: str) -> tuple[int, str]:
            try:
                return (_CLUSTER_ORDER.index(c), c)
            except ValueError:
                return (99, c)

        kind_tr = {"passive": "PASİF", "key_passive": "ANA PASİF", "upgrade": "GELİŞTİRME"}
        kind_en = {"passive": "PASSIVE", "key_passive": "KEY PASSIVE", "upgrade": "UPGRADE"}
        kmap = kind_tr if self.lang == "tr" else kind_en

        for cluster in sorted(by_cluster.keys(), key=_cluster_sort_key):
            cl_hdr = QLabel(f"  {cluster_label(cluster, self.lang).upper()}")
            cl_hdr.setStyleSheet("color: #cfa254; font-weight: 700; font-size: 11px; margin-top: 4px;")
            summary_layout.addWidget(cl_hdr)

            for alloc in by_cluster[cluster]:
                card = QFrame()
                card.setObjectName("card")
                vl = QVBoxLayout(card)
                vl.setContentsMargins(10, 7, 10, 7)
                vl.setSpacing(3)

                pts_str = f"{alloc.points}/{alloc.max_points}" if alloc.max_points else f"{alloc.points}"
                kind_tag = f" [{kmap[alloc.kind]}]" if alloc.kind in kmap else ""
                cb = QCheckBox(_esc_qt(f"{alloc.name}  ({pts_str}){kind_tag}"))
                cb.setChecked(alloc.name in checked_set)
                cb.toggled.connect(lambda state, n=alloc.name: self._on_toggle_skill(n, state))
                vl.addWidget(cb)
                self._checkboxes.append((alloc.name, cb))

                if alloc.upgrades:
                    up_lbl = QLabel("  + " + " • ".join(alloc.upgrades))
                    up_lbl.setWordWrap(True)
                    up_lbl.setStyleSheet("color: #7cc4f5; font-size: 11px;")
                    vl.addWidget(up_lbl)

                note = lookup_skill_note(alloc.name, alloc.note, lang=self.lang)
                if note:
                    nl = QLabel(f"  {note}")
                    nl.setWordWrap(True)
                    nl.setStyleSheet("color: #b4a99b; font-size: 11px;")
                    vl.addWidget(nl)

                sk_adv = lookup_dlc_skill(alloc.name, self.dlc_config, lang=self.lang)
                if sk_adv is not None and not sk_adv.is_owned:
                    swap_lbl = QLabel(
                        f"  <b>[{_esc_html(tr('no_dlc_alert', self.lang))}]:</b> {_esc_html(sk_adv.alternative)}"
                    )
                    swap_lbl.setWordWrap(True)
                    swap_lbl.setStyleSheet(
                        "background-color: #3a2612; color: #fde3a7; font-size: 11px; padding: 4px; border-radius: 3px;"
                    )
                    vl.addWidget(swap_lbl)

                summary_layout.addWidget(card)

        summary_layout.addStretch(1)
        self._summary_scroll.setWidget(container)

    def _rebuild_activity_tab(self) -> None:
        raw_build_trees = list(self._build.activity_trees) if self._build is not None else []
        blessing_trees = (
            build_season_blessing_trees(self._build, lang=self.lang) if self._build is not None else []
        )
        seasonal_trees = [t for t in raw_build_trees if t.category == "seasonal"]
        other_trees = [t for t in raw_build_trees if t.category != "seasonal"]
        self._activity_trees = seasonal_trees + blessing_trees + other_trees
        if self._active_tree_idx >= len(self._activity_trees):
            self._active_tree_idx = 0

        self._act_combo.blockSignals(True)
        self._act_combo.clear()
        pts_word = "puan" if self.lang == "tr" else "pts"
        ashes_word = tr("blessings_ashes_unit", self.lang)
        for at in self._activity_trees:
            if at.category == "seasonal":
                prefix = "★ "
                tag = " — Sezonluk" if self.lang == "tr" else " — Seasonal"
                unit = pts_word
            elif at.category == "blessings":
                prefix = "✦ "
                tag = ""
                unit = ashes_word
            elif at.category == "tactics":
                prefix = "◆ "
                tag = ""
                unit = pts_word
            else:
                prefix = "• "
                tag = ""
                unit = pts_word
            self._act_combo.addItem(f"{prefix}{at.name} ({at.total_points} {unit}{tag})")
        if self._activity_trees:
            self._act_combo.setCurrentIndex(self._active_tree_idx)
        self._act_combo.blockSignals(False)

        if not self._activity_trees:
            self._act_combo.setEnabled(False)
            self._act_empty_card.show()
            self._act_hero_card.hide()
            self._act_tip_lbl.hide()
            self._act_scroll.setWidget(QWidget())
            self._activity_rows.clear()
            return

        self._act_combo.setEnabled(True)
        self._act_empty_card.hide()
        self._rebuild_active_activity_rows()

    def _on_select_activity_tree(self, idx: int) -> None:
        if 0 <= idx < len(self._activity_trees) and idx != self._active_tree_idx:
            self._active_tree_idx = idx
            self._rebuild_active_activity_rows()
            self._update_progress_bar()

    def _rebuild_active_activity_rows(self) -> None:
        self._activity_rows.clear()
        container = QWidget()
        list_l = QVBoxLayout(container)
        list_l.setContentsMargins(0, 2, 4, 6)
        list_l.setSpacing(5)

        tree = self.active_activity_tree
        if tree is None or self._build is None:
            self._act_hero_card.hide()
            self._act_scroll.setWidget(container)
            return

        self._act_hero_card.show()
        done_set = self.progress.get_activity_nodes_done(self._build.id, tree.id)

        for nd in tree.nodes:
            row_frame = QFrame()
            row_frame.setObjectName("stepRow")
            outer = QHBoxLayout(row_frame)
            outer.setContentsMargins(8, 6, 8, 6)
            outer.setSpacing(7)

            cb = QCheckBox("")
            cb.setChecked(nd.name in done_set)
            cb.setFixedWidth(22)
            cb.toggled.connect(lambda checked, n=nd.name: self._on_toggle_activity_node(n, checked))
            outer.addWidget(cb, alignment=Qt.AlignmentFlag.AlignTop)

            ord_lbl = QLabel(f"#{nd.order}")
            ord_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ord_lbl.setFixedWidth(36)
            outer.addWidget(ord_lbl, alignment=Qt.AlignmentFlag.AlignTop)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(2)
            pts_tag = f"  ({nd.points}/{nd.max_points})" if nd.max_points > 1 else f"  ({nd.points})"
            title_lbl = QLabel(f"{nd.name}{pts_tag}")
            title_lbl.setWordWrap(True)
            text_col.addWidget(title_lbl)

            desc_lbl: QLabel | None = None
            if nd.description:
                desc_lbl = QLabel(nd.description)
                desc_lbl.setWordWrap(True)
                text_col.addWidget(desc_lbl)
            outer.addLayout(text_col, 1)

            list_l.addWidget(row_frame)
            self._activity_rows[nd.name] = {
                "node": nd,
                "frame": row_frame,
                "cb": cb,
                "ord": ord_lbl,
                "title": title_lbl,
                "desc": desc_lbl,
            }

        list_l.addStretch(1)
        self._act_scroll.setWidget(container)
        self._act_scroll.verticalScrollBar().setValue(0)
        self._refresh_activity_visuals(scroll_to_next=False)

    def _find_next_activity_node(self, tree: ActivityTreeSpec, done_set: set[str]) -> ActivityNodeAlloc | None:
        for nd in tree.nodes:
            if nd.name not in done_set:
                return nd
        return None

    def _refresh_activity_visuals(self, scroll_to_next: bool = False) -> None:
        tree = self.active_activity_tree
        if tree is None or self._build is None:
            return

        done_set = self.progress.get_activity_nodes_done(self._build.id, tree.id)
        nxt = self._find_next_activity_node(tree, done_set)
        nxt_name = nxt.name if nxt is not None else ""
        cat_lbl = tr(f"activity_cat_{tree.category}", self.lang)
        is_blessings = tree.category == "blessings"
        pts_word = (
            tr("blessings_ashes_unit", self.lang)
            if is_blessings
            else ("Puan" if self.lang == "tr" else "pts")
        )

        if is_blessings:
            tip = get_season_blessings_profiles(self.lang)["endgame"].respec_tip
            if tip:
                self._act_tip_lbl.setText(tip)
                self._act_tip_lbl.show()
            else:
                self._act_tip_lbl.hide()
        else:
            self._act_tip_lbl.hide()

        if nxt is None:
            self._act_hero_card.setObjectName("okCard")
            self._act_hero_kicker.setText(tr("activity_all_done_title", self.lang).upper())
            self._act_hero_kicker.setStyleSheet(
                "font-size: 10.5px; font-weight: 800; color: #5fe39d; letter-spacing: 0.6px;"
            )
            self._act_hero_pill.setObjectName("pillGreen")
            self._act_hero_pill.setText(f"{len(tree.nodes)}/{len(tree.nodes)}")
            self._act_hero_cat.setText(cat_lbl)
            self._act_hero_title.setText(tr("activity_all_done_title", self.lang))
            self._act_hero_desc.setText(
                tr("activity_all_done_body", self.lang, total=len(tree.nodes), pts=tree.total_points, tree=tree.name)
            )
            self._act_hero_desc.show()
            self._btn_act_done.setEnabled(False)
        else:
            self._act_hero_card.setObjectName("accentCard")
            self._act_hero_kicker.setText(
                tr("activity_next_blessing_hdr" if is_blessings else "activity_next_node_hdr", self.lang)
            )
            self._act_hero_kicker.setStyleSheet(
                "font-size: 10px; font-weight: 800; color: #cfa254; letter-spacing: 0.6px;"
            )
            self._act_hero_pill.setObjectName("pillGold")
            step_lbl = tr("skill_step_num", self.lang, n=nxt.order)
            self._act_hero_pill.setText(f"{step_lbl} • {nxt.points}/{nxt.max_points} {pts_word}")
            self._act_hero_cat.setText(cat_lbl)
            pts_tag = f"  ({nxt.points}/{nxt.max_points})" if nxt.max_points > 1 else ""
            self._act_hero_title.setText(f"{nxt.name}{pts_tag}")
            if nxt.description:
                self._act_hero_desc.setText(nxt.description)
                self._act_hero_desc.show()
            else:
                self._act_hero_desc.hide()
            self._btn_act_done.setEnabled(True)

        for w in (self._act_hero_card, self._act_hero_pill):
            w.style().unpolish(w)
            w.style().polish(w)

        self._btn_act_undo.setEnabled(bool(done_set))

        for n_name, row in self._activity_rows.items():
            frame: QFrame = row["frame"]
            cb: QCheckBox = row["cb"]
            ord_lbl: QLabel = row["ord"]
            title: QLabel = row["title"]
            desc: QLabel | None = row["desc"]

            is_done = n_name in done_set
            is_next = n_name == nxt_name

            cb.blockSignals(True)
            cb.setChecked(is_done)
            cb.blockSignals(False)

            if is_next:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #271f14; border: 1px solid #cfa254; border-radius: 6px; }"
                )
                ord_lbl.setStyleSheet(
                    "background-color: #5c3e14; color: #fff6e5; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10.5px; font-weight: 700;"
                )
                title.setStyleSheet("border: none; color: #fff6e5; font-size: 12px; font-weight: 700;")
                if desc is not None:
                    desc.setStyleSheet("border: none; color: #d4cabd; font-size: 10.5px;")
            elif is_done:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #131c16; border: 1px solid #1f3d2b; border-radius: 6px; }"
                )
                ord_lbl.setStyleSheet(
                    "background-color: #162b1f; color: #5fe39d; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                title.setStyleSheet(
                    "border: none; color: #7c8c82; font-size: 11.5px; text-decoration: line-through;"
                )
                if desc is not None:
                    desc.setStyleSheet("border: none; color: #5f6e64; font-size: 10px;")
            else:
                frame.setStyleSheet(
                    "QFrame#stepRow { background-color: #181512; border: 1px solid #28221d; border-radius: 6px; }"
                )
                ord_lbl.setStyleSheet(
                    "background-color: #221d18; color: #c9aa71; border: none; border-radius: 4px; "
                    "padding: 2px 4px; font-size: 10px; font-weight: 600;"
                )
                title.setStyleSheet("border: none; color: #f0eae1; font-size: 11.5px; font-weight: 600;")
                if desc is not None:
                    desc.setStyleSheet("border: none; color: #9c9286; font-size: 10.5px;")

        if scroll_to_next and nxt_name in self._activity_rows:
            self._act_scroll.ensureWidgetVisible(self._activity_rows[nxt_name]["frame"], 0, 70)

        self._update_progress_bar()

    def _on_toggle_activity_node(self, node_name: str, checked: bool) -> None:
        tree = self.active_activity_tree
        if self._build is None or tree is None:
            return
        self.progress.set_activity_node_done(self._build.id, tree.id, node_name, checked)
        self._refresh_activity_visuals(scroll_to_next=False)

    def _on_mark_next_activity_done(self) -> None:
        tree = self.active_activity_tree
        if self._build is None or tree is None:
            return
        done_set = self.progress.get_activity_nodes_done(self._build.id, tree.id)
        nxt = self._find_next_activity_node(tree, done_set)
        if nxt is None:
            return
        self.progress.set_activity_node_done(self._build.id, tree.id, nxt.name, True)
        self._refresh_activity_visuals(scroll_to_next=True)

    def _on_undo_last_activity(self) -> None:
        tree = self.active_activity_tree
        if self._build is None or tree is None:
            return
        done_set = self.progress.get_activity_nodes_done(self._build.id, tree.id)
        for nd in reversed(tree.nodes):
            if nd.name in done_set:
                self.progress.set_activity_node_done(self._build.id, tree.id, nd.name, False)
                self._refresh_activity_visuals(scroll_to_next=True)
                return

    # ------------------------------------------------------------------
    # War Plan Strict-Order Sequence Tracker (Tab 2)
    # ------------------------------------------------------------------
    def _refresh_warplan_sequence_card(self, lock_warning: bool = False) -> None:
        self._clear_layout(self._wp_steps_row)
        self._wp_buttons.clear()
        seq = self.progress.get_war_plan_sequence()
        done_n = sum(1 for s in seq if s.get("done"))
        first_undone = next((i for i, s in enumerate(seq) if not s.get("done")), len(seq))

        self._wp_kicker.setText(tr("warplan_seq_hdr", self.lang))
        self._wp_pill.setText(f"{done_n}/{len(seq)}")
        self._wp_pill.setObjectName("pillGreen" if done_n >= len(seq) else "pillGold")
        self._wp_pill.style().unpolish(self._wp_pill)
        self._wp_pill.style().polish(self._wp_pill)

        short_map = {
            "Nightmare Dungeon": "NMD",
            "Tree of Whispers": "Whispers",
        }
        for idx, step in enumerate(seq):
            act = str(step.get("activity") or f"#{idx + 1}")
            is_done = bool(step.get("done"))
            is_next = idx == first_undone
            disp = short_map.get(act, act)
            prefix = "✓ " if is_done else f"{idx + 1}. "
            btn = QPushButton(_esc_qt(f"{prefix}{disp}"))
            btn.setToolTip(f"#{idx + 1}: {act}")
            if is_done:
                btn.setStyleSheet(
                    "background-color: #162b1f; border: 1px solid #2b6b47; color: #7ef5b1; "
                    "border-radius: 5px; padding: 4px 4px; font-size: 10px; font-weight: 700;"
                )
            elif is_next:
                btn.setStyleSheet(
                    "background-color: #362815; border: 1px solid #cfa254; color: #fff4dd; "
                    "border-radius: 5px; padding: 4px 4px; font-size: 10px; font-weight: 700;"
                )
            else:
                btn.setStyleSheet(
                    "background-color: #171411; border: 1px dashed #332c25; color: #786f65; "
                    "border-radius: 5px; padding: 4px 4px; font-size: 10px;"
                )
            btn.clicked.connect(lambda _=False, i=idx, cur=is_done: self._on_click_warplan_step(i, not cur))
            self._wp_steps_row.addWidget(btn, 1)
            self._wp_buttons.append(btn)

        self._wp_note_lbl.setText(
            f"{tr('warplan_seq_warn', self.lang)}  •  {tr('warplan_tactics_respec_note', self.lang)}"
        )
        if lock_warning:
            self._wp_warn_lbl.setText("⚠ " + tr("warplan_seq_locked", self.lang))
            self._wp_warn_lbl.show()
        else:
            self._wp_warn_lbl.hide()

    def _on_click_warplan_step(self, index: int, target_done: bool) -> None:
        ok = self.progress.advance_war_plan_step(index, target_done)
        self._refresh_warplan_sequence_card(lock_warning=not ok)

    def _on_reset_warplan_seq(self) -> None:
        self.progress.reset_war_plan_sequence()
        self._refresh_warplan_sequence_card(lock_warning=False)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    def _on_toggle_step(self, step_num: int, checked: bool) -> None:
        if self._build is None:
            return
        self.progress.set_skill_step_done(
            self._build.id, step_num, checked, phase=self._active_phase_key()
        )
        self._refresh_step_visuals(scroll_to_next=False)

    def _on_mark_next_done(self) -> None:
        phase = self.active_phase
        if self._build is None or phase is None:
            return
        done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)
        nxt = self._find_next_step(phase, done_set)
        if nxt is None:
            return
        self.progress.set_skill_step_done(self._build.id, nxt.step, True, phase=phase.name)
        self._refresh_step_visuals(scroll_to_next=True)

    def _on_undo_last_step(self) -> None:
        phase = self.active_phase
        if self._build is None or phase is None:
            return
        done_set = self.progress.get_skill_steps_done(self._build.id, phase=phase.name)
        if not done_set:
            return
        last_done = max(done_set)
        self.progress.set_skill_step_done(self._build.id, last_done, False, phase=phase.name)
        self._refresh_step_visuals(scroll_to_next=True)

    def _on_jump_to_level(self) -> None:
        phase = self.active_phase
        if self._build is None or phase is None:
            return
        target_lvl = int(self._jump_spin.value())
        # Diablo IV grants 1st skill point at Lv 2 -> steps 1..(target_lvl - 2) done lands Hero on Sv {target_lvl}
        upto = max(0, min(len(phase.steps), target_lvl - 2))
        self.progress.set_skill_steps_upto(self._build.id, upto, phase=phase.name)
        self._refresh_step_visuals(scroll_to_next=True)

    def _on_toggle_skill(self, skill_name: str, checked: bool) -> None:
        if self._build is not None:
            self.progress.set_skill_checked(self._build.id, skill_name, checked)
            self._refresh_combo_card()
            self._update_progress_bar()

    def _reset_progress(self) -> None:
        if self._build is None:
            return
        tab = self._tabs.currentIndex()
        if tab == 0 and self.active_phase is not None:
            self.progress.reset_skill_steps(self._build.id, phase=self._active_phase_key())
            self._refresh_step_visuals(scroll_to_next=True)
        elif tab == 2 and self.active_activity_tree is not None:
            self.progress.reset_activity_tree(self._build.id, tree_id=self.active_activity_tree.id)
            self._refresh_activity_visuals(scroll_to_next=True)
        else:
            self.progress.reset_skills(self._build.id)
            for _name, cb in self._checkboxes:
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
            self._refresh_step_visuals(scroll_to_next=False)
            self._update_progress_bar()

    def _update_progress_bar(self) -> None:
        tab = self._tabs.currentIndex()
        if tab == 0 and self.active_phase is not None and self._build is not None:
            phase = self.active_phase
            total = len(phase.steps)
            done = len(self.progress.get_skill_steps_done(self._build.id, phase=phase.name))
            self._prog.setRange(0, max(1, total))
            self._prog.setValue(min(done, total))
            self._prog.setFormat(tr("skill_steps_progress", self.lang, done=done, total=total))
        elif tab == 2 and self.active_activity_tree is not None and self._build is not None:
            tree = self.active_activity_tree
            done_set = self.progress.get_activity_nodes_done(self._build.id, tree.id)
            total = len(tree.nodes)
            done = sum(1 for n in tree.nodes if n.name in done_set)
            pts_done = sum(n.points for n in tree.nodes if n.name in done_set)
            self._prog.setRange(0, max(1, total))
            self._prog.setValue(min(done, total))
            self._prog.setFormat(
                tr("activity_progress", self.lang, done=done, total=total, pts_done=pts_done, pts_total=tree.total_points)
            )
        else:
            total = len(self._checkboxes)
            done = sum(1 for _n, cb in self._checkboxes if cb.isChecked())
            self._prog.setRange(0, max(1, total))
            self._prog.setValue(done)
            self._prog.setFormat(tr("skills_progress", self.lang, done=done, total=total))
