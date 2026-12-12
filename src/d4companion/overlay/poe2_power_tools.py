from __future__ import annotations

"""PoE 2 Revolution Power Tools Page for SanctumForge Control Center.

4 high-impact tabs in one sleek workspace:
1. Live `poe.ninja` PoE 2 Economy Ticker (450+ live Currency / Omen / Emotion / Essence / Rune / Soul Core prices)
2. Build-Aware 1-Click <=250-char Stash / Vendor / Waystone / Tablet / Relic Regex Generator
3. Interactive PoE 2 Craft & Omen Probability / Cost Simulator ("Calculate before you brick!")
4. Live `Client.txt` Map Clear Timer, Maps/Hr & Act 1–4 Permanent Campaign Bonus Zone Coach
"""

import html
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from d4companion.poe2 import (
    DEFAULT_ECONOMY_CATEGORIES,
    POE2_SEARCH_MAX_CHARS,
    POE2_ZONE_BONUSES,
    RELIC_PRESETS,
    TABLET_PRESETS,
    WAYSTONE_AVOID_MODS,
    build_tablet_or_relic_regex,
    build_vendor_sniper_regex,
    build_waystone_regex,
    default_avoid_keys_for_build,
    discover_poe2_client_log_path,
    simulate_poe2_craft,
)

if TYPE_CHECKING:
    from d4companion.overlay.control_center import ControlCenterDialog


class _BgWorker(QThread):
    done = Signal(object, str)

    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            self.done.emit(self._fn(), "")
        except Exception as exc:
            self.done.emit(None, str(exc))


