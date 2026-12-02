from __future__ import annotations

import html
import os
import sys
import webbrowser
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from d4companion.builds import (
    BuildProfile,
    ImportResult,
    audit_character,
    check_torment_caps,
    estimate_stats_from_ledger,
    export_d4lf_yaml,
    export_filter_checklist,
    import_build,
    load_build_profile,
)
from d4companion.builds.cap_checker import RESIST_ELEMENTS
from d4companion.data import (
    DlcConfig,
    adapt_drop_source_for_dlc,
    analyze_build_dlc_gaps,
    get_system_dlc_guides,
    lookup_aspect_source,
    lookup_unique_source,
    resolve_socket_recommendations,
)
from d4companion.data.beginner_guides import BOSS_LADDER, GLOSSARY_ENTRIES, SETUP_CHECKLIST
from d4companion.i18n import slot_label, tr
from d4companion.live import fetch_world_event_status
from d4companion.overlay.theme import DESKTOP_THEME_QSS
from d4companion.state import GearLedger, ProgressStore, TownChecklist


class _ImportWorker(QThread):
    completed = Signal(object)

    def __init__(self, raw: str, builds_dir: Path, override_name: str | None) -> None:
        super().__init__()
        self._raw = raw
        self._builds_dir = builds_dir
        self._override_name = override_name

    def run(self) -> None:
        try:
            res = import_build(self._raw, builds_dir=self._builds_dir, override_name=self._override_name)
        except Exception as exc:
            res = ImportResult(success=False, error=str(exc))
        self.completed.emit(res)