def _scroll(w: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(w)
    return sc


def _kpi_box(title: str, val: str, color: str = "#f5ecde") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("kpiCard")
    vl = QVBoxLayout(card)
    vl.setContentsMargins(12, 9, 12, 9)
    vl.setSpacing(2)
    l1 = QLabel(title.upper())
    l1.setStyleSheet("color: #8f857a; font-size: 10px; font-weight: 700; letter-spacing: 0.4px;")
    l2 = QLabel(val)
    l2.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: 700;")
    vl.addWidget(l1)
    vl.addWidget(l2)
    return card, l2


def build_poe2_power_tools_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    page = QWidget()
    vl = QVBoxLayout(page)
    vl.setContentsMargins(20, 16, 20, 18)
    vl.setSpacing(10)

    title = QLabel(
        "PoE 2 Power Tools — Canlı Ekonomi, 1-Tık Regex, Craft Sim & Harita Kronometresi"
        if tr_mode
        else "PoE 2 Power Tools — Live Economy, 1-Click Regex, Craft Sim & Map Timer"
    )
    title.setObjectName("pageTitle")
    vl.addWidget(title)

    tabs = QTabWidget()
    bg_workers: list[_BgWorker] = []

    # =========================================================================
    # TAB 1: LIVE poe.ninja POE 2 ECONOMY & EXCHANGE TICKER
    # =========================================================================
    econ_w = QWidget()
    el = QVBoxLayout(econ_w)
    el.setContentsMargins(12, 12, 12, 12)
    el.setSpacing(10)

    krow = QHBoxLayout()
    krow.setSpacing(10)
    snap0 = cc.poe2_economy.snapshot
    k_div_card, k_div_lbl = _kpi_box("Divine Orb", f"{snap0.divine_in_exalted:.1f} Ex", "#ecc77d")
    k_ch_card, k_ch_lbl = _kpi_box("Chaos Orb", f"{snap0.chaos_in_exalted:.2f} Ex", "#7cc4f5")
    k_lg_card, k_lg_lbl = _kpi_box("Aktif Lig" if tr_mode else "Market League", snap0.league, "#5fe39d")
    k_cnt_card, k_cnt_lbl = _kpi_box("Canlı Fiyat" if tr_mode else "Tracked Items", str(len(snap0.entries)), "#d8b4fe")
    for kc in (k_div_card, k_ch_card, k_lg_card, k_cnt_card):
        krow.addWidget(kc, 1)
    el.addLayout(krow)

    e_ctrl = QHBoxLayout()
    e_ctrl.setSpacing(8)
    e_lg_cb = QComboBox()
    e_lg_cb.setEditable(True)
    e_lg_cb.setMinimumWidth(180)
    known_lgs = list(snap0.leagues) or [cc.poe2_league or "Standard"]
    if cc.poe2_league and cc.poe2_league not in known_lgs:
        known_lgs.insert(0, cc.poe2_league)
    for lg_name in known_lgs:
        e_lg_cb.addItem(lg_name)
    e_lg_cb.setCurrentText(snap0.league or cc.poe2_league or "Standard")

    e_cat_cb = QComboBox()
    e_cat_cb.addItem("Tümü" if tr_mode else "All Categories", "all")
    for cat in DEFAULT_ECONOMY_CATEGORIES:
        e_cat_cb.addItem(cat, cat)

    e_search = QLineEdit()
    e_search.setPlaceholderText("Eşya ara (Divine, Omen, Soul Core, Essence...)" if tr_mode else "Search item (Divine, Omen, Soul Core, Essence...)")

    b_econ_ref = QPushButton("Canlı Fiyatları Güncelle (poe.ninja)" if tr_mode else "Refresh Live Prices (poe.ninja)")
    b_econ_ref.setObjectName("primaryBtn")
    e_ctrl.addWidget(e_lg_cb)
    e_ctrl.addWidget(e_cat_cb)
    e_ctrl.addWidget(e_search, 1)
    e_ctrl.addWidget(b_econ_ref)
    el.addLayout(e_ctrl)

    econ_status = QLabel(
        "İpucu: Güncel poe.ninja fiyatları artık oyun içinde Ctrl+C bastığın her Currency / Omen / Rune / Soul Core / Emotion kartında da otomatik görünür!"
        if tr_mode
        else "Tip: Live poe.ninja prices also display automatically on your in-game Ctrl+C overlay card for Currency, Omens, Runes, Soul Cores & Emotions!"
    )
    econ_status.setStyleSheet("color: #8ee6b3; font-size: 11px;")
    el.addWidget(econ_status)

    econ_browser = QTextBrowser()
    el.addWidget(econ_browser, 1)

    def _render_econ() -> None:
        sn = cc.poe2_economy.snapshot
        k_div_lbl.setText(f"{sn.divine_in_exalted:.1f} Ex")
        k_ch_lbl.setText(f"{sn.chaos_in_exalted:.2f} Ex")
        k_lg_lbl.setText(sn.league)
        k_cnt_lbl.setText(f"{len(sn.entries)} ({'Canlı' if (sn.is_live and tr_mode) else ('Live' if sn.is_live else 'Offline')})")

        cat_val = str(e_cat_cb.currentData() or "all")
        q_low = e_search.text().strip().lower()
        entries = sn.top_entries(category=cat_val, limit=500)
        if q_low:
            entries = [x for x in entries if q_low in x.name.lower() or q_low in x.category.lower()]
        entries = entries[:80]
        rows = [
            "<table width='100%' cellspacing='0' cellpadding='5' style='font-size:12px; color:#ddd4c7;'>",
            "<tr style='color:#cfa254; font-weight:700;'>"
            f"<th align='left'>{'Eşya' if tr_mode else 'Item'}</th>"
            f"<th align='left'>{'Kategori' if tr_mode else 'Category'}</th>"
            "<th align='right'>Exalted</th>"
            "<th align='right'>Divine</th>"
            f"<th align='right'>{'7g Trend' if tr_mode else '7d Trend'}</th></tr>",
        ]
        for ent in entries:
            chg_html = "<span style='color:#8f857a;'>—</span>"
            if ent.change_7d_pct is not None:
                c_col = "#5fe39d" if ent.change_7d_pct > 0 else ("#f28b82" if ent.change_7d_pct < 0 else "#a89e92")
                sign = "+" if ent.change_7d_pct > 0 else ""
                chg_html = f"<span style='color:{c_col}; font-weight:700;'>{sign}{ent.change_7d_pct:.1f}%</span>"
            rows.append(
                "<tr style='border-top:1px solid #26211d;'>"
                f"<td><b style='color:#f5ecde;'>{html.escape(ent.name)}</b></td>"
                f"<td style='color:#9e9488;'>{html.escape(ent.category)}</td>"
                f"<td align='right' style='color:#ecc77d; font-weight:700;'>{ent.exalted_value:,.2f} Ex</td>"
                f"<td align='right' style='color:#7cc4f5;'>{ent.divine_value:.3f} Div</td>"
                f"<td align='right'>{chg_html}</td>"
                "</tr>"
            )
        rows.append("</table>")
        econ_browser.setHtml("".join(rows))

    def _refresh_econ_live() -> None:
        req_lg = e_lg_cb.currentText().strip() or cc.poe2_league or "Standard"
        b_econ_ref.setEnabled(False)
        econ_status.setText("poe.ninja'dan canlı PoE 2 piyasa fiyatları çekiliyor..." if tr_mode else "Fetching live PoE 2 prices from poe.ninja...")
        w = _BgWorker(lambda: cc.poe2_economy.refresh(league=req_lg, force=True))
        bg_workers.append(w)

        def _done(res_snap, err_txt, wk=w) -> None:
            if wk in bg_workers:
                bg_workers.remove(wk)
            b_econ_ref.setEnabled(True)
            wk.deleteLater()
            if err_txt or res_snap is None:
                econ_status.setText(f"⚠ Hata: {err_txt}" if tr_mode else f"⚠ Error: {err_txt}")
                return
            if res_snap.leagues:
                cur_t = res_snap.league
                e_lg_cb.blockSignals(True)
                e_lg_cb.clear()
                for lg_n in res_snap.leagues:
                    e_lg_cb.addItem(lg_n)
                e_lg_cb.setCurrentText(cur_t)
                e_lg_cb.blockSignals(False)
            econ_status.setText(
                f"✓ Canlı güncellendi ({res_snap.league}): {len(res_snap.entries)} eşya • 1 Divine = {res_snap.divine_in_exalted:.1f} Exalted"
                if tr_mode
                else f"✓ Live refreshed ({res_snap.league}): {len(res_snap.entries)} items • 1 Divine = {res_snap.divine_in_exalted:.1f} Exalted"
            )
            _render_econ()

        w.done.connect(_done)
        w.start()

    e_cat_cb.currentIndexChanged.connect(lambda _i: _render_econ())
    e_search.textChanged.connect(lambda _t: _render_econ())
    b_econ_ref.clicked.connect(_refresh_econ_live)
    _render_econ()
    tabs.addTab(econ_w, "Canlı Ekonomi (poe.ninja)" if tr_mode else "Live Economy (poe.ninja)")

    # =========================================================================
    # TAB 2: 1-CLICK <=250-CHAR REGEX BUILDER (WAYSTONE / VENDOR / TABLET / RELIC)
    # =========================================================================
    rx_inner = QWidget()
    rl = QVBoxLayout(rx_inner)
    rl.setContentsMargins(12, 12, 12, 12)
    rl.setSpacing(10)

    rx_out_card = QFrame()
    rx_out_card.setObjectName("okCard")
    rol = QVBoxLayout(rx_out_card)
    rol.setContentsMargins(12, 10, 12, 10)
    rol.setSpacing(6)
    rx_hdr = QHBoxLayout()
    rx_title_lbl = QLabel("Üretilen PoE 2 Arama Regex'i (Ctrl+F ile Sandık / Satıcı kutusuna yapıştır)" if tr_mode else "Generated PoE 2 Search Regex (Paste via Ctrl+F in Stash / Vendor)")
    rx_title_lbl.setObjectName("sectionTitle")
    rx_cnt_pill = QLabel(f"0 / {POE2_SEARCH_MAX_CHARS}")
    rx_cnt_pill.setObjectName("pillGreen")
    rx_hdr.addWidget(rx_title_lbl, 1)
    rx_hdr.addWidget(rx_cnt_pill)
    rol.addLayout(rx_hdr)

    rx_line_row = QHBoxLayout()
    rx_edit = QLineEdit()
    rx_edit.setReadOnly(True)
    rx_edit.setStyleSheet("font-family: Consolas, monospace; font-size: 12.5px; color: #5fe39d;")
    b_rx_copy = QPushButton("Kopyala (Ctrl+F)" if tr_mode else "Copy Regex")
    b_rx_copy.setObjectName("primaryBtn")
    rx_line_row.addWidget(rx_edit, 1)
    rx_line_row.addWidget(b_rx_copy)
    rol.addLayout(rx_line_row)

    rx_sub_lbl = QLabel("")
    rx_sub_lbl.setStyleSheet("color: #ddd4c7; font-size: 11px;")
    rx_sub_lbl.setWordWrap(True)
    rol.addWidget(rx_sub_lbl)
    rl.addWidget(rx_out_card)

    def _set_regex_result(res) -> None:
        rx_edit.setText(res.regex)
        rx_cnt_pill.setText(f"{res.char_count} / {res.max_chars}")
        rx_cnt_pill.setObjectName("pillGreen" if res.within_limit else "pillGold")
        rx_cnt_pill.style().unpolish(rx_cnt_pill)
        rx_cnt_pill.style().polish(rx_cnt_pill)
        rx_sub_lbl.setText(res.summary(cc.lang))

    def _copy_rx() -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None and rx_edit.text():
            cb.setText(rx_edit.text())
            rx_sub_lbl.setText(
                "✓ Panoya kopyalandı! PoE 2 içinde Sandık veya Satıcı arama kutusuna (Ctrl+F) yapıştır."
                if tr_mode
                else "✓ Copied! Paste directly into PoE 2 Stash or Vendor search box (Ctrl+F)."
            )

    b_rx_copy.clicked.connect(_copy_rx)

    # Mode A: Waystone Safe & Juice Regex
    ws_card = QFrame()
    ws_card.setObjectName("card")
    wl = QVBoxLayout(ws_card)
    wl.setContentsMargins(12, 10, 12, 10)
    wl.setSpacing(6)
    wl.addWidget(QLabel("<b>1) Waystone Güvenli & Juice Regex</b>" if tr_mode else "<b>1) Waystone Safe & Juice Regex</b>"))

    ws_top = QHBoxLayout()
    ws_top.addWidget(QLabel("Min Tier:"))
    sp_tier = QSpinBox()
    sp_tier.setRange(1, 16)
    sp_tier.setValue(15)
    ws_top.addWidget(sp_tier)
    ws_top.addWidget(QLabel("Min Drop %:"))
    sp_drop = QSpinBox()
    sp_drop.setRange(0, 400)
    sp_drop.setSingleStep(50)
    sp_drop.setValue(0)
    ws_top.addWidget(sp_drop)
    chk_uncorr = QCheckBox("Corrupted Gizle" if tr_mode else "Exclude Corrupted")
    ws_top.addWidget(chk_uncorr)
    b_gen_ws = QPushButton("Waystone Regex Üret" if tr_mode else "Build Waystone Regex")
    b_gen_ws.setObjectName("primaryBtn")
    ws_top.addWidget(b_gen_ws)
    ws_top.addStretch(1)
    wl.addLayout(ws_top)

    def_keys = set(default_avoid_keys_for_build(cc.active_poe2_build))
    ws_grid = QGridLayout()
    ws_chks: dict[str, QCheckBox] = {}
    for idx, (k, (_frag, l_en, l_tr, _defs)) in enumerate(WAYSTONE_AVOID_MODS.items()):
        c = QCheckBox(l_tr if tr_mode else l_en)
        c.setChecked(k in def_keys)
        ws_chks[k] = c
        ws_grid.addWidget(c, idx // 3, idx % 3)
    wl.addLayout(ws_grid)

    def _gen_ws() -> None:
        chosen = [k for k, cb in ws_chks.items() if cb.isChecked()]
        res = build_waystone_regex(
            cc.active_poe2_build,
            avoid_keys=chosen,
            min_tier=sp_tier.value(),
            min_drop_chance=sp_drop.value(),
            require_uncorrupted=chk_uncorr.isChecked(),
        )
        _set_regex_result(res)

    b_gen_ws.clicked.connect(_gen_ws)
    rl.addWidget(ws_card)

    # Mode B: Town Vendor Sniper + Tablet/Relic Presets side-by-side
    quick_row = QHBoxLayout()
    quick_row.setSpacing(10)

    vend_card = QFrame()
    vend_card.setObjectName("card")
    vdl = QVBoxLayout(vend_card)
    vdl.setContentsMargins(12, 10, 12, 10)
    vdl.setSpacing(6)
    vdl.addWidget(QLabel("<b>2) Şehir Satıcı Avcısı (Vendor Sniper)</b>" if tr_mode else "<b>2) Town Vendor Sniper (Campaign)</b>"))
    v_ms = QCheckBox("Movement Speed Botlar" if tr_mode else "Movement Speed Boots")
    v_ms.setChecked(True)
    v_sk = QCheckBox("+Level to Skills" if tr_mode else "+Level to All Skills")
    v_sk.setChecked(True)
    v_sp = QCheckBox("+Spirit (Göğüslük/Kolye)" if tr_mode else "+Spirit (Chest/Amulet)")
    v_sp.setChecked(True)
    v_sq = QCheckBox("2+ Soket & Kalite (Salvage)" if tr_mode else "2+ Sockets & Quality (Salvage)")
    v_sq.setChecked(True)
    for w_c in (v_ms, v_sk, v_sp, v_sq):
        vdl.addWidget(w_c)
    b_gen_vend = QPushButton("Build'e Özel Satıcı Regex Üret" if tr_mode else "Build Vendor Sniper Regex")
    b_gen_vend.clicked.connect(
        lambda: _set_regex_result(
            build_vendor_sniper_regex(
                cc.active_poe2_build,
                include_movement_speed=v_ms.isChecked(),
                include_skill_levels=v_sk.isChecked(),
                include_spirit=v_sp.isChecked(),
                include_sockets_quality=v_sq.isChecked(),
            )
        )
    )
    vdl.addWidget(b_gen_vend)
    vdl.addStretch(1)
    quick_row.addWidget(vend_card, 1)

    tr_card = QFrame()
    tr_card.setObjectName("card")
    trl = QVBoxLayout(tr_card)
    trl.setContentsMargins(12, 10, 12, 10)
    trl.setSpacing(6)
    trl.addWidget(QLabel("<b>3) Precursor Tablet & Sekhema Relic</b>"))
    tab_cb = QComboBox()
    for tk, (_rx, len_s, ltr_s) in TABLET_PRESETS.items():
        tab_cb.addItem(ltr_s if tr_mode else len_s, tk)
    b_gen_tab = QPushButton("Tablet Regex Üret" if tr_mode else "Build Tablet Regex")
    b_gen_tab.clicked.connect(lambda: _set_regex_result(build_tablet_or_relic_regex("tablet", [str(tab_cb.currentData())])))
    trl.addWidget(tab_cb)
    trl.addWidget(b_gen_tab)

    rel_cb = QComboBox()
    for rk, (_rx, len_s, ltr_s) in RELIC_PRESETS.items():
        rel_cb.addItem(ltr_s if tr_mode else len_s, rk)
    b_gen_rel = QPushButton("Sekhema Relic Regex Üret" if tr_mode else "Build Relic Regex")
    b_gen_rel.clicked.connect(lambda: _set_regex_result(build_tablet_or_relic_regex("relic", [str(rel_cb.currentData())])))
    trl.addWidget(rel_cb)
    trl.addWidget(b_gen_rel)
    trl.addStretch(1)
    quick_row.addWidget(tr_card, 1)

    rl.addLayout(quick_row)
    rl.addStretch(1)
    _gen_ws()
    tabs.addTab(_scroll(rx_inner), "1-Tık Regex Üreticisi" if tr_mode else "1-Click Regex Builder")

    # =========================================================================
    # TAB 3: CRAFT & OMEN PROBABILITY / COST SIMULATOR
    # =========================================================================
    sim_w = QWidget()
    sml = QVBoxLayout(sim_w)
    sml.setContentsMargins(12, 12, 12, 12)
    sml.setSpacing(10)

    sim_card = QFrame()
    sim_card.setObjectName("card")
    scl = QVBoxLayout(sim_card)
    scl.setContentsMargins(14, 12, 14, 12)
    scl.setSpacing(8)
    scl.addWidget(
        QLabel(
            "<b>PoE 2 Craft & Omen Maliyet Simülatörü — Bricklemeden Önce Hesapla!</b>"
            if tr_mode
            else "<b>PoE 2 Craft & Omen Cost Simulator — Calculate Before You Brick!</b>"
        )
    )

    sgrid = QGridLayout()
    sgrid.setSpacing(8)
    s_slot = QComboBox()
    for sl_k in ("weapon", "quiver", "helmet", "body_armour", "gloves", "boots", "amulet", "ring", "belt", "shield", "focus", "jewel"):
        s_slot.addItem(sl_k.replace("_", " ").title(), sl_k)

    s_method = QComboBox()
    methods = [
        ("exalt_slam", "Düz Exalted Orb Slam" if tr_mode else "Plain Exalted Orb Slam"),
        ("omen_targeted_exalt", "Omen Hedefli Exalt (Dextral / Sinistral)" if tr_mode else "Targeted Omen Exalt (Dextral / Sinistral)"),
        ("greater_essence", "Greater Essence (Magic → Rare, 0 Brick)" if tr_mode else "Greater Essence (Magic → Rare, 0 Brick)"),
        ("chaos_reroll", "Chaos Orb Reroll (Rastgele 1 Mod Siler!)" if tr_mode else "Chaos Orb Reroll (Removes 1 Random Mod!)"),
        ("omen_whittling", "Omen of Whittling + Chaos (En Düşük iLvl Siler)" if tr_mode else "Omen of Whittling + Chaos (Safest Endgame)"),
        ("vaal_corrupt", "Vaal Orb Corruption (%25 İkramiye / %25 Brick)" if tr_mode else "Vaal Orb Corruption (25% Jackpot / 25% Brick)"),
    ]
    for mk, ml in methods:
        s_method.addItem(ml, mk)

    sp_hits = QSpinBox()
    sp_hits.setRange(1, 6)
    sp_hits.setValue(2)
    sp_open = QSpinBox()
    sp_open.setRange(1, 4)
    sp_open.setValue(2)
    sp_ilvl = QSpinBox()
    sp_ilvl.setRange(1, 84)
    sp_ilvl.setValue(80)
    sp_budget = QDoubleSpinBox()
    sp_budget.setRange(0.0, 500.0)
    sp_budget.setDecimals(1)
    sp_budget.setValue(0.0)
    sp_budget.setSuffix(" Div")

    sgrid.addWidget(QLabel("Eşya Slotu:" if tr_mode else "Item Slot:"), 0, 0)
    sgrid.addWidget(s_slot, 0, 1)
    sgrid.addWidget(QLabel("Craft Yöntemi:" if tr_mode else "Craft Method:"), 0, 2)
    sgrid.addWidget(s_method, 0, 3)
    sgrid.addWidget(QLabel("Kabul Edilebilir Mod Sayısı:" if tr_mode else "Acceptable Target Mods:"), 1, 0)
    sgrid.addWidget(sp_hits, 1, 1)
    sgrid.addWidget(QLabel("Açık Yuva Sayısı:" if tr_mode else "Open Affix Slots:"), 1, 2)
    sgrid.addWidget(sp_open, 1, 3)
    sgrid.addWidget(QLabel("Item Level (iLvl):"), 2, 0)
    sgrid.addWidget(sp_ilvl, 2, 1)
    sgrid.addWidget(QLabel("Trade Alternatif Fiyatı (0=Sınırsız):" if tr_mode else "Trade Buyout Alternative (0=Off):"), 2, 2)
    sgrid.addWidget(sp_budget, 2, 3)
    scl.addLayout(sgrid)

    b_sim = QPushButton("Olasılık & Canlı Maliyet Hesapla" if tr_mode else "Calculate Odds & Live Cost")
    b_sim.setObjectName("primaryBtn")
    scl.addWidget(b_sim)
    sml.addWidget(sim_card)

    sim_out = QTextBrowser()
    sml.addWidget(sim_out, 1)

    def _run_sim() -> None:
        res = simulate_poe2_craft(
            slot=str(s_slot.currentData() or "weapon"),
            method=str(s_method.currentData() or "exalt_slam"),  # type: ignore[arg-type]
            desired_mod_count=sp_hits.value(),
            open_slots=sp_open.value(),
            item_level=sp_ilvl.value(),
            economy=cc.poe2_economy.snapshot,
            max_trade_budget_div=sp_budget.value(),
        )
        v_col = "#5fe39d" if res.worth_crafting else "#f28b82"
        r_col = {"ZERO": "#5fe39d", "LOW": "#8ee6b3", "MEDIUM": "#ecc77d", "HIGH": "#f59e0b", "EXTREME": "#f28b82"}.get(
            res.brick_risk, "#ddd4c7"
        )
        sim_out.setHtml(
            f"<div style='font-size:15px; font-weight:800; color:{v_col}; margin-bottom:8px;'>{html.escape(res.verdict(cc.lang))}</div>"
            f"<div style='font-size:12.5px; color:#f5ecde; line-height:1.6;'>"
            f"• <b>{'Başarı Olasılığı' if tr_mode else 'Hit Chance'}:</b> <span style='color:#5fe39d;'>{res.hit_chance_pct:.1f}%</span><br>"
            f"• <b>{'Beklenen Deneme' if tr_mode else 'Expected Attempts'}:</b> {res.expected_attempts:.1f} "
            f"({'%90 güven' if tr_mode else '90% confidence'}: {res.attempts_90pct})<br>"
            f"• <b>{'Beklenen Toplam Maliyet' if tr_mode else 'Expected Total Cost'}:</b> "
            f"<span style='color:#ecc77d;'>{res.expected_cost_ex:,.1f} Exalted</span> "
            f"(<span style='color:#7cc4f5;'>{res.expected_cost_div:.2f} Divine</span>)<br>"
            f"• <b>{'Brick Riski' if tr_mode else 'Brick Risk'}:</b> <span style='color:{r_col}; font-weight:700;'>{res.brick_risk}</span>"
            f"</div>"
            f"<div style='margin-top:10px; padding:9px; background:#1c1917; border:1px solid #332c26; color:#d8cfc2; font-size:12px;'>"
            f"{html.escape(res.breakdown(cc.lang))}</div>"
        )

    b_sim.clicked.connect(_run_sim)
    s_slot.currentIndexChanged.connect(lambda _i: _run_sim())
    s_method.currentIndexChanged.connect(lambda _i: _run_sim())
    _run_sim()
    tabs.addTab(sim_w, "Craft & Omen Simülatörü" if tr_mode else "Craft & Omen Simulator")

    # =========================================================================
    # TAB 4: LIVE Client.txt MAP TIMER, ZONE COACH & TRADE WHISPERS
    # =========================================================================
    log_inner = QWidget()
    ll = QVBoxLayout(log_inner)
    ll.setContentsMargins(12, 12, 12, 12)
    ll.setSpacing(10)

    lk_row = QHBoxLayout()
    lk_row.setSpacing(10)
    st0 = cc.poe2_log_watcher.stats
    c_zn, l_zn = _kpi_box("Aktif Bölge" if tr_mode else "Current Zone", st0.current_zone or "—", "#5fe39d")
    c_mp, l_mp = _kpi_box("Biten Harita" if tr_mode else "Maps Cleared", str(st0.maps_completed), "#ecc77d")
    avg_s = int(st0.avg_map_seconds)
    c_av, l_av = _kpi_box("Ort. Harita Süresi" if tr_mode else "Avg Map Time", f"{avg_s // 60:02d}:{avg_s % 60:02d}" if avg_s else "—", "#7cc4f5")
    c_mh, l_mh = _kpi_box("Harita / Saat" if tr_mode else "Maps / Hour", f"{st0.maps_per_hour:.1f}", "#d8b4fe")
    for kc in (c_zn, c_mp, c_av, c_mh):
        lk_row.addWidget(kc, 1)
    ll.addLayout(lk_row)

    lp_card = QFrame()
    lp_card.setObjectName("card")
    lpl = QVBoxLayout(lp_card)
    lpl.setContentsMargins(12, 10, 12, 10)
    lpl.setSpacing(6)

    chk_log = QCheckBox(
        "Canlı Client.txt İzleyici Aktif (Otomatik Bölge Kalıcı Bonus Koçu, Seviye Bildirimi, Harita Kronometresi & Gelen Trade Fısıltısı — %100 salt okunur)"
        if tr_mode
        else "Enable Live Client.txt Watcher (Auto Campaign Bonus Coach, Level-Up Milestones, Map Timer & Trade Whisper Alerts — 100% read-only)"
    )
    chk_log.setChecked(cc.poe2_client_log_watch)
    chk_log.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_poe2_log_watch, v, "poe2_client_log_watch"))
    lpl.addWidget(chk_log)

    p_row = QHBoxLayout()
    detected_p = cc.poe2_log_watcher.log_path or discover_poe2_client_log_path(cc.poe2_client_log_path or None)
    lp_ed = QLineEdit(str(detected_p) if detected_p else cc.poe2_client_log_path)
    lp_ed.setPlaceholderText(r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt")
    b_browse_log = QPushButton("Gözat" if tr_mode else "Browse")
    b_save_log = QPushButton("Kaydet" if tr_mode else "Save")
    b_reset_runs = QPushButton("Kronometreyi Sıfırla" if tr_mode else "Reset Map Session")
    p_row.addWidget(QLabel("Client.txt:"))
    p_row.addWidget(lp_ed, 1)
    p_row.addWidget(b_browse_log)
    p_row.addWidget(b_save_log)
    p_row.addWidget(b_reset_runs)
    lpl.addLayout(p_row)

    lp_msg = QLabel(
        f"Durum: {'✓ Client.txt bulundu ve izleniyor' if detected_p else '⚠ Otomatik bulunamadı — Gözat ile PoE 2 logs/Client.txt dosyasını seçebilirsin'}"
        if tr_mode
        else f"Status: {'✓ Client.txt detected and ready' if detected_p else '⚠ Not auto-found — click Browse to pick PoE 2 logs/Client.txt'}"
    )
    lp_msg.setStyleSheet(f"color: {'#5fe39d' if detected_p else '#ecc77d'}; font-size: 11px;")
    lpl.addWidget(lp_msg)
    ll.addWidget(lp_card)

    def _browse_log() -> None:
        fp, _ = QFileDialog.getOpenFileName(
            cc,
            "Path of Exile 2 logs/Client.txt",
            str(Path("C:/")),
            "Client Log (Client.txt *.txt);;All Files (*)",
        )
        if fp:
            lp_ed.setText(fp)
            _save_log()

    def _save_log() -> None:
        val = lp_ed.text().strip()
        cc.poe2_client_log_path = val
        if cc._cb_set_poe2_client_log_path is not None:
            cc._cb_set_poe2_client_log_path(val)
        else:
            cc.poe2_log_watcher.set_log_path(Path(val) if val else discover_poe2_client_log_path())
        ok = cc.poe2_log_watcher.log_path is not None and cc.poe2_log_watcher.log_path.is_file()
        lp_msg.setStyleSheet(f"color: {'#5fe39d' if ok else '#f28b82'}; font-size: 11px;")
        lp_msg.setText(
            f"✓ Kaydedildi: {cc.poe2_log_watcher.log_path}" if ok else ("⚠ Dosya bulunamadı." if tr_mode else "⚠ File not found.")
        )

    def _reset_runs() -> None:
        cc.poe2_log_watcher.reset_session()
        l_mp.setText("0")
        l_av.setText("—")
        l_mh.setText("0.0")

    b_browse_log.clicked.connect(_browse_log)
    b_save_log.clicked.connect(_save_log)
    b_reset_runs.clicked.connect(_reset_runs)

    # Act 1–3 Permanent Campaign Bonus Zones table
    zb_browser = QTextBrowser()
    zb_browser.setMinimumHeight(210)
    zb_rows = [
        f"<div style='color:#cfa254; font-weight:700; margin-bottom:6px;'>"
        f"{'Otomatik Algılanan Kalıcı Kampanya Bonus Bölgeleri (Girdiğin An Ekranda Uyarı Çıkar!)' if tr_mode else 'Auto-Coached Permanent Campaign Bonus Zones (Instant Toast on Zone Entry!)'}</div>",
        "<table width='100%' cellspacing='0' cellpadding='4' style='font-size:11.5px; color:#ddd4c7;'>",
    ]
    for zb in POE2_ZONE_BONUSES.values():
        zb_rows.append(
            "<tr style='border-top:1px solid #26211d;'>"
            f"<td><b style='color:#ecc77d;'>{html.escape(zb.act)}</b></td>"
            f"<td><b style='color:#f5ecde;'>{html.escape(zb.zone)}</b></td>"
            f"<td style='color:#5fe39d; font-weight:700;'>{html.escape(zb.reward(cc.lang))}</td>"
            f"<td style='color:#a89e92;'>{html.escape(zb.how(cc.lang))}</td>"
            "</tr>"
        )
    zb_rows.append("</table>")
    zb_browser.setHtml("".join(zb_rows))
    ll.addWidget(zb_browser, 1)

    tabs.addTab(_scroll(log_inner), "Canlı Harita & Bölge Koçu (Client.txt)" if tr_mode else "Live Map & Zone Coach (Client.txt)")

    vl.addWidget(tabs, 1)
    return page