def _scroll_page(widget: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


def _kpi_card(label: str, value: str, sub: str = "", value_color: str = "#f5ecde") -> QFrame:
    card = QFrame()
    card.setObjectName("kpiCard")
    vl = QVBoxLayout(card)
    vl.setContentsMargins(14, 12, 14, 12)
    vl.setSpacing(3)
    lbl = QLabel(label.upper())
    lbl.setStyleSheet("color: #8f857a; font-size: 10.5px; font-weight: 700; letter-spacing: 0.5px;")
    vl.addWidget(lbl)
    val = QLabel(value)
    val.setStyleSheet(f"color: {value_color}; font-size: 18px; font-weight: 700;")
    vl.addWidget(val)
    if sub:
        sl = QLabel(sub)
        sl.setWordWrap(True)
        sl.setStyleSheet("color: #9e9488; font-size: 11px;")
        vl.addWidget(sl)
    return card


def _render_build_preview(
    profile: BuildProfile,
    lang: str,
    dlc_config: DlcConfig | None = None,
    warnings: list[str] | None = None,
) -> str:
    eff_dlc = dlc_config or DlcConfig()
    esc = html.escape
    extras: list[str] = []
    if profile.skills and (profile.skills.skill_bar or profile.skills.allocations):
        extras.append(
            f"{len(profile.skills.allocations)} yetenek"
            if lang == "tr"
            else f"{len(profile.skills.allocations)} skills"
        )
    if profile.paragon and profile.paragon.boards:
        extras.append(
            f"{len(profile.paragon.boards)} Paragon tahtası"
            if lang == "tr"
            else f"{len(profile.paragon.boards)} Paragon boards"
        )
    if profile.mercenary and profile.mercenary.primary:
        extras.append(f"Mercenary: {profile.mercenary.primary}")
    if profile.talisman and (profile.talisman.seal or profile.talisman.charms):
        extras.append(f"Talisman ({len(profile.talisman.charms)})")
    extra_str = (" &bull; " + " &bull; ".join(extras)) if extras else ""

    slots_word = "slot" if lang == "tr" else "slots"
    parts: list[str] = [
        f"<div style='font-size:16px; font-weight:700; color:#f5ecde; margin-bottom:2px;'>{esc(profile.name)}</div>",
        f"<div style='color:#a89e92; font-size:11.5px; margin-bottom:8px;'>"
        f"{esc(profile.class_name)} &bull; {len(profile.slots)} {slots_word} &bull; Min IP {profile.min_item_power}{extra_str}</div>",
    ]
    if warnings:
        w_items = "".join(f"<li>{esc(w)}</li>" for w in warnings)
        hdr = f"Aktarım Notları ({len(warnings)}):" if lang == "tr" else f"Import Notes ({len(warnings)}):"
        parts.append(
            f"<div style='background:#2b1e10; border:1px solid #6e481a; padding:8px; color:#f5c26b; font-size:11px; margin-bottom:8px;'>"
            f"<b>{hdr}</b><ul style='margin:4px 0 0 16px;'>{w_items}</ul></div>"
        )

    th_slot = "Slot"
    th_target = "Hedef Unique / Aspect ve Kaynak" if lang == "tr" else "Target Unique / Aspect & Drop Source"
    th_aff = "Öncelikli Statlar ve Temper" if lang == "tr" else "Priority Affixes & Tempers"

    parts.append("<table width='100%' cellspacing='0' cellpadding='7' style='background:#161311;'>")
    parts.append(
        f"<tr style='background:#1d1916; color:#a89e92; font-size:11px;'>"
        f"<th align='left'>{th_slot}</th><th align='left'>{th_target}</th><th align='left'>{th_aff}</th></tr>"
    )
    for sname, rules in profile.slots.items():
        slbl = slot_label(sname, lang)
        targets: list[str] = []
        for u in rules.preferred_uniques:
            src = adapt_drop_source_for_dlc(lookup_unique_source(u.name, u.source), eff_dlc, lang=lang)
            targets.append(
                f"<div style='color:#ecc77d;'><b>&#9733; {esc(u.name)}</b>"
                f"<br><span style='color:#968c80; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        for a in rules.preferred_aspects:
            src = adapt_drop_source_for_dlc(lookup_aspect_source(a.name, a.source), eff_dlc, lang=lang)
            targets.append(
                f"<div style='color:#f0a868;'><b>&#9733; {esc(a.name)}</b>"
                f"<br><span style='color:#968c80; font-size:10.5px;'>{esc(src)}</span></div>"
            )
        if not targets:
            targets.append(
                "<span style='color:#72685e;'>Herhangi bir Legendary</span>"
                if lang == "tr"
                else "<span style='color:#72685e;'>Any Legendary</span>"
            )

        aff_bits = []
        for ap in rules.affixes[:5]:
            disp = ap.display_name or ap.key.replace("_", " ").title()
            col = "#5fe39d" if ap.priority == "core" else ("#b5e3c7" if ap.priority == "high" else "#c7bfb2")
            aff_bits.append(f"<span style='color:{col};'>{esc(disp)}</span>")
        aff_html = ", ".join(aff_bits) if aff_bits else "—"
        if rules.recommended_tempers:
            aff_html += f"<br><span style='color:#7cc4f5; font-size:10.5px;'>Temper: {esc(', '.join(rules.recommended_tempers))}</span>"
        if rules.recommended_gems:
            res_gems, _ = resolve_socket_recommendations(
                rules.recommended_gems, slot=sname, class_name=profile.class_name, owns_dlc=eff_dlc.vessel_of_hatred
            )
            aff_html += f"<br><span style='color:#a89e92; font-size:10.5px;'>Soket: {esc(', '.join(res_gems))}</span>"

        parts.append(
            f"<tr style='font-size:11.5px;'>"
            f"<td valign='top' style='color:#f5ecde; font-weight:700; border-top:1px solid #26211d;'>{esc(slbl)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{''.join(targets)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{aff_html}</td>"
            f"</tr>"
        )
    parts.append("</table>")
    return "".join(parts)


class ControlCenterDialog(QDialog):
    """Unified Sanctuary Obsidian Desktop Control Center (Left-Sidebar Workspace)."""

    def __init__(
        self,
        builds_dir: Path,
        active_build: BuildProfile | None,
        dlc_config: DlcConfig,
        progress: ProgressStore,
        ledger: GearLedger,
        town_checklist: TownChecklist,
        lang: str = "en",
        torment_tier: int = 1,
        engine_name: str = "winrt",
        diablo_only: bool = True,
        triage_enabled: bool = False,
        triage_sound: bool = True,
        debug_captures: bool = False,
        initial_page: int = 0,
        on_activate_build: Callable[[BuildProfile], None] | None = None,
        on_toggle_voh: Callable[[bool], None] | None = None,
        on_toggle_loh: Callable[[bool], None] | None = None,
        on_set_language: Callable[[str], None] | None = None,
        on_set_engine: Callable[[str], None] | None = None,
        on_toggle_diablo_only: Callable[[bool], None] | None = None,
        on_toggle_triage: Callable[[bool], None] | None = None,
        on_toggle_triage_sound: Callable[[bool], None] | None = None,
        on_toggle_debug: Callable[[bool], None] | None = None,
        on_reset_gear: Callable[[], None] | None = None,
        on_open_skills: Callable[[], None] | None = None,
        on_open_paragon: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.builds_dir = builds_dir
        self.active_build = active_build
        self.dlc_config = dlc_config
        self.progress = progress
        self.ledger = ledger
        self.town_checklist = town_checklist
        self.lang = lang
        self.torment_tier = torment_tier
        self.engine_name = engine_name
        self.diablo_only = diablo_only
        self.triage_enabled = triage_enabled
        self.triage_sound = triage_sound
        self.debug_captures = debug_captures

        self._cb_activate_build = on_activate_build
        self._cb_toggle_voh = on_toggle_voh
        self._cb_toggle_loh = on_toggle_loh
        self._cb_set_language = on_set_language
        self._cb_set_engine = on_set_engine
        self._cb_toggle_diablo_only = on_toggle_diablo_only
        self._cb_toggle_triage = on_toggle_triage
        self._cb_toggle_triage_sound = on_toggle_triage_sound
        self._cb_toggle_debug = on_toggle_debug
        self._cb_reset_gear = on_reset_gear
        self._cb_open_skills = on_open_skills
        self._cb_open_paragon = on_open_paragon

        self._entries: list[tuple[Path, BuildProfile]] = []
        self._selected_profile: BuildProfile | None = active_build
        self._last_warnings: dict[str, list[str]] = {}
        self._import_worker: _ImportWorker | None = None
        self._current_page = max(0, min(5, initial_page))

        self.setStyleSheet(DESKTOP_THEME_QSS)
        self.resize(1080, 710)
        self.setMinimumSize(900, 580)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)
        self._build_ui()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _build_ui(self) -> None:
        self._clear_layout(self._root)
        self.setWindowTitle(tr("cc_title", self.lang))

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # --- Left Navigation Sidebar ---
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        sb_l = QVBoxLayout(sidebar)
        sb_l.setContentsMargins(0, 16, 0, 14)
        sb_l.setSpacing(2)

        brand = QLabel("  D4 COMPANION")
        brand.setStyleSheet("color: #ecc77d; font-size: 14px; font-weight: 800; letter-spacing: 1px; padding: 0 14px;")
        sb_l.addWidget(brand)
        ver_sub = QLabel(
            "  Salt Okunur • Güvenli Koç" if self.lang == "tr" else "  Read-Only • ToS-Safe Coach"
        )
        ver_sub.setStyleSheet("color: #7c7267; font-size: 10.5px; padding: 0 14px 12px 14px;")
        sb_l.addWidget(ver_sub)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        nav_keys = [
            "nav_overview",
            "nav_builds",
            "nav_dlc",
            "nav_town_caps",
            "nav_guides",
            "nav_settings",
        ]
        self._nav_buttons: list[QPushButton] = []
        for idx, key in enumerate(nav_keys):
            btn = QPushButton(tr(key, self.lang).replace("&", "&&"))
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setChecked(idx == self._current_page)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self._nav_group.addButton(btn, idx)
            self._nav_buttons.append(btn)
            sb_l.addWidget(btn)

        sb_l.addStretch(1)

        # Quick-launch In-Game Panels inside Sidebar Footer
        panel_box = QVBoxLayout()
        panel_box.setContentsMargins(12, 8, 12, 0)
        panel_box.setSpacing(6)

        if self._cb_open_skills is not None:
            b_sk = QPushButton(tr("btn_open_skills", self.lang))
            b_sk.clicked.connect(self._cb_open_skills)
            panel_box.addWidget(b_sk)
        if self._cb_open_paragon is not None:
            b_pg = QPushButton(tr("btn_open_paragon", self.lang))
            b_pg.clicked.connect(self._cb_open_paragon)
            panel_box.addWidget(b_pg)

        ev = fetch_world_event_status(allow_network=False)
        ev_lbl = QLabel(ev.format_short(lang=self.lang))
        ev_lbl.setWordWrap(True)
        ev_lbl.setStyleSheet(
            "background: #171412; border: 1px solid #2b241e; border-radius: 6px; "
            "color: #cfa254; font-size: 10.5px; padding: 7px 8px;"
        )
        panel_box.addWidget(ev_lbl)
        sb_l.addLayout(panel_box)

        body.addWidget(sidebar)

        # --- Right Workspace (Top Status Strip + Stacked Pages) ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topBar")
        topbar.setFixedHeight(50)
        tb_l = QHBoxLayout(topbar)
        tb_l.setContentsMargins(20, 0, 20, 0)
        tb_l.setSpacing(10)

        bname = self.active_build.name if self.active_build else ("Build seçilmedi" if self.lang == "tr" else "No active build")
        bcls = f" ({self.active_build.class_name})" if self.active_build else ""
        b_lbl = QLabel(f"<b>{bname}</b><span style='color:#9e9488;'>{bcls}</span>")
        b_lbl.setStyleSheet("font-size: 13.5px; color: #f5ecde;")
        tb_l.addWidget(b_lbl)

        if self.active_build and self.active_build.stage_label:
            st_pill = QLabel(self.active_build.stage_label)
            st_pill.setObjectName("pillGreen")
            tb_l.addWidget(st_pill)

        tb_l.addStretch(1)

        dlc_pill = QLabel(self.dlc_config.label(self.lang))
        dlc_pill.setObjectName("pillGold")
        tb_l.addWidget(dlc_pill)

        # Instant TR / EN Switch Pill right in top bar
        lang_btn = QPushButton("TR" if self.lang == "en" else "EN")
        lang_btn.setToolTip("Dili değiştir / Switch Language (TR / EN)")
        lang_btn.setFixedWidth(44)
        lang_btn.clicked.connect(lambda: self._switch_language("tr" if self.lang == "en" else "en"))
        tb_l.addWidget(lang_btn)

        right_col.addWidget(topbar)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._page_overview())
        self._stack.addWidget(self._page_builds())
        self._stack.addWidget(self._page_dlc())
        self._stack.addWidget(self._page_town_caps())
        self._stack.addWidget(self._page_guides())
        self._stack.addWidget(self._page_settings())
        self._stack.setCurrentIndex(self._current_page)
        right_col.addWidget(self._stack, 1)

        body.addLayout(right_col, 1)
        self._root.addLayout(body, 1)

    def _switch_page(self, idx: int) -> None:
        self._current_page = idx
        self._stack.setCurrentIndex(idx)

    def _switch_language(self, new_lang: str) -> None:
        if new_lang == self.lang:
            return
        self.lang = new_lang
        if self._cb_set_language is not None:
            self._cb_set_language(new_lang)
        self._build_ui()

    def _toggle_voh_local(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=checked, lord_of_hatred=self.dlc_config.lord_of_hatred)
        if self._cb_toggle_voh is not None:
            self._cb_toggle_voh(checked)
        self._build_ui()

    def _toggle_loh_local(self, checked: bool) -> None:
        self.dlc_config = DlcConfig(vessel_of_hatred=self.dlc_config.vessel_of_hatred, lord_of_hatred=checked)
        if self._cb_toggle_loh is not None:
            self._cb_toggle_loh(checked)
        self._build_ui()

    # =========================================================================
    # PAGE 0: OVERVIEW & CHARACTER AUDIT
    # =========================================================================
    def _page_overview(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(14)

        hdr_row = QHBoxLayout()
        t = QLabel(tr("nav_overview", self.lang))
        t.setObjectName("pageTitle")
        hdr_row.addWidget(t, 1)
        ref_btn = QPushButton(tr("btn_refresh", self.lang))
        ref_btn.clicked.connect(self._build_ui)
        hdr_row.addWidget(ref_btn)
        vl.addLayout(hdr_row)

        if self.active_build is None:
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            el.setContentsMargins(18, 18, 18, 18)
            el.addWidget(
                QLabel(
                    "Aktif build seçilmedi. Soldaki 'Buildler & Aktarım' ekranından bir build seç veya aktar."
                    if self.lang == "tr"
                    else "No active build selected. Open 'Builds & Importer' on the left to choose or import a build."
                )
            )
            vl.addWidget(empty)
            vl.addStretch(1)
            return _scroll_page(inner)

        report = audit_character(self.active_build, self.ledger, dlc_config=self.dlc_config, lang=self.lang)

        # KPI Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        obol_lbl = slot_label(report.best_obol_slot, self.lang) if report.best_obol_slot else "—"
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_scanned", self.lang),
                f"{report.scanned_slots} / {report.total_slots}",
                "F2 ile ekipmanını tara" if self.lang == "tr" else "Hover equipped gear + F2",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_obol_slot", self.lang),
                obol_lbl,
                report.best_obol_reason[:70] + ("..." if len(report.best_obol_reason) > 70 else ""),
                value_color="#ecc77d",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_farm_targets", self.lang),
                str(len(report.farm_targets)),
                "Unique / Aspect hedefi" if self.lang == "tr" else "Uniques & Aspects to hunt",
                value_color="#7cc4f5",
            )
        )
        kpi_row.addWidget(
            _kpi_card(
                tr("kpi_craft_tasks", self.lang),
                str(len(report.crafting_alerts)),
                "Tamamlanacak craft adımı" if self.lang == "tr" else "Unfinished craft steps",
                value_color="#5fe39d" if not report.crafting_alerts else "#f5c26b",
            )
        )
        vl.addLayout(kpi_row)

        # Two-column section: Slot Health Table + Farm & Crafting Cards
        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Left: Gear Health Table
        tbl_card = QFrame()
        tbl_card.setObjectName("card")
        tl = QVBoxLayout(tbl_card)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        sh = QLabel(tr("sec_slot_health", self.lang))
        sh.setObjectName("sectionTitle")
        tl.addWidget(sh)

        tbl = QTableWidget(len(report.slot_entries), 3)
        tbl.setHorizontalHeaderLabels(
            ["Slot", "Durum" if self.lang == "tr" else "Status", "Üstündeki Eşya / Özet" if self.lang == "tr" else "Equipped Item / Summary"]
        )
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        tbl.setMinimumHeight(310)

        health_tr = {
            "STRONG": ("GÜÇLÜ", "#5fe39d"),
            "NEEDS_WORK": ("GELİŞTİR", "#f5c26b"),
            "WEAK": ("ZAYIF", "#f28b82"),
            "NOT_SCANNED": ("TARANMADI", "#7c7267"),
        }
        health_en = {
            "STRONG": ("STRONG", "#5fe39d"),
            "NEEDS_WORK": ("NEEDS WORK", "#f5c26b"),
            "WEAK": ("WEAK", "#f28b82"),
            "NOT_SCANNED": ("NOT SCANNED", "#7c7267"),
        }
        hmap = health_tr if self.lang == "tr" else health_en

        for r, entry in enumerate(report.slot_entries):
            tbl.setItem(r, 0, QTableWidgetItem(slot_label(entry.slot, self.lang)))
            htxt, hcol = hmap.get(entry.health, (entry.health, "#a89e92"))
            hi = QTableWidgetItem(htxt)
            hi.setForeground(QColor(hcol))
            tbl.setItem(r, 1, hi)
            desc = f"{entry.equipped_name} — {entry.summary}" if entry.equipped_name else entry.summary
            tbl.setItem(r, 2, QTableWidgetItem(desc))
        tl.addWidget(tbl)
        cols.addWidget(tbl_card, 3)

        # Right: Farm Targets & Pending Crafts
        right_stack = QVBoxLayout()
        right_stack.setSpacing(12)

        farm_card = QFrame()
        farm_card.setObjectName("card")
        fl = QVBoxLayout(farm_card)
        fl.setContentsMargins(14, 12, 14, 12)
        fl.setSpacing(6)
        fh = QLabel(tr("sec_farm_targets", self.lang))
        fh.setObjectName("sectionTitle")
        fl.addWidget(fh)
        if report.farm_targets:
            for ft in report.farm_targets[:7]:
                lbl = QLabel(
                    f"<b style='color:#ecc77d;'>[{slot_label(ft.slot, self.lang)}] {html.escape(ft.name)}</b><br>"
                    f"<span style='color:#a89e92; font-size:11px;'>{html.escape(ft.source)}</span>"
                )
                lbl.setWordWrap(True)
                fl.addWidget(lbl)
        else:
            fl.addWidget(
                QLabel(
                    "Tüm ana hedefler tamamlandı!" if self.lang == "tr" else "All key slot targets covered!"
                )
            )
        fl.addStretch(1)
        right_stack.addWidget(farm_card, 1)

        if report.crafting_alerts:
            cr_card = QFrame()
            cr_card.setObjectName("warnCard")
            cl = QVBoxLayout(cr_card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(5)
            ch = QLabel(tr("sec_craft_alerts", self.lang))
            ch.setStyleSheet("color: #f5c26b; font-weight: 700; font-size: 12.5px;")
            cl.addWidget(ch)
            for al in report.crafting_alerts[:5]:
                al_l = QLabel(f"• {al}")
                al_l.setWordWrap(True)
                al_l.setStyleSheet("color: #f0e4d2; font-size: 11px;")
                cl.addWidget(al_l)
            right_stack.addWidget(cr_card)

        cols.addLayout(right_stack, 2)
        vl.addLayout(cols)
        return _scroll_page(inner)

    # =========================================================================
    # PAGE 1: BUILDS & WEBSITE IMPORTER
    # =========================================================================
    def _page_builds(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_builds", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Import Card
        imp_card = QFrame()
        imp_card.setObjectName("card")
        il = QVBoxLayout(imp_card)
        il.setContentsMargins(14, 12, 14, 12)
        il.setSpacing(8)

        top_bar = QHBoxLayout()
        for label, url in (
            ("Maxroll", "https://maxroll.gg/d4/build-guides"),
            ("D4Builds", "https://d4builds.gg/builds/"),
            ("Mobalytics", "https://mobalytics.gg/diablo-4/builds"),
        ):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, u=url: webbrowser.open(u))
            top_bar.addWidget(b)

        top_bar.addStretch(1)

        self._btn_html = QPushButton(tr("btn_import_html", self.lang))
        self._btn_html.clicked.connect(self._import_local_html)
        top_bar.addWidget(self._btn_html)

        self._btn_clip = QPushButton(tr("btn_paste_clip", self.lang).replace("&", "&&"))
        self._btn_clip.setObjectName("primaryBtn")
        self._btn_clip.clicked.connect(self._import_clipboard)
        top_bar.addWidget(self._btn_clip)
        il.addLayout(top_bar)

        hint = QLabel(tr("import_hint", self.lang))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        il.addWidget(hint)

        inp_row = QHBoxLayout()
        self._paste_box = QPlainTextEdit()
        self._paste_box.setMaximumHeight(68)
        self._paste_box.setPlaceholderText(tr("import_placeholder", self.lang))
        inp_row.addWidget(self._paste_box, 4)

        rcol = QVBoxLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText(tr("custom_name_placeholder", self.lang))
        rcol.addWidget(self._name_edit)
        self._btn_imp = QPushButton(tr("btn_import_url", self.lang))
        self._btn_imp.setObjectName("primaryBtn")
        self._btn_imp.clicked.connect(lambda: self._start_import(self._paste_box.toPlainText()))
        rcol.addWidget(self._btn_imp)
        inp_row.addLayout(rcol, 1)
        il.addLayout(inp_row)

        self._imp_status = QLabel("")
        self._imp_status.setStyleSheet("color: #ecc77d; font-size: 11.5px;")
        il.addWidget(self._imp_status)
        vl.addWidget(imp_card)

        # Saved Builds + Preview Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_p = QWidget()
        lpl = QVBoxLayout(left_p)
        lpl.setContentsMargins(0, 0, 6, 0)
        lpl.setSpacing(6)
        sh1 = QLabel(tr("saved_builds_hdr", self.lang))
        sh1.setObjectName("sectionTitle")
        lpl.addWidget(sh1)
        self._build_list = QListWidget()
        self._build_list.currentRowChanged.connect(self._on_build_row_changed)
        lpl.addWidget(self._build_list, 1)

        lbtns = QHBoxLayout()
        b_use = QPushButton(tr("btn_use_build", self.lang))
        b_use.setObjectName("primaryBtn")
        b_use.clicked.connect(self._activate_selected_build)
        lbtns.addWidget(b_use)
        b_yaml = QPushButton(tr("btn_edit_yaml", self.lang))
        b_yaml.clicked.connect(self._open_selected_yaml)
        lbtns.addWidget(b_yaml)
        b_del = QPushButton(tr("btn_delete", self.lang))
        b_del.setObjectName("dangerBtn")
        b_del.clicked.connect(self._delete_selected_build)
        lbtns.addWidget(b_del)
        lpl.addLayout(lbtns)

        right_p = QWidget()
        rpl = QVBoxLayout(right_p)
        rpl.setContentsMargins(6, 0, 0, 0)
        rpl.setSpacing(6)
        hdr_p = QHBoxLayout()
        sh2 = QLabel(tr("build_preview_hdr", self.lang))
        sh2.setObjectName("sectionTitle")
        hdr_p.addWidget(sh2, 1)
        b_exp1 = QPushButton(tr("btn_export_chk", self.lang))
        b_exp1.clicked.connect(lambda: self._export_filter("checklist"))
        hdr_p.addWidget(b_exp1)
        b_exp2 = QPushButton(tr("btn_export_d4lf", self.lang))
        b_exp2.clicked.connect(lambda: self._export_filter("d4lf"))
        hdr_p.addWidget(b_exp2)
        rpl.addLayout(hdr_p)

        self._build_preview = QTextBrowser()
        rpl.addWidget(self._build_preview, 1)

        splitter.addWidget(left_p)
        splitter.addWidget(right_p)
        splitter.setSizes([270, 560])
        vl.addWidget(splitter, 1)

        self._refresh_builds_list()
        return page

    def _refresh_builds_list(self, select_id: str | None = None) -> None:
        self._build_list.clear()
        self._entries = []
        self.builds_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(
            list(self.builds_dir.glob("*.yaml"))
            + list(self.builds_dir.glob("*.yml"))
            + list(self.builds_dir.glob("*.json"))
        ):
            try:
                self._entries.append((path, load_build_profile(path)))
            except Exception:
                continue

        target_id = select_id or (self.active_build.id if self.active_build else None)
        sel_idx = 0
        act_tag = " [AKTİF]" if self.lang == "tr" else " [ACTIVE]"
        for idx, (_p, prof) in enumerate(self._entries):
            badge = act_tag if (self.active_build and prof.id == self.active_build.id) else ""
            it = QListWidgetItem(f"{prof.name}{badge}\n{prof.class_name} • {len(prof.slots)} slot")
            self._build_list.addItem(it)
            if target_id and prof.id == target_id:
                sel_idx = idx
        if self._entries:
            self._build_list.setCurrentRow(sel_idx)

    def _on_build_row_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._entries):
            return
        _p, prof = self._entries[row]
        self._selected_profile = prof
        self._build_preview.setHtml(
            _render_build_preview(
                prof, self.lang, dlc_config=self.dlc_config, warnings=self._last_warnings.get(prof.id)
            )
        )

    def _import_clipboard(self) -> None:
        cb = QGuiApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if not txt:
            QMessageBox.information(
                self,
                "Pano Boş" if self.lang == "tr" else "Clipboard Empty",
                "Önce tarayıcıdan bir link veya Ctrl+A -> Ctrl+C ile sayfa metni kopyala."
                if self.lang == "tr"
                else "Copy a build URL or press Ctrl+A then Ctrl+C on a build guide in your browser first.",
            )
            return
        self._paste_box.setPlainText(txt)
        self._start_import(txt)

    def _import_local_html(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("btn_import_html", self.lang),
            str(Path.home() / "Downloads"),
            "HTML Files (*.html *.htm);;All Files (*)",
        )
        if path:
            self._start_import(path)

    def _start_import(self, raw: str) -> None:
        raw = raw.strip()
        if not raw:
            return
        override = self._name_edit.text().strip() or None
        self._btn_imp.setEnabled(False)
        self._btn_clip.setEnabled(False)
        self._btn_html.setEnabled(False)
        self._imp_status.setText(
            "Build aktarılıyor (ekipman, yetenek ve Paragon çözülüyor)..."
            if self.lang == "tr"
            else "Importing build (extracting gear, skills & Paragon)..."
        )
        self._import_worker = _ImportWorker(raw, self.builds_dir, override)
        self._import_worker.completed.connect(self._on_import_done)
        self._import_worker.start()

    def _on_import_done(self, res: ImportResult) -> None:
        self._btn_imp.setEnabled(True)
        self._btn_clip.setEnabled(True)
        self._btn_html.setEnabled(True)
        if not res.success or res.profile is None:
            self._imp_status.setText("Aktarım başarısız." if self.lang == "tr" else "Import failed.")
            QMessageBox.warning(
                self,
                "Aktarım Hatası" if self.lang == "tr" else "Import Failed",
                res.error or "Unknown error.",
            )
            return
        prof = res.profile
        self._last_warnings[prof.id] = list(res.warnings)
        self.active_build = prof
        self._selected_profile = prof
        if self._cb_activate_build is not None:
            self._cb_activate_build(prof)
        self._paste_box.clear()
        self._name_edit.clear()
        self._imp_status.setText(
            f"'{prof.name}' aktarıldı ve aktif yapıldı ({len(prof.slots)} slot)."
            if self.lang == "tr"
            else f"Imported & activated '{prof.name}' ({len(prof.slots)} slots)."
        )
        self._refresh_builds_list(select_id=prof.id)

    def _activate_selected_build(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        _p, prof = self._entries[row]
        self.active_build = prof
        self._selected_profile = prof
        if self._cb_activate_build is not None:
            self._cb_activate_build(prof)
        self._build_ui()

    def _open_selected_yaml(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, _ = self._entries[row]
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            webbrowser.open(path.as_uri())

    def _delete_selected_build(self) -> None:
        row = self._build_list.currentRow()
        if row < 0 or row >= len(self._entries):
            return
        path, prof = self._entries[row]
        ans = QMessageBox.question(
            self,
            "Build Sil" if self.lang == "tr" else "Delete Build",
            f"'{prof.name}' ({path.name}) silinsin mi?" if self.lang == "tr" else f"Delete '{prof.name}' ({path.name})?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            path.unlink(missing_ok=True)
            self._refresh_builds_list()

    def _export_filter(self, fmt: str) -> None:
        prof = self._selected_profile or self.active_build
        if prof is None:
            return
        ext = "yaml" if fmt == "d4lf" else "txt"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Loot Filter Dışa Aktar" if self.lang == "tr" else "Export Loot Filter",
            str(self.builds_dir / f"{prof.id}_{fmt}.{ext}"),
            "YAML (*.yaml)" if fmt == "d4lf" else "Text (*.txt)",
        )
        if not out_path:
            return
        content = (
            export_d4lf_yaml(prof, self.dlc_config)
            if fmt == "d4lf"
            else export_filter_checklist(prof, self.dlc_config, lang=self.lang)
        )
        Path(out_path).write_text(content, encoding="utf-8")
        self._imp_status.setText(
            f"Dışa aktarıldı: {Path(out_path).name}" if self.lang == "tr" else f"Exported: {Path(out_path).name}"
        )

    # =========================================================================
    # PAGE 2: NO-DLC ALTERNATIVES & EXPANSIONS
    # =========================================================================
    def _page_dlc(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(12)

        t = QLabel(tr("nav_dlc", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Live Expansion Toggle Bar
        toggle_card = QFrame()
        toggle_card.setObjectName("accentCard")
        tl = QHBoxLayout(toggle_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(18)

        cb_voh = QCheckBox(tr("tray_dlc_voh", self.lang))
        cb_voh.setChecked(self.dlc_config.vessel_of_hatred)
        cb_voh.toggled.connect(self._toggle_voh_local)
        tl.addWidget(cb_voh)

        cb_loh = QCheckBox(tr("tray_dlc_loh", self.lang))
        cb_loh.setChecked(self.dlc_config.lord_of_hatred)
        cb_loh.toggled.connect(self._toggle_loh_local)
        tl.addWidget(cb_loh)
        tl.addStretch(1)
        vl.addWidget(toggle_card)

        audit = analyze_build_dlc_gaps(self.active_build, self.dlc_config, lang=self.lang) if self.active_build else None
        if audit is not None and audit.build_specific:
            sh = QLabel(
                f"Aktif Build ({self.active_build.name}) İçin DLC Analizi ve Alternatifler"
                if self.lang == "tr"
                else f"Active Build ({self.active_build.name}) DLC Items, Skills & Runewords"
            )
            sh.setObjectName("sectionTitle")
            vl.addWidget(sh)
            for adv in audit.build_specific:
                c = QFrame()
                c.setObjectName("okCard" if adv.is_owned else "warnCard")
                cl = QVBoxLayout(c)
                cl.setContentsMargins(14, 10, 14, 10)
                tag = (
                    ("DLC AKTİF" if self.lang == "tr" else "ACTIVE DLC")
                    if adv.is_owned
                    else ("DLC'SİZ ALTERNATİF" if self.lang == "tr" else "BASE-GAME ALTERNATIVE")
                )
                lbl = QLabel(
                    f"<b style='color:#ecc77d;'>[{tag}] {html.escape(adv.title)}</b><br>"
                    f"<span style='color:#efe8de;'>{html.escape(adv.alternative)}</span>"
                )
                lbl.setWordWrap(True)
                cl.addWidget(lbl)
                vl.addWidget(c)

        sh2 = QLabel(
            "DLC Sistemleri → Temel Oyun Alternatifleri (Farm, Bufflama, Affix Değiştirme, Ticaret)"
            if self.lang == "tr"
            else "DLC Systems → Base-Game Equivalents (Farming, Buffing, Affix Modification, Trading)"
        )
        sh2.setObjectName("sectionTitle")
        vl.addWidget(sh2)

        cat_tr = {
            "farming": "FARM / KASMA",
            "buffing": "BUFFLAMA",
            "affix_mod": "AFFİX & CRAFT",
            "trading": "TİCARET & ALTIN",
        }
        cat_en = {
            "farming": "FARMING",
            "buffing": "BUFFING",
            "affix_mod": "AFFIX & CRAFTING",
            "trading": "TRADING & GOLD",
        }
        cmap = cat_tr if self.lang == "tr" else cat_en
        guides = audit.system_guides if audit is not None else get_system_dlc_guides(self.dlc_config, lang=self.lang)
        for sg in guides:
            c = QFrame()
            c.setObjectName("okCard" if sg.is_owned else "card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            dlc_lbl = "Vessel of Hatred" if sg.dlc == "voh" else "Lord of Hatred"
            prefix = (
                ("DLC Aktif Rehber:" if self.lang == "tr" else "Owned DLC Guide:")
                if sg.is_owned
                else ("DLC'siz Alternatif:" if self.lang == "tr" else "Base-Game Alternative:")
            )
            lbl = QLabel(
                f"<span style='color:#cfa254; font-weight:700;'>[{cmap.get(sg.category, sg.category.upper())} • {dlc_lbl}]</span> "
                f"<b style='color:#f5ecde;'>{html.escape(sg.title)}</b><br>"
                f"<b style='color:#5fe39d;'>{prefix}</b> <span style='color:#ddd4c7;'>{html.escape(sg.alternative)}</span>"
            )
            lbl.setWordWrap(True)
            cl.addWidget(lbl)
            vl.addWidget(c)

        vl.addStretch(1)
        return _scroll_page(inner)

    # =========================================================================
    # PAGE 3: TOWN RETURN CHECKLIST & TORMENT SURVIVAL CAPS
    # =========================================================================
    def _page_town_caps(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_town_caps", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Left: Smart Town Return Checklist
        tc_card = QFrame()
        tc_card.setObjectName("card")
        tcl = QVBoxLayout(tc_card)
        tcl.setContentsMargins(14, 12, 14, 12)
        tcl.setSpacing(8)
        sh_t = QLabel(tr("sec_town_checklist", self.lang))
        sh_t.setObjectName("sectionTitle")
        tcl.addWidget(sh_t)

        self._town_box = QTextEdit()
        self._town_box.setReadOnly(True)
        self._town_box.setPlainText(self.town_checklist.format_text(lang=self.lang))
        tcl.addWidget(self._town_box, 1)

        clr_btn = QPushButton(tr("btn_clear_town", self.lang))
        clr_btn.clicked.connect(self._clear_town_list)
        tcl.addWidget(clr_btn, alignment=Qt.AlignmentFlag.AlignRight)
        cols.addWidget(tc_card, 1)

        # Right: Torment Survival Cap Checker
        cap_card = QFrame()
        cap_card.setObjectName("card")
        cpl = QVBoxLayout(cap_card)
        cpl.setContentsMargins(14, 12, 14, 12)
        cpl.setSpacing(8)
        sh_c = QLabel(tr("sec_survival_caps", self.lang))
        sh_c.setObjectName("sectionTitle")
        cpl.addWidget(sh_c)

        grid = QGridLayout()
        grid.setSpacing(6)
        grid.addWidget(QLabel(tr("torment_tier_lbl", self.lang)), 0, 0)
        self._tier_cb = QComboBox()
        self._tier_cb.addItems([tr(f"tier_{i}", self.lang) for i in range(5)])
        self._tier_cb.setCurrentIndex(self.torment_tier)
        grid.addWidget(self._tier_cb, 0, 1)

        est_arm, est_res, scanned_n = (
            estimate_stats_from_ledger(self.active_build.id, self.ledger)
            if self.active_build
            else (850, {lbl: 55.0 for _, lbl in RESIST_ELEMENTS}, 0)
        )

        grid.addWidget(QLabel(tr("armor_lbl", self.lang)), 1, 0)
        self._arm_spin = QSpinBox()
        self._arm_spin.setRange(0, 20000)
        self._arm_spin.setValue(est_arm if scanned_n > 0 else 850)
        grid.addWidget(self._arm_spin, 1, 1)

        self._res_spins: dict[str, QDoubleSpinBox] = {}
        for idx, (_rk, lbl) in enumerate(RESIST_ELEMENTS):
            el_name = tr(f"elem_{lbl}", self.lang)
            grid.addWidget(QLabel(tr("res_lbl", self.lang, el=el_name)), 2 + idx, 0)
            sp = QDoubleSpinBox()
            sp.setRange(-100.0, 100.0)
            sp.setDecimals(1)
            sp.setValue(est_res.get(lbl, 55.0) if scanned_n > 0 else 55.0)
            grid.addWidget(sp, 2 + idx, 1)
            self._res_spins[lbl] = sp

        cpl.addLayout(grid)

        chk_btn = QPushButton(tr("btn_check_caps", self.lang))
        chk_btn.setObjectName("primaryBtn")
        chk_btn.clicked.connect(self._run_caps)
        cpl.addWidget(chk_btn)

        self._cap_out = QTextEdit()
        self._cap_out.setReadOnly(True)
        cpl.addWidget(self._cap_out, 1)
        self._run_caps()
        cols.addWidget(cap_card, 1)

        vl.addLayout(cols, 1)
        return page

    def _clear_town_list(self) -> None:
        self.town_checklist.clear()
        self._town_box.setPlainText(self.town_checklist.format_text(lang=self.lang))

    def _run_caps(self) -> None:
        tier = self._tier_cb.currentIndex()
        armor = self._arm_spin.value()
        res_map = {lbl: sp.value() for lbl, sp in self._res_spins.items()}
        rep = check_torment_caps(tier, armor, res_map, already_penalized=True, lang=self.lang)
        if self.lang == "tr":
            hdr = f"=== Torment {rep.torment_tier} Hayatta Kalma Kontrolü ==="
            arm_st = f" (EKSİK: -{rep.armor_deficit})" if rep.armor_deficit else " (TAMAM)"
            res_str = " | ".join(f"{tr(f'elem_{k}', 'tr').split()[0]}: %{v:.0f}" for k, v in rep.resistances.items())
            lines = [hdr, f"Armor: {rep.effective_armor} / {rep.armor_cap}{arm_st}", f"Dirençler: {res_str}", ""]
        else:
            hdr = f"=== Torment {rep.torment_tier} Survival Check ==="
            arm_st = f" (DEFICIT: -{rep.armor_deficit})" if rep.armor_deficit else " (CAPPED)"
            res_str = " | ".join(f"{k}: {v:.0f}%" for k, v in rep.resistances.items())
            lines = [hdr, f"Armor: {rep.effective_armor} / {rep.armor_cap}{arm_st}", f"Resistances: {res_str}", ""]
        for r in rep.recommendations:
            lines.append(f"• {r}")
        self._cap_out.setPlainText("\n".join(lines))

    # =========================================================================
    # PAGE 4: BEGINNER GUIDES, BOSS LADDER & GLOSSARY
    # =========================================================================
    def _page_guides(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(22, 18, 22, 18)
        vl.setSpacing(12)

        t = QLabel(tr("nav_guides", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        tabs = QTabWidget()

        # Sub-tab 1: Setup Checklist
        s_in = QWidget()
        sl = QVBoxLayout(s_in)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(8)
        done = self.progress.get_setup_checklist_done()
        for item in SETUP_CHECKLIST:
            c = QFrame()
            c.setObjectName("card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(12, 10, 12, 10)
            cb = QCheckBox(item.title(self.lang))
            cb.setChecked(item.id in done)
            cb.toggled.connect(lambda st, iid=item.id: self.progress.set_setup_item_done(iid, st))
            cl.addWidget(cb)
            det = QLabel(item.detail(self.lang))
            det.setWordWrap(True)
            det.setStyleSheet("color: #a89e92; font-size: 11.5px; margin-left: 25px;")
            cl.addWidget(det)
            sl.addWidget(c)
        sl.addStretch(1)
        tabs.addTab(_scroll_page(s_in), tr("tab_setup", self.lang).replace("&", "&&"))

        # Sub-tab 2: Boss Ladder
        b_in = QWidget()
        bl = QVBoxLayout(b_in)
        bl.setContentsMargins(14, 14, 14, 14)
        bl.setSpacing(10)
        drops_lbl = "Önemli Ganimetler:" if self.lang == "tr" else "Key Drops:"
        for row in BOSS_LADDER:
            c = QFrame()
            c.setObjectName("card")
            cl = QVBoxLayout(c)
            cl.setContentsMargins(14, 10, 14, 10)
            act = row.activity_tr if self.lang == "tr" else row.activity_en
            lbl = QLabel(
                f"<b style='color:#7cc4f5;'>1. {html.escape(act)}</b> &rarr; "
                f"<b style='color:#ecc77d;'>{html.escape(row.material)}</b> &rarr; "
                f"<b style='color:#f5ecde;'>{html.escape(row.summon_boss)}</b><br>"
                f"&nbsp;&nbsp;&nbsp;&nbsp;&rarr; <b style='color:#f5a65b;'>{html.escape(row.pinnacle_mat)}</b> &rarr; "
                f"<b style='color:#f28b82;'>{html.escape(row.pinnacle_boss)}</b><br>"
                f"<span style='color:#a89e92; font-size:11px;'>{drops_lbl} {html.escape(row.key_drops)}</span>"
            )
            lbl.setWordWrap(True)
            cl.addWidget(lbl)
            bl.addWidget(c)

        mc = QFrame()
        mc.setObjectName("okCard")
        ml = QVBoxLayout(mc)
        ml.setContentsMargins(14, 10, 14, 10)
        m_txt = (
            "<b>Mythic Unique (Mor Eşya) Üretimi:</b><br>"
            "• <b>Temel Oyun (DLC Yok):</b> Demirci (Blacksmith → Forge Equipment) → <b>2 Resplendent Spark + 50M Altın</b> ile Mythic Unique Cache bas!<br>"
            "• <b>Vessel of Hatred DLC:</b> Kuyumcu (Jeweler → Craft Mythics) → 2 Spark + 18 ilgili Rune ile doğrudan istediğin Mythic'i üret."
            if self.lang == "tr"
            else "<b>Mythic Unique Crafting:</b><br>"
            "• <b>Base Game (No DLC):</b> Blacksmith → Forge Equipment → craft a random <b>Mythic Unique Cache (2 Resplendent Sparks + 50M Gold)</b>.<br>"
            "• <b>Vessel of Hatred DLC:</b> Jeweler → Craft Mythics → target an exact Mythic using 2 Sparks + 18 matching Runes."
        )
        mlbl = QLabel(m_txt)
        mlbl.setWordWrap(True)
        ml.addWidget(mlbl)
        bl.addWidget(mc)
        bl.addStretch(1)
        tabs.addTab(_scroll_page(b_in), tr("tab_bosses", self.lang).replace("&", "&&"))

        # Sub-tab 3: Glossary
        g_in = QWidget()
        gl = QVBoxLayout(g_in)
        gl.setContentsMargins(14, 14, 14, 14)
        gl.setSpacing(8)
        self._gloss_in = QLineEdit()
        self._gloss_in.setPlaceholderText(tr("glossary_placeholder", self.lang))
        self._gloss_in.textChanged.connect(self._filter_glossary)
        gl.addWidget(self._gloss_in)
        self._gloss_view = QTextBrowser()
        gl.addWidget(self._gloss_view, 1)
        self._filter_glossary("")
        tabs.addTab(g_in, tr("tab_glossary", self.lang).replace("&", "&&"))

        vl.addWidget(tabs, 1)
        return page

    def _filter_glossary(self, q: str) -> None:
        ql = q.strip().lower()
        blocks = []
        for entry in GLOSSARY_ENTRIES:
            txt = entry.text(self.lang)
            if ql and ql not in entry.term.lower() and ql not in txt.lower():
                continue
            blocks.append(
                f"<div style='margin-bottom:10px; padding-bottom:8px; border-bottom:1px solid #26211d;'>"
                f"<b style='color:#ecc77d; font-size:13px;'>{html.escape(entry.term)}</b><br>"
                f"<span style='color:#d9d0c4; font-size:12px;'>{html.escape(txt)}</span></div>"
            )
        if not blocks:
            blocks.append(
                "<span style='color:#8f857a;'>Eşleşen terim bulunamadı.</span>"
                if self.lang == "tr"
                else "<span style='color:#8f857a;'>No matching terms found.</span>"
            )
        self._gloss_view.setHtml("".join(blocks))

    # =========================================================================
    # PAGE 5: SETTINGS
    # =========================================================================
    def _page_settings(self) -> QWidget:
        inner = QWidget()
        vl = QVBoxLayout(inner)
        vl.setContentsMargins(22, 18, 22, 22)
        vl.setSpacing(14)

        t = QLabel(tr("nav_settings", self.lang))
        t.setObjectName("pageTitle")
        vl.addWidget(t)

        # Card 1: Language & Expansion Ownership
        c1 = QFrame()
        c1.setObjectName("card")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(16, 14, 16, 14)
        c1l.setSpacing(10)
        sh1 = QLabel("Dil ve Genişleme Paketleri" if self.lang == "tr" else "Language & Expansions")
        sh1.setObjectName("sectionTitle")
        c1l.addWidget(sh1)

        lrow = QHBoxLayout()
        lrow.addWidget(QLabel(tr("tray_language", self.lang) + ":"))
        btn_tr = QPushButton("Türkçe")
        btn_tr.setObjectName("primaryBtn" if self.lang == "tr" else "")
        btn_tr.clicked.connect(lambda: self._switch_language("tr"))
        btn_en = QPushButton("English")
        btn_en.setObjectName("primaryBtn" if self.lang == "en" else "")
        btn_en.clicked.connect(lambda: self._switch_language("en"))
        lrow.addWidget(btn_tr)
        lrow.addWidget(btn_en)
        lrow.addStretch(1)
        c1l.addLayout(lrow)

        cb_voh = QCheckBox(tr("tray_dlc_voh", self.lang))
        cb_voh.setChecked(self.dlc_config.vessel_of_hatred)
        cb_voh.toggled.connect(self._toggle_voh_local)
        c1l.addWidget(cb_voh)

        cb_loh = QCheckBox(tr("tray_dlc_loh", self.lang))
        cb_loh.setChecked(self.dlc_config.lord_of_hatred)
        cb_loh.toggled.connect(self._toggle_loh_local)
        c1l.addWidget(cb_loh)
        vl.addWidget(c1)

        # Card 2: OCR & Scan Preferences
        c2 = QFrame()
        c2.setObjectName("card")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(16, 14, 16, 14)
        c2l.setSpacing(10)
        sh2 = QLabel("Tarama ve OCR Motoru" if self.lang == "tr" else "Scanning & OCR Engine")
        sh2.setObjectName("sectionTitle")
        c2l.addWidget(sh2)

        erow = QHBoxLayout()
        erow.addWidget(QLabel(tr("tray_ocr_engine", self.lang) + ":"))
        eng_cb = QComboBox()
        eng_cb.addItem("WinRT (Hızlı ~75 ms)" if self.lang == "tr" else "WinRT (Fast ~75 ms)", "winrt")
        eng_cb.addItem("RapidOCR D4 ONNX (%100 Doğruluk)" if self.lang == "tr" else "RapidOCR D4 ONNX (100% Accuracy)", "rapidocr")
        eng_cb.setCurrentIndex(0 if self.engine_name == "winrt" else 1)
        eng_cb.currentIndexChanged.connect(
            lambda _i: self._on_engine_pick(eng_cb.currentData())
        )
        erow.addWidget(eng_cb)
        erow.addStretch(1)
        c2l.addLayout(erow)

        cb_fg = QCheckBox(tr("tray_diablo_only", self.lang))
        cb_fg.setChecked(self.diablo_only)
        cb_fg.toggled.connect(lambda v: self._call_opt(self._cb_toggle_diablo_only, v, "diablo_only"))
        c2l.addWidget(cb_fg)

        cb_tr = QCheckBox(tr("tray_triage_mode", self.lang))
        cb_tr.setChecked(self.triage_enabled)
        cb_tr.toggled.connect(lambda v: self._call_opt(self._cb_toggle_triage, v, "triage_enabled"))
        c2l.addWidget(cb_tr)

        cb_snd = QCheckBox(tr("tray_triage_sound", self.lang))
        cb_snd.setChecked(self.triage_sound)
        cb_snd.toggled.connect(lambda v: self._call_opt(self._cb_toggle_triage_sound, v, "triage_sound"))
        c2l.addWidget(cb_snd)

        cb_dbg = QCheckBox(tr("tray_debug_caps", self.lang))
        cb_dbg.setChecked(self.debug_captures)
        cb_dbg.toggled.connect(lambda v: self._call_opt(self._cb_toggle_debug, v, "debug_captures"))
        c2l.addWidget(cb_dbg)
        vl.addWidget(c2)

        # Card 3: Hotkeys & Maintenance
        c3 = QFrame()
        c3.setObjectName("card")
        c3l = QVBoxLayout(c3)
        c3l.setContentsMargins(16, 14, 16, 14)
        c3l.setSpacing(8)
        sh3 = QLabel("Kısayollar ve Bakım" if self.lang == "tr" else "Hotkeys & Maintenance")
        sh3.setObjectName("sectionTitle")
        c3l.addWidget(sh3)
        hk_txt = (
            "<b>F2</b>: Üzerindeki eşyayı tara (Shift basılıyken karşılaştırmalı tarama)  •  "
            "<b>F4</b>: Yetenek Ağacı Paneli  •  <b>F5</b>: Paragon & Glyph Paneli"
            if self.lang == "tr"
            else "<b>F2</b>: Scan hovered item (hold Shift for Compare View)  •  "
            "<b>F4</b>: Skill Tree Panel  •  <b>F5</b>: Paragon & Glyph Panel"
        )
        hkl = QLabel(hk_txt)
        hkl.setWordWrap(True)
        c3l.addWidget(hkl)

        rbtn = QPushButton(tr("btn_reset_gear", self.lang))
        rbtn.setObjectName("dangerBtn")
        rbtn.clicked.connect(self._on_reset_gear_click)
        c3l.addWidget(rbtn, alignment=Qt.AlignmentFlag.AlignLeft)
        vl.addWidget(c3)

        vl.addStretch(1)
        return _scroll_page(inner)

    def _on_engine_pick(self, engine_key: str) -> None:
        self.engine_name = str(engine_key)
        if self._cb_set_engine is not None:
            self._cb_set_engine(self.engine_name)

    def _call_opt(self, cb: Callable[[bool], None] | None, val: bool, attr: str) -> None:
        setattr(self, attr, val)
        if cb is not None:
            cb(val)

    def _on_reset_gear_click(self) -> None:
        if self._cb_reset_gear is not None:
            self._cb_reset_gear()
        elif self.active_build is not None:
            self.ledger.clear_build(self.active_build.id)
        self._build_ui()
