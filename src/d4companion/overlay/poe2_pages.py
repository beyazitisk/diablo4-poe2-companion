from __future__ import annotations

import html
import os
import sys
import urllib.parse
import webbrowser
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
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from d4companion.live import generate_bookmarklet_js, is_autostart_enabled
from d4companion.paths import get_poe2_filters_dir
from d4companion.poe2 import (
    POE2_BOSS_LADDER,
    POE2_CAMPAIGN_BONUSES,
    POE2_CURRENCY_GUIDE,
    POE2_GLOSSARY,
    POE2_MILESTONES,
    Poe2BuildProfile,
    audit_poe2_character,
    check_poe2_survival_caps,
    discover_poe2_builds,
    evaluate_poe2_item,
    export_poe2_loot_filter,
    export_to_ggg_build_file,
    generate_poe2_loot_filter,
    import_poe2_build,
    is_poe2_clipboard_text,
    parse_poe2_clipboard,
    poe2_slot_label,
)

if TYPE_CHECKING:
    from d4companion.overlay.control_center import ControlCenterDialog


def _scroll(widget: QWidget) -> QScrollArea:
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


class _Poe2ImportWorker(QThread):
    finished_import = Signal(object)

    def __init__(self, source: str, builds_dir: Path, override_name: str | None = None, source_url: str = "") -> None:
        super().__init__()
        self.source = source
        self.builds_dir = builds_dir
        self.override_name = override_name
        self.source_url = source_url

    def run(self) -> None:
        res = import_poe2_build(
            self.source,
            builds_dir=self.builds_dir,
            override_name=self.override_name,
            source_url=self.source_url,
        )
        self.finished_import.emit(res)


def _kpi(label: str, value: str, sub: str = "", color: str = "#f5ecde") -> QFrame:
    card = QFrame()
    card.setObjectName("kpiCard")
    vl = QVBoxLayout(card)
    vl.setContentsMargins(14, 12, 14, 12)
    vl.setSpacing(3)
    l1 = QLabel(label.upper())
    l1.setStyleSheet("color: #8f857a; font-size: 10.5px; font-weight: 700; letter-spacing: 0.5px;")
    vl.addWidget(l1)
    l2 = QLabel(value)
    l2.setStyleSheet(f"color: {color}; font-size: 18px; font-weight: 700;")
    vl.addWidget(l2)
    if sub:
        l3 = QLabel(sub)
        l3.setWordWrap(True)
        l3.setStyleSheet("color: #9e9488; font-size: 11px;")
        vl.addWidget(l3)
    return card


def render_poe2_build_preview(profile: Poe2BuildProfile, lang: str) -> str:
    esc = html.escape
    tr_mode = lang == "tr"
    asc_str = f" ({profile.ascendancy})" if profile.ascendancy else ""
    parts: list[str] = [
        f"<div style='font-size:16px; font-weight:700; color:#f5ecde;'>{esc(profile.name)}</div>",
        f"<div style='color:#3fb984; font-size:11.5px; margin-bottom:6px;'>"
        f"{esc(profile.class_name)}{esc(asc_str)} &bull; Min iLvl {profile.min_item_level} &bull; "
        f"Spirit {profile.total_spirit_used}/{profile.target_spirit} &bull; {len(profile.slots)} slot</div>",
    ]
    if profile.description:
        parts.append(f"<div style='color:#bfb6a8; font-size:11.5px; margin-bottom:8px;'>{esc(profile.description)}</div>")
    if profile.anoint_notable:
        emo = " + ".join(profile.anoint_emotions) if profile.anoint_emotions else "3x Distilled Emotions"
        parts.append(
            f"<div style='background:#1f1c16; border:1px solid #594622; padding:6px 8px; margin-bottom:8px; font-size:11.5px;'>"
            f"<b style='color:#ecc77d;'>Anoint:</b> <b style='color:#5fe39d;'>{esc(profile.anoint_notable)}</b> "
            f"<span style='color:#9c9286;'>({esc(emo)})</span></div>"
        )
    if profile.skill_groups:
        hdr = "Yetenek Taşları (Skill & Support Gems)" if tr_mode else "Skill Gems & Supports"
        parts.append(f"<div style='color:#cfa254; font-weight:700; font-size:12px; margin-bottom:4px;'>{hdr}</div>")
        for g in profile.skill_groups:
            sp = f" <span style='color:#ecc77d;'>[{g.spirit_cost} Spirit]</span>" if g.spirit_cost > 0 else ""
            sups = ", ".join(g.supports) if g.supports else "—"
            parts.append(
                f"<div style='font-size:11.5px; margin-bottom:3px;'>"
                f"<b style='color:#f5ecde;'>{esc(g.skill_name)}</b>{sp}: "
                f"<span style='color:#8ecae6;'>{esc(sups)}</span></div>"
            )
        parts.append("<div style='height:8px;'></div>")

    th_slot = "Slot"
    th_tgt = "Hedef Unique / Taban & Rune" if tr_mode else "Target Unique / Base & Runes"
    th_mods = "Öncelikli Statlar (Prefix / Suffix)" if tr_mode else "Priority Mods (Prefix / Suffix)"
    parts.append("<table width='100%' cellspacing='0' cellpadding='6' style='background:#161311;'>")
    parts.append(
        f"<tr style='background:#1d1916; color:#a89e92; font-size:11px;'>"
        f"<th align='left'>{th_slot}</th><th align='left'>{th_tgt}</th><th align='left'>{th_mods}</th></tr>"
    )
    for sname, st in profile.slots.items():
        slbl = poe2_slot_label(sname, lang)
        tgts: list[str] = []
        for u in st.preferred_uniques:
            tgts.append(f"<div style='color:#ecc77d;'><b>&#9733; {esc(u)}</b></div>")
        if st.target_base_types:
            tgts.append(f"<div style='color:#b5ab9e; font-size:10.5px;'>Base: {esc(', '.join(st.target_base_types))}</div>")
        if st.recommended_runes:
            tgts.append(f"<div style='color:#7cc4f5; font-size:10.5px;'>Rune: {esc(', '.join(st.recommended_runes))}</div>")
        if not tgts:
            tgts.append("<span style='color:#72685e;'>Rare Craft</span>")

        mod_bits = []
        for mp in st.mods[:5]:
            col = "#5fe39d" if mp.priority == "core" else ("#b5e3c7" if mp.priority == "high" else "#c7bfb2")
            pk = f" ({mp.affix_kind[0].upper()})" if mp.affix_kind in ("prefix", "suffix") else ""
            mod_bits.append(f"<span style='color:{col};'>{esc(mp.display_name)}{pk}</span>")
        parts.append(
            f"<tr style='font-size:11.5px;'>"
            f"<td valign='top' style='color:#f5ecde; font-weight:700; border-top:1px solid #26211d;'>{esc(slbl)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{''.join(tgts)}</td>"
            f"<td valign='top' style='border-top:1px solid #26211d;'>{', '.join(mod_bits) if mod_bits else '—'}</td>"
            f"</tr>"
        )
    parts.append("</table>")
    return "".join(parts)


# =============================================================================
# PAGE 0: POE 2 OVERVIEW, CAMPAIGN PERMANENT BONUSES & ROADMAP
# =============================================================================
def build_poe2_overview_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    inner = QWidget()
    vl = QVBoxLayout(inner)
    vl.setContentsMargins(22, 18, 22, 22)
    vl.setSpacing(14)

    hdr_row = QHBoxLayout()
    t = QLabel("Path of Exile 2 — Genel Bakış & Kampanya" if tr_mode else "Path of Exile 2 — Overview & Campaign")
    t.setObjectName("pageTitle")
    hdr_row.addWidget(t, 1)
    ref = QPushButton("Yenile" if tr_mode else "Refresh")
    ref.clicked.connect(cc._build_ui)
    hdr_row.addWidget(ref)
    vl.addLayout(hdr_row)

    b = cc.active_poe2_build
    bonuses_done = cc.progress.get_poe2_campaign_bonuses_done()
    ms_done = cc.progress.get_poe2_milestones_done()

    # KPI Row
    kpi_row = QHBoxLayout()
    kpi_row.setSpacing(12)
    kpi_row.addWidget(
        _kpi(
            "Aktif PoE 2 Build" if tr_mode else "Active PoE 2 Build",
            b.ascendancy or b.class_name if b else "—",
            b.name if b else ("Build seçilmedi" if tr_mode else "No build selected"),
            color="#3fb984",
        )
    )
    sp_used = b.total_spirit_used if b else 0
    sp_tgt = b.target_spirit if b else 100
    kpi_row.addWidget(
        _kpi(
            "Spirit Bütçesi" if tr_mode else "Spirit Budget",
            f"{sp_used} / {sp_tgt}",
            f"{cc.skill_hotkey} ile Skill Gem & Spirit aç" if tr_mode else f"Press {cc.skill_hotkey} for Skill Gems & Spirit",
            color="#f28b82" if sp_used > sp_tgt else "#ecc77d",
        )
    )
    kpi_row.addWidget(
        _kpi(
            "Kampanya Bonusları" if tr_mode else "Campaign Bonuses",
            f"{len(bonuses_done)} / {len(POE2_CAMPAIGN_BONUSES)}",
            "Kalıcı Spirit, Direnç & Pasif" if tr_mode else "Permanent Spirit, Res & Passives",
            color="#7cc4f5",
        )
    )
    kpi_row.addWidget(
        _kpi(
            "Anlık Tarama" if tr_mode else "Instant Item Eval",
            "Ctrl+C" if cc.poe2_clipboard_watch else cc.scan_hotkey,
            "Ctrl+Alt+C = tam Prefix/Suffix" if tr_mode else "Ctrl+Alt+C = exact Prefix/Suffix",
            color="#5fe39d",
        )
    )
    vl.addLayout(kpi_row)

    # Live Session Farm & Loot Stats Dashboard
    vl.addWidget(cc._build_session_stats_card())

    # Permanent Campaign Bonuses Card
    cb_card = QFrame()
    cb_card.setObjectName("card")
    cbl = QVBoxLayout(cb_card)
    cbl.setContentsMargins(14, 12, 14, 12)
    cbl.setSpacing(8)
    cb_hdr = QHBoxLayout()
    cb_t = QLabel(
        "Kalıcı Kampanya Bonusları (Atlanmaması Gereken Bosslar)"
        if tr_mode
        else "Permanent Campaign Bonuses (Do-Not-Miss Bosses)"
    )
    cb_t.setObjectName("sectionTitle")
    cb_hdr.addWidget(cb_t)
    cb_hdr.addStretch(1)
    cb_pill = QLabel(f"{len(bonuses_done)} / {len(POE2_CAMPAIGN_BONUSES)}")
    cb_pill.setObjectName("pillGreen" if len(bonuses_done) >= len(POE2_CAMPAIGN_BONUSES) else "pillGold")
    cb_hdr.addWidget(cb_pill)
    cbl.addLayout(cb_hdr)

    cb_grid = QGridLayout()
    cb_grid.setSpacing(8)
    for idx, bn in enumerate(POE2_CAMPAIGN_BONUSES):
        done = bn.id in bonuses_done
        box = QFrame()
        box.setObjectName("okCard" if done else ("accentCard" if "spirit" in bn.id else "kpiCard"))
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 7, 10, 7)
        bl.setSpacing(3)

        r = QHBoxLayout()
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        ck = QCheckBox("")
        ck.setChecked(done)
        ck.setFixedWidth(22)
        ck.toggled.connect(lambda st, bid=bn.id: _toggle_bonus(cc, bid, st))
        r.addWidget(ck, alignment=Qt.AlignmentFlag.AlignTop)
        lbl = QLabel(
            f"<span style='color:#cfa254; font-weight:700;'>[{html.escape(bn.act)}]</span> "
            f"<b style='color:#f5ecde;'>{html.escape(bn.boss_or_quest)}</b>"
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 11.5px;")
        r.addWidget(lbl, 1)
        bl.addLayout(r)

        sub = QLabel(f"{bn.zone} — {bn.reward(cc.lang)}")
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #a89e92; font-size: 10.5px; margin-left: 30px;")
        bl.addWidget(sub)
        cb_grid.addWidget(box, idx // 2, idx % 2)
    cb_grid.setColumnStretch(0, 1)
    cb_grid.setColumnStretch(1, 1)
    cbl.addLayout(cb_grid)
    vl.addWidget(cb_card)

    # Act 1 -> Waystone T15 -> Pinnacle Boss Roadmap Card
    ms_card = QFrame()
    ms_card.setObjectName("card")
    msl = QVBoxLayout(ms_card)
    msl.setContentsMargins(14, 12, 14, 12)
    msl.setSpacing(8)
    m_hdr = QHBoxLayout()
    m_t = QLabel(
        "Act 1 → Waystone T15 → Pinnacle Boss Yol Haritası"
        if tr_mode
        else "Act 1 → Waystone T15 → Pinnacle Boss Roadmap"
    )
    m_t.setObjectName("sectionTitle")
    m_hdr.addWidget(m_t)
    m_hdr.addStretch(1)
    m_pill = QLabel(f"{len(ms_done)} / {len(POE2_MILESTONES)}")
    m_pill.setObjectName("pillGreen" if len(ms_done) >= len(POE2_MILESTONES) else "pillGold")
    m_hdr.addWidget(m_pill)
    msl.addLayout(m_hdr)

    m_grid = QGridLayout()
    m_grid.setSpacing(8)
    next_found = False
    for idx, ms in enumerate(POE2_MILESTONES):
        done = ms.id in ms_done
        is_next = not done and not next_found
        if is_next:
            next_found = True
        box = QFrame()
        box.setObjectName("okCard" if done else ("accentCard" if is_next else "kpiCard"))
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 7, 10, 7)
        bl.setSpacing(3)

        r = QHBoxLayout()
        r.setContentsMargins(0, 0, 0, 0)
        r.setSpacing(8)
        ck = QCheckBox("")
        ck.setChecked(done)
        ck.setFixedWidth(22)
        ck.toggled.connect(lambda st, mid=ms.id: _toggle_poe2_ms(cc, mid, st))
        r.addWidget(ck, alignment=Qt.AlignmentFlag.AlignTop)
        lbl = QLabel(
            f"<span style='color:#3fb984; font-weight:700;'>[{html.escape(ms.stage_tag)}]</span> "
            f"<b style='color:#f5ecde;'>{html.escape(ms.title(cc.lang))}</b>"
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 11.5px;")
        r.addWidget(lbl, 1)
        bl.addLayout(r)

        act_l = QLabel(ms.action(cc.lang))
        act_l.setWordWrap(True)
        act_l.setStyleSheet("color: #a89e92; font-size: 10.5px; margin-left: 30px;")
        bl.addWidget(act_l)
        m_grid.addWidget(box, idx // 2, idx % 2)
    m_grid.setColumnStretch(0, 1)
    m_grid.setColumnStretch(1, 1)
    msl.addLayout(m_grid)
    vl.addWidget(ms_card)

    return _scroll(inner)


def _toggle_bonus(cc: ControlCenterDialog, bid: str, done: bool) -> None:
    cc.progress.set_poe2_campaign_bonus_done(bid, done)
    cc._build_ui()


def _toggle_poe2_ms(cc: ControlCenterDialog, mid: str, done: bool) -> None:
    cc.progress.set_poe2_milestone_done(mid, done)
    cc._build_ui()


# =============================================================================
# PAGE 1: POE 2 BUILDS & 4-SOURCE IMPORTER (PoB2, .build, Maxroll, Mobalytics)
# =============================================================================
def build_poe2_builds_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    page = QWidget()
    vl = QVBoxLayout(page)
    vl.setContentsMargins(22, 18, 22, 18)
    vl.setSpacing(12)

    t = QLabel("PoE 2 Buildler & PoB2 / .build Aktarım" if tr_mode else "PoE 2 Builds & PoB2 / .build Importer")
    t.setObjectName("pageTitle")
    vl.addWidget(t)

    imp_card = QFrame()
    imp_card.setObjectName("card")
    il = QVBoxLayout(imp_card)
    il.setContentsMargins(14, 12, 14, 12)
    il.setSpacing(8)

    league_slug = urllib.parse.quote((cc.poe2_league or "Standard").strip() or "Standard", safe="")
    top_bar = QHBoxLayout()
    for lbl, url in (
        ("Maxroll PoE 2", "https://maxroll.gg/poe2/build-guides"),
        ("Mobalytics PoE 2", "https://mobalytics.gg/poe-2/builds"),
        ("pobb.in", "https://pobb.in/"),
        ("PoE 2 Trade", f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}"),
    ):
        btn = QPushButton(lbl)
        btn.clicked.connect(lambda _=False, u=url: webbrowser.open(u))
        top_bar.addWidget(btn)
    top_bar.addStretch(1)

    btn_file = QPushButton("Resmi .build / XML Aktar" if tr_mode else "Import .build / XML File")
    btn_clip = QPushButton("Panodan Yapıştır ve Aktar" if tr_mode else "Paste Clipboard & Import".replace("&", "&&"))
    btn_clip.setObjectName("primaryBtn")
    top_bar.addWidget(btn_file)
    top_bar.addWidget(btn_clip)
    il.addLayout(top_bar)

    hint = QLabel(
        "Path of Building 2 (PoB2) paylaşım kodu, pobb.in linki, resmi GGG .build dosyası veya Maxroll/Mobalytics metni yapıştır:"
        if tr_mode
        else "Paste a Path of Building 2 (PoB2) export code, pobb.in URL, official GGG .build JSON, or Maxroll/Mobalytics guide text:"
    )
    hint.setWordWrap(True)
    hint.setObjectName("muted")
    il.addWidget(hint)

    inp_row = QHBoxLayout()
    paste_box = QPlainTextEdit()
    paste_box.setMaximumHeight(64)
    paste_box.setPlaceholderText(
        "PoB2 kodu (eNrt...), https://pobb.in/..., veya tarayıcıdan kopyalanan rehber metni..."
        if tr_mode
        else "PoB2 share code (eNrt...), https://pobb.in/..., or copied guide text..."
    )
    inp_row.addWidget(paste_box, 4)

    rcol = QVBoxLayout()
    name_edit = QLineEdit()
    name_edit.setPlaceholderText("İsteğe bağlı özel ad" if tr_mode else "Optional custom name")
    rcol.addWidget(name_edit)
    btn_imp = QPushButton("Build Aktar" if tr_mode else "Import Build")
    btn_imp.setObjectName("primaryBtn")
    rcol.addWidget(btn_imp)
    inp_row.addLayout(rcol, 1)
    il.addLayout(inp_row)

    status_lbl = QLabel("")
    status_lbl.setStyleSheet("color: #ecc77d; font-size: 11.5px;")
    il.addWidget(status_lbl)

    # 1-Click Bookmarklet Strip (shared localhost bridge 127.0.0.1:18444)
    bm_strip = QFrame()
    bm_strip.setObjectName("accentCard")
    bml = QHBoxLayout(bm_strip)
    bml.setContentsMargins(10, 7, 10, 7)
    bml.setSpacing(10)
    br_pill = QLabel(
        (f"127.0.0.1:{cc.bridge_port} Aktif" if tr_mode else f"127.0.0.1:{cc.bridge_port} Ready")
        if (cc.bridge_enabled or cc.bridge_running)
        else ("Köprü Kapalı" if tr_mode else "Bridge Off")
    )
    br_pill.setObjectName("pillGreen" if (cc.bridge_enabled or cc.bridge_running) else "pillGold")
    bml.addWidget(br_pill)
    bm_txt = QLabel(
        "Maxroll PoE 2 veya Mobalytics PoE 2 sekmesinden tek tıkla aktarmak için yer imini kopyala:"
        if tr_mode
        else "Send any open Maxroll PoE 2 / Mobalytics PoE 2 build tab in 1 click:"
    )
    bm_txt.setWordWrap(True)
    bm_txt.setStyleSheet("color: #ddd4c7; font-size: 11px;")
    bml.addWidget(bm_txt, 1)
    bm_btn = QPushButton("1-Tık Yer İmi Kodunu Kopyala" if tr_mode else "Copy 1-Click Bookmarklet")

    def _copy_bm() -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(generate_bookmarklet_js(cc.bridge_port))
        status_lbl.setText(
            "Yer imi kodu kopyalandı! Hem Diablo IV hem PoE 2 sayfalarında otomatik çalışır."
            if tr_mode
            else "Bookmarklet copied! Auto-detects both Diablo IV and PoE 2 build pages."
        )

    bm_btn.clicked.connect(_copy_bm)
    bml.addWidget(bm_btn)
    il.addWidget(bm_strip)
    vl.addWidget(imp_card)

    # Saved PoE 2 Builds + Preview Splitter
    splitter = QSplitter(Qt.Orientation.Horizontal)
    left_p = QWidget()
    lpl = QVBoxLayout(left_p)
    lpl.setContentsMargins(0, 0, 6, 0)
    lpl.setSpacing(6)
    sh1 = QLabel("Kayıtlı PoE 2 Build Profilleri" if tr_mode else "Saved PoE 2 Build Profiles")
    sh1.setObjectName("sectionTitle")
    lpl.addWidget(sh1)
    blist = QListWidget()
    lpl.addWidget(blist, 1)

    lbtns = QHBoxLayout()
    b_use = QPushButton("Aktif Yap" if tr_mode else "Set Active")
    b_use.setObjectName("primaryBtn")
    b_ref = QPushButton("Güncelle" if tr_mode else "Refresh")
    b_ref.setToolTip(
        "Seçili build'i orijinal kaynak URL'sinden (örn. pobb.in) yeniden çek"
        if tr_mode
        else "Re-import selected build from its saved source URL (e.g. pobb.in)"
    )
    b_yaml = QPushButton("YAML Aç" if tr_mode else "Open YAML")
    b_del = QPushButton("Sil" if tr_mode else "Delete")
    b_del.setObjectName("dangerBtn")
    lbtns.addWidget(b_use)
    lbtns.addWidget(b_ref)
    lbtns.addWidget(b_yaml)
    lbtns.addWidget(b_del)
    lpl.addLayout(lbtns)

    right_p = QWidget()
    rpl = QVBoxLayout(right_p)
    rpl.setContentsMargins(6, 0, 0, 0)
    rpl.setSpacing(6)
    rhdr = QHBoxLayout()
    sh2 = QLabel("Yetenek Taşları, Anoint & Slot Öncelikleri" if tr_mode else "Skill Gems, Anoint & Slot Targets")
    sh2.setObjectName("sectionTitle")
    rhdr.addWidget(sh2, 1)
    b_exp = QPushButton(".build Olarak PoE 2'ye Aktar" if tr_mode else "Export to PoE 2 .build")
    b_flt = QPushButton(".filter Üret (PoE 2)" if tr_mode else "Export PoE 2 .filter")
    b_flt.setObjectName("primaryBtn")
    b_flt.setToolTip(
        "Seçili build için otomatik PoE 2 Loot Filter (.filter) üretip doğrudan Documents\\My Games\\Path of Exile 2\\ klasörüne kaydeder"
        if tr_mode
        else "Generate a build-tailored PoE 2 .filter directly into Documents\\My Games\\Path of Exile 2\\"
    )
    rhdr.addWidget(b_flt)
    rhdr.addWidget(b_exp)
    rpl.addLayout(rhdr)

    preview = QTextBrowser()
    rpl.addWidget(preview, 1)

    splitter.addWidget(left_p)
    splitter.addWidget(right_p)
    splitter.setSizes([270, 560])
    vl.addWidget(splitter, 1)

    entries_box: list[tuple[Path, Poe2BuildProfile]] = []

    def _reload(select_id: str | None = None) -> None:
        blist.clear()
        entries_box.clear()
        entries_box.extend(discover_poe2_builds(cc.poe2_builds_dir))
        tid = select_id or (cc.active_poe2_build.id if cc.active_poe2_build else None)
        sel = 0
        act_tag = " [AKTİF]" if tr_mode else " [ACTIVE]"
        for i, (_p, prof) in enumerate(entries_box):
            badge = act_tag if (cc.active_poe2_build and prof.id == cc.active_poe2_build.id) else ""
            asc = f" • {prof.ascendancy}" if prof.ascendancy else ""
            blist.addItem(QListWidgetItem(f"{prof.name}{badge}\n{prof.class_name}{asc} • {len(prof.slots)} slot"))
            if tid and prof.id == tid:
                sel = i
        if entries_box:
            blist.setCurrentRow(sel)

    def _on_row(row: int) -> None:
        if 0 <= row < len(entries_box):
            preview.setHtml(render_poe2_build_preview(entries_box[row][1], cc.lang))

    active_workers: list[_Poe2ImportWorker] = []

    def _finish_import(res) -> None:
        btn_imp.setEnabled(True)
        btn_clip.setEnabled(True)
        btn_file.setEnabled(True)
        b_ref.setEnabled(True)
        if not res.success or res.profile is None:
            status_lbl.setText("Aktarım başarısız." if tr_mode else "Import failed.")
            QMessageBox.warning(cc, "PoE 2 Import", res.error or "Unknown error.")
            return
        cc.active_poe2_build = res.profile
        if cc._cb_activate_poe2_build is not None:
            try:
                cc._cb_activate_poe2_build(res.profile, False)
            except TypeError:
                cc._cb_activate_poe2_build(res.profile)
        paste_box.clear()
        name_edit.clear()
        warn_txt = f" • ⚠ {res.warnings[0]}" if res.warnings else ""
        status_lbl.setText(
            (
                f"'{res.profile.name}' aktarıldı ({res.source_kind}, {len(res.profile.slots)} slot, {len(res.profile.skill_groups)} gem)."
                if tr_mode
                else f"Imported '{res.profile.name}' ({res.source_kind}, {len(res.profile.slots)} slots, {len(res.profile.skill_groups)} skills)."
            )
            + warn_txt
        )
        _reload(select_id=res.profile.id)

    def _do_import(raw_src: str, override_name: str | None = None, source_url: str = "") -> None:
        raw_src = raw_src.strip()
        if not raw_src:
            return
        btn_imp.setEnabled(False)
        btn_clip.setEnabled(False)
        btn_file.setEnabled(False)
        b_ref.setEnabled(False)
        status_lbl.setText("Build aktarılıyor..." if tr_mode else "Importing PoE 2 build...")
        worker = _Poe2ImportWorker(
            raw_src,
            builds_dir=cc.poe2_builds_dir,
            override_name=override_name if override_name is not None else (name_edit.text().strip() or None),
            source_url=source_url,
        )
        active_workers.append(worker)

        def _on_done(res, w=worker) -> None:
            if w in active_workers:
                active_workers.remove(w)
            _finish_import(res)
            w.deleteLater()

        worker.finished_import.connect(_on_done)
        worker.start()

    def _refresh_sel() -> None:
        r = blist.currentRow()
        if 0 <= r < len(entries_box):
            prof = entries_box[r][1]
            if not prof.source_url:
                status_lbl.setText(
                    "Bu build için kayıtlı kaynak URL yok."
                    if tr_mode
                    else "No saved source URL for this build."
                )
                return
            _do_import(prof.source_url, override_name=prof.name, source_url=prof.source_url)

    def _import_clip() -> None:
        cb = QGuiApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if txt:
            paste_box.setPlainText(txt)
            _do_import(txt)

    def _import_file() -> None:
        p, _ = QFileDialog.getOpenFileName(
            cc,
            "PoE 2 .build / XML / HTML",
            str(Path.home() / "Documents"),
            "PoE 2 Builds (*.build *.json *.xml *.yaml *.yml *.html *.txt);;All Files (*)",
        )
        if p:
            _do_import(p)

    def _use_sel() -> None:
        r = blist.currentRow()
        if 0 <= r < len(entries_box):
            prof = entries_box[r][1]
            cc.active_poe2_build = prof
            if cc._cb_activate_poe2_build is not None:
                try:
                    cc._cb_activate_poe2_build(prof, False)
                except TypeError:
                    cc._cb_activate_poe2_build(prof)
            cc._build_ui()

    def _open_yaml() -> None:
        r = blist.currentRow()
        if 0 <= r < len(entries_box):
            path = entries_box[r][0]
            if sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                webbrowser.open(path.as_uri())

    def _del_sel() -> None:
        r = blist.currentRow()
        if 0 <= r < len(entries_box):
            path, prof = entries_box[r]
            ans = QMessageBox.question(
                cc,
                "Build Sil" if tr_mode else "Delete Build",
                f"'{prof.name}' silinsin mi?" if tr_mode else f"Delete '{prof.name}'?",
            )
            if ans == QMessageBox.StandardButton.Yes:
                path.unlink(missing_ok=True)
                was_active = cc.active_poe2_build is not None and cc.active_poe2_build.id == prof.id
                if cc._cb_delete_poe2_build is not None:
                    cc.active_poe2_build = cc._cb_delete_poe2_build(prof.id)
                elif was_active:
                    rem = discover_poe2_builds(cc.poe2_builds_dir)
                    cc.active_poe2_build = rem[0][1] if rem else None
                if was_active:
                    cc._build_ui()
                else:
                    _reload()
                    if not entries_box:
                        preview.clear()

    def _exp_ggg() -> None:
        r = blist.currentRow()
        prof = entries_box[r][1] if 0 <= r < len(entries_box) else cc.active_poe2_build
        if prof is None:
            return
        try:
            out = export_to_ggg_build_file(prof)
            status_lbl.setText(
                f"Resmi PoE 2 BuildPlanner klasörüne aktarıldı: {out}"
                if tr_mode
                else f"Exported to PoE 2 BuildPlanner: {out}"
            )
        except Exception as exc:
            status_lbl.setText("Dışa aktarım hatası." if tr_mode else "Export failed.")
            QMessageBox.warning(cc, "PoE 2 Export", str(exc))

    def _exp_filter() -> None:
        r = blist.currentRow()
        prof = entries_box[r][1] if 0 <= r < len(entries_box) else cc.active_poe2_build
        try:
            out_path, summary = export_poe2_loot_filter(prof, strictness="maps")
            status_lbl.setText(
                f"✓ .filter kaydedildi: {out_path.name} ({summary.rule_blocks_count} kural, {summary.target_bases_count} hedef taban) • PoE 2 → Options → Game → Item Filter → Reload!"
                if tr_mode
                else f"✓ Saved .filter: {out_path.name} ({summary.rule_blocks_count} rules, {summary.target_bases_count} target bases) • PoE 2 → Options → Game → Item Filter → Reload!"
            )
        except Exception as exc:
            status_lbl.setText("Filtre üretim hatası." if tr_mode else "Filter export failed.")
            QMessageBox.warning(cc, "PoE 2 .filter", str(exc))

    blist.currentRowChanged.connect(_on_row)
    btn_imp.clicked.connect(lambda: _do_import(paste_box.toPlainText()))
    btn_clip.clicked.connect(_import_clip)
    btn_file.clicked.connect(_import_file)
    b_use.clicked.connect(_use_sel)
    b_ref.clicked.connect(_refresh_sel)
    b_yaml.clicked.connect(_open_yaml)
    b_del.clicked.connect(_del_sel)
    b_flt.clicked.connect(_exp_filter)
    b_exp.clicked.connect(_exp_ggg)
    _reload()
    return page


# =============================================================================
# PAGE 2: POE 2 PERMANENT CRAFTING COACH, CURRENCY GUIDE & CLIPBOARD TESTER
# =============================================================================
def build_poe2_crafting_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    inner = QWidget()
    vl = QVBoxLayout(inner)
    vl.setContentsMargins(22, 18, 22, 22)
    vl.setSpacing(12)

    t = QLabel("PoE 2 Craft, Para Birimleri & Eşya Testi" if tr_mode else "PoE 2 Crafting, Currency & Item Tester")
    t.setObjectName("pageTitle")
    vl.addWidget(t)

    # Interactive Clipboard Item / Waystone Evaluator Card
    tst_card = QFrame()
    tst_card.setObjectName("accentCard")
    tl = QVBoxLayout(tst_card)
    tl.setContentsMargins(14, 12, 14, 12)
    tl.setSpacing(8)
    th = QLabel(
        "Hızlı Ctrl+C / Ctrl+Alt+C Eşya ve Waystone Değerlendirici"
        if tr_mode
        else "Instant Ctrl+C / Ctrl+Alt+C Item & Waystone Evaluator"
    )
    th.setObjectName("sectionTitle")
    tl.addWidget(th)

    row = QHBoxLayout()
    inp = QPlainTextEdit()
    inp.setMaximumHeight(110)
    inp.setPlaceholderText(
        "PoE 2 içinde bir eşya veya Waystone üzerinde Ctrl+C / Ctrl+Alt+C yapıp buraya yapıştır (oyun açıkken otomatik overlay çıkar)..."
        if tr_mode
        else "Press Ctrl+C or Ctrl+Alt+C on any PoE 2 item/Waystone and paste here (auto-pops overlay while in-game)..."
    )
    row.addWidget(inp, 1)
    out = QTextEdit()
    out.setReadOnly(True)
    out.setMaximumHeight(110)
    row.addWidget(out, 1)
    tl.addLayout(row)

    b_row = QHBoxLayout()
    b_paste = QPushButton("Panodan Oku ve Değerlendir" if tr_mode else "Evaluate Clipboard")
    b_paste.setObjectName("primaryBtn")
    b_eval = QPushButton("Kutudakini Değerlendir" if tr_mode else "Evaluate Text")
    b_equip = QPushButton("Takılı Olarak Kaydet" if tr_mode else "Mark Equipped")
    b_equip.setToolTip(
        "Bu eşyayı takılı ekipman listesine kaydet — sonraki düşen eşyalarda ↑ Yükseltme kıyası yapılır"
        if tr_mode
        else "Save this item to your PoE 2 Equipped Gear Ledger for live ↑ UPGRADE comparisons"
    )
    b_trade = QPushButton("PoE 2 Trade'de Ara" if tr_mode else "Search on PoE 2 Trade")
    b_row.addWidget(b_paste)
    b_row.addWidget(b_eval)
    b_row.addWidget(b_equip)
    b_row.addWidget(b_trade)
    b_row.addStretch(1)
    tl.addLayout(b_row)

    league_slug = urllib.parse.quote((cc.poe2_league or "Standard").strip() or "Standard", safe="")
    last_url: list[str] = [f"https://www.pathofexile.com/trade2/search/poe2/{league_slug}"]
    last_item_box: list = [None]

    def _run_eval(raw: str) -> None:
        raw = raw.strip()
        if not is_poe2_clipboard_text(raw):
            out.setPlainText(
                "Geçerli bir PoE 2 Ctrl+C metni bulunamadı ('Item Class:' ve 'Rarity:' beklenir)."
                if tr_mode
                else "Not a valid PoE 2 Ctrl+C item text (expected 'Item Class:' and 'Rarity:')."
            )
            return
        it = parse_poe2_clipboard(raw)
        last_item_box[0] = it
        eq_ref = None
        if cc.active_poe2_build is not None and not it.is_waystone:
            eq_recs = cc.poe2_ledger.get_equipped_list(
                cc.active_poe2_build.id, it.slot, character=cc.poe2_character
            )
            if eq_recs:
                eq_ref = eq_recs[0].item
        ev = evaluate_poe2_item(
            it,
            build=cc.active_poe2_build,
            lang=cc.lang,
            league=cc.poe2_league,
            equipped_item=eq_ref,
        )
        if ev.trade_search_url:
            last_url[0] = ev.trade_search_url
        lines = [f"[{ev.verdict}] {it.name} ({it.base_type or it.item_class})", ev.headline]
        if ev.upgrade_comparison is not None:
            lines.append(f"[{ev.upgrade_comparison.status}] {ev.upgrade_comparison.summary}")
        if it.prefixes_count is not None and it.suffixes_count is not None and it.max_affixes_per_side > 0:
            lines.append(f"Prefix: {it.prefixes_count}/{it.max_affixes_per_side} | Suffix: {it.suffixes_count}/{it.max_affixes_per_side}")
        if ev.trade_alert:
            lines.append(f"★ {ev.trade_alert.headline}: {ev.trade_alert.reason}")
        if ev.waystone_report:
            lines.append(ev.waystone_report.summary)
            for dm in ev.waystone_report.dangerous_mods:
                lines.append(f"  ! {dm}")
            lines.append(ev.waystone_report.recommendation)
        for st in ev.craft_steps:
            lines.append(f"→ [{st.action} / {st.currency}] {st.instruction}")
        if ev.verdict in ("SALVAGE_BENCH", "DISENCHANT", "VENDOR") and ev.salvage_tip:
            lines.append(ev.salvage_tip)
        out.setPlainText("\n".join(lines))

    def _mark_equipped() -> None:
        raw = inp.toPlainText().strip()
        it = last_item_box[0]
        if it is None and is_poe2_clipboard_text(raw):
            it = parse_poe2_clipboard(raw)
        if it is None or it.is_waystone or it.slot in ("unknown", "currency", "gem"):
            out.setPlainText(
                "Önce geçerli bir PoE 2 ekipman eşyası yapıştırıp değerlendir."
                if tr_mode
                else "Paste & evaluate a valid PoE 2 gear item first."
            )
            return
        bid = cc.active_poe2_build.id if cc.active_poe2_build else "default"
        sub = cc.poe2_ledger.set_equipped(bid, it, character=cc.poe2_character)
        out.append(
            f"\n✓ Takılı olarak kaydedildi: [{sub}] {it.name} ({cc.poe2_character})"
            if tr_mode
            else f"\n✓ Saved as equipped: [{sub}] {it.name} ({cc.poe2_character})"
        )

    def _paste_eval() -> None:
        cb = QGuiApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        inp.setPlainText(txt)
        _run_eval(txt)

    b_paste.clicked.connect(_paste_eval)
    b_eval.clicked.connect(lambda: _run_eval(inp.toPlainText()))
    b_equip.clicked.connect(_mark_equipped)
    b_trade.clicked.connect(lambda: webbrowser.open(last_url[0]))
    vl.addWidget(tst_card)

    # Build-Aware Native PoE 2 .filter Generator Card
    flt_card = QFrame()
    flt_card.setObjectName("okCard")
    fl = QVBoxLayout(flt_card)
    fl.setContentsMargins(14, 12, 14, 12)
    fl.setSpacing(8)
    fh = QLabel(
        "Build'e Özel Otomatik PoE 2 Loot Filter (.filter) Üreticisi"
        if tr_mode
        else "Build-Aware Path of Exile 2 Native Loot Filter (.filter) Generator"
    )
    fh.setObjectName("sectionTitle")
    fl.addWidget(fh)

    active_b = cc.active_poe2_build
    b_label = active_b.name if active_b else ("Genel PoE 2 Profili" if tr_mode else "Generic PoE 2 Profile")
    flt_desc = QLabel(
        f"Aktif Build: <b>{html.escape(b_label)}</b> — Yere düşen çöp eşyaları oyun içinde otomatik gizler; "
        f"build'inin hedef taban eşyalarını, silah sınıflarını, Anoint Distilled Emotion'larını, Waystone katmanlarını ve Salvage Bench eşyalarını "
        f"doğrudan yerde parlak vurgular (Ctrl+C ihtiyacını %90 azaltır)."
        if tr_mode
        else f"Active Build: <b>{html.escape(b_label)}</b> — Automatically hides off-build clutter on the ground and highlights "
        f"your target base types, weapon classes, target Anoint Distilled Emotions, tiered Waystones & Salvage Bench items natively in-game "
        f"(cuts manual Ctrl+C checks by ~90%)."
    )
    flt_desc.setWordWrap(True)
    flt_desc.setStyleSheet("color: #ddd4c7; font-size: 11.5px;")
    fl.addWidget(flt_desc)

    f_ctrl = QHBoxLayout()
    f_ctrl.setSpacing(10)
    f_ctrl.addWidget(QLabel("Sıkılık:" if tr_mode else "Strictness:"))
    strict_cb = QComboBox()
    strict_cb.addItem("Kampanya (Act 1–Cruel)" if tr_mode else "Leveling (Act 1–Cruel)", "leveling")
    strict_cb.addItem("Haritalar T1–T14 (Önerilen)" if tr_mode else "Maps T1–T14 (Recommended)", "maps")
    strict_cb.addItem("Endgame T15+ (Sıkı)" if tr_mode else "Endgame T15+ (Strict)", "endgame")
    strict_cb.setCurrentIndex(1)
    f_ctrl.addWidget(strict_cb)

    salvage_chk = QCheckBox(
        "Salvage Bench (Kalite/Soket) eşyalarını vurgula"
        if tr_mode
        else "Highlight Salvage Bench (Sockets/Quality) gear"
    )
    salvage_chk.setChecked(True)
    f_ctrl.addWidget(salvage_chk)
    f_ctrl.addStretch(1)
    fl.addLayout(f_ctrl)

    f_btns = QHBoxLayout()
    b_save_flt = QPushButton("PoE 2 Klasörüne Kaydet (.filter)" if tr_mode else "Save to PoE 2 Folder (.filter)")
    b_save_flt.setObjectName("primaryBtn")
    b_prev_flt = QPushButton("Filtreyi Önizle" if tr_mode else "Preview Filter")
    b_open_fdir = QPushButton("PoE 2 Filtre Klasörünü Aç" if tr_mode else "Open PoE 2 Filter Folder")
    f_btns.addWidget(b_save_flt)
    f_btns.addWidget(b_prev_flt)
    f_btns.addWidget(b_open_fdir)
    f_btns.addStretch(1)
    fl.addLayout(f_btns)

    flt_status = QLabel(
        f"Hedef klasör: {get_poe2_filters_dir()} • Kaydettikten sonra PoE 2 → Options → Game → Item Filter → Reload."
        if tr_mode
        else f"Target folder: {get_poe2_filters_dir()} • After saving, open PoE 2 → Options → Game → Item Filter → Select & Reload."
    )
    flt_status.setWordWrap(True)
    flt_status.setStyleSheet("color: #8ee6b3; font-size: 11px;")
    fl.addWidget(flt_status)

    flt_preview = QPlainTextEdit()
    flt_preview.setReadOnly(True)
    flt_preview.setMaximumHeight(165)
    flt_preview.setVisible(False)
    fl.addWidget(flt_preview)

    def _save_poe2_filter() -> None:
        st_val = strict_cb.currentData() or "maps"
        try:
            out_path, summary = export_poe2_loot_filter(
                cc.active_poe2_build,
                strictness=st_val,
                include_salvage_bench=salvage_chk.isChecked(),
            )
            flt_status.setText(
                f"✓ Kaydedildi: {out_path} ({summary.rule_blocks_count} kural, {summary.target_bases_count} hedef taban, "
                f"sınıflar: {', '.join(summary.active_classes) or 'Tümü'}) • PoE 2 → Options → Game → Item Filter → Reload!"
                if tr_mode
                else f"✓ Saved: {out_path} ({summary.rule_blocks_count} rules, {summary.target_bases_count} target bases, "
                f"classes: {', '.join(summary.active_classes) or 'All'}) • PoE 2 → Options → Game → Item Filter → Reload!"
            )
        except Exception as exc:
            flt_status.setText(f"Hata: {exc}" if tr_mode else f"Error: {exc}")

    def _toggle_preview_filter() -> None:
        if flt_preview.isVisible():
            flt_preview.setVisible(False)
            b_prev_flt.setText("Filtreyi Önizle" if tr_mode else "Preview Filter")
            return
        st_val = strict_cb.currentData() or "maps"
        txt, summary = generate_poe2_loot_filter(
            cc.active_poe2_build,
            strictness=st_val,
            include_salvage_bench=salvage_chk.isChecked(),
        )
        flt_preview.setPlainText(txt)
        flt_preview.setVisible(True)
        b_prev_flt.setText("Önizlemeyi Gizle" if tr_mode else "Hide Preview")
        flt_status.setText(
            f"Önizleme hazır: {summary.rule_blocks_count} kural bloğu ({summary.strictness.upper()}), {summary.target_bases_count} build hedef tabanı."
            if tr_mode
            else f"Preview ready: {summary.rule_blocks_count} rule blocks ({summary.strictness.upper()}), {summary.target_bases_count} build target bases."
        )

    def _open_poe2_filter_dir() -> None:
        fdir = get_poe2_filters_dir()
        fdir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(fdir))  # type: ignore[attr-defined]
        else:
            webbrowser.open(fdir.as_uri())

    b_save_flt.clicked.connect(_save_poe2_filter)
    b_prev_flt.clicked.connect(_toggle_preview_filter)
    b_open_fdir.clicked.connect(_open_poe2_filter_dir)
    vl.addWidget(flt_card)

    # Permanent Crafting & Currency Guide
    sh = QLabel(
        "PoE 2 Kalıcı Craft & Para Birimleri Rehberi (Scouring Yok!)"
        if tr_mode
        else "PoE 2 Permanent Crafting & Currency Guide (No Scouring Orbs!)"
    )
    sh.setObjectName("sectionTitle")
    vl.addWidget(sh)

    tier_map = {
        "basic": ("TEMEL" if tr_mode else "CORE", "card"),
        "socket": ("SOKET & RUNE" if tr_mode else "SOCKETS & RUNES", "okCard"),
        "special": ("ANOINT & DELIRIUM", "accentCard"),
        "endgame": ("ENDGAME CRAFT", "warnCard"),
    }
    for entry in POE2_CURRENCY_GUIDE:
        tag, obj = tier_map.get(entry.tier, ("INFO", "card"))
        c = QFrame()
        c.setObjectName(obj)
        cl = QVBoxLayout(c)
        cl.setContentsMargins(14, 9, 14, 9)
        lbl = QLabel(
            f"<span style='color:#cfa254; font-weight:700;'>[{tag}]</span> "
            f"<b style='color:#f5ecde;'>{html.escape(entry.name)}</b><br>"
            f"<span style='color:#ddd4c7; font-size:11.5px;'>{html.escape(entry.use(cc.lang))}</span>"
        )
        lbl.setWordWrap(True)
        cl.addWidget(lbl)
        vl.addWidget(c)

    vl.addStretch(1)
    return _scroll(inner)


# =============================================================================
# PAGE 3: POE 2 SURVIVAL CAPS (75% ELE + CHAOS), SPIRIT & ATTRIBUTES
# =============================================================================
def build_poe2_survival_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    page = QWidget()
    vl = QVBoxLayout(page)
    vl.setContentsMargins(22, 18, 22, 18)
    vl.setSpacing(12)

    t = QLabel("PoE 2 Direnç (%75 + Chaos), Spirit & Attribute Kontrolü" if tr_mode else "PoE 2 Survival Caps (75% + Chaos), Spirit & Attributes")
    t.setObjectName("pageTitle")
    vl.addWidget(t)

    b = cc.active_poe2_build
    cols = QHBoxLayout()
    cols.setSpacing(14)

    # Left: Cap inputs + live check
    cap_card = QFrame()
    cap_card.setObjectName("card")
    cl = QVBoxLayout(cap_card)
    cl.setContentsMargins(14, 12, 14, 12)
    cl.setSpacing(8)
    sh = QLabel("Karakter Değerlerin ('C' Paneli)" if tr_mode else "Character Sheet Values ('C' Panel)")
    sh.setObjectName("sectionTitle")
    cl.addWidget(sh)

    grid = QGridLayout()
    grid.setSpacing(6)

    def _sp(lo: float, hi: float, val: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(0)
        s.setValue(val)
        return s

    def _isp(lo: int, hi: int, val: int) -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(val)
        return s

    saved_stats = cc.progress.get_poe2_survival_stats(cc.poe2_character)
    sp_fire = _sp(-60, 90, saved_stats.get("fire_res", 75))
    sp_cold = _sp(-60, 90, saved_stats.get("cold_res", 62))
    sp_light = _sp(-60, 90, saved_stats.get("lightning_res", 75))
    sp_chaos = _sp(-60, 90, saved_stats.get("chaos_res", 15))
    sp_spirit_avail = _isp(0, 600, int(saved_stats.get("spirit_avail", b.target_spirit if b else 100)))
    sp_spirit_used = _isp(0, 600, int(saved_stats.get("spirit_used", b.total_spirit_used if b else 90)))
    sp_str = _isp(0, 1000, int(saved_stats.get("str_have", b.target_str if b else 50)))
    sp_dex = _isp(0, 1000, int(saved_stats.get("dex_have", b.target_dex if b else 150)))
    sp_int = _isp(0, 1000, int(saved_stats.get("int_have", b.target_int if b else 80)))

    rows = [
        ("Ateş (Fire) Direnci % (Sınır %75):" if tr_mode else "Fire Resistance % (Cap 75%):", sp_fire),
        ("Buz (Cold) Direnci % (Sınır %75):" if tr_mode else "Cold Resistance % (Cap 75%):", sp_cold),
        ("Yıldırım (Lightning) % (Sınır %75):" if tr_mode else "Lightning Resistance % (Cap 75%):", sp_light),
        ("Chaos Direnci % (Hedef %40–%75):" if tr_mode else "Chaos Resistance % (Target 40–75%):", sp_chaos),
        ("Mevcut Maksimum Spirit:" if tr_mode else "Available Max Spirit:", sp_spirit_avail),
        ("Kullanılan Spirit (Aura/Herald):" if tr_mode else "Reserved Spirit (Auras/Heralds):", sp_spirit_used),
        ("Strength (STR):" if tr_mode else "Strength (STR):", sp_str),
        ("Dexterity (DEX):" if tr_mode else "Dexterity (DEX):", sp_dex),
        ("Intelligence (INT):" if tr_mode else "Intelligence (INT):", sp_int),
    ]
    for i, (lbl, wdg) in enumerate(rows):
        grid.addWidget(QLabel(lbl), i, 0)
        grid.addWidget(wdg, i, 1)
    cl.addLayout(grid)

    btn_row_c = QHBoxLayout()
    btn_chk = QPushButton("Limitleri Kontrol Et & Kaydet" if tr_mode else "Check & Save Survival Caps")
    btn_chk.setObjectName("primaryBtn")
    btn_from_gear = QPushButton("Kayıtlı Ekipmandan Doldur" if tr_mode else "Fill From Equipped Gear")
    btn_row_c.addWidget(btn_chk)
    btn_row_c.addWidget(btn_from_gear)
    cl.addLayout(btn_row_c)
    cl.addStretch(1)
    cols.addWidget(cap_card, 1)

    # Right: Recommendations Output + Equipped Gear Audit
    out_card = QFrame()
    out_card.setObjectName("card")
    ol = QVBoxLayout(out_card)
    ol.setContentsMargins(14, 12, 14, 12)
    ol.setSpacing(8)
    sh2 = QLabel("Analiz, Çözüm Önerileri & Ekipman Denetimi" if tr_mode else "Survival Audit, Fixes & Equipped Gear Audit")
    sh2.setObjectName("sectionTitle")
    ol.addWidget(sh2)
    cap_out = QTextEdit()
    cap_out.setReadOnly(True)
    ol.addWidget(cap_out, 1)

    def _run(save_stats: bool = False) -> None:
        if save_stats:
            cc.progress.set_poe2_survival_stats(
                {
                    "fire_res": sp_fire.value(),
                    "cold_res": sp_cold.value(),
                    "lightning_res": sp_light.value(),
                    "chaos_res": sp_chaos.value(),
                    "spirit_avail": sp_spirit_avail.value(),
                    "spirit_used": sp_spirit_used.value(),
                    "str_have": sp_str.value(),
                    "dex_have": sp_dex.value(),
                    "int_have": sp_int.value(),
                },
                character=cc.poe2_character,
            )
        rep = check_poe2_survival_caps(
            fire_res=sp_fire.value(),
            cold_res=sp_cold.value(),
            lightning_res=sp_light.value(),
            chaos_res=sp_chaos.value(),
            spirit_used=sp_spirit_used.value(),
            spirit_avail=sp_spirit_avail.value(),
            str_have=sp_str.value(),
            dex_have=sp_dex.value(),
            int_have=sp_int.value(),
            target_str=b.target_str if b else 0,
            target_dex=b.target_dex if b else 0,
            target_int=b.target_int if b else 0,
            lang=cc.lang,
        )
        hdr = "=== Path of Exile 2 Hayatta Kalma Raporu ===" if tr_mode else "=== Path of Exile 2 Survival Audit ==="
        lines = [
            hdr,
            f"Ele Res: F {sp_fire.value():.0f}% | C {sp_cold.value():.0f}% | L {sp_light.value():.0f}% | Chaos: {sp_chaos.value():.0f}%",
            f"Spirit: {sp_spirit_used.value()} / {sp_spirit_avail.value()}  •  STR {sp_str.value()} / DEX {sp_dex.value()} / INT {sp_int.value()}",
            "",
        ]
        for r in rep.recommendations:
            lines.append(f"• {r}")
        audit = audit_poe2_character(b, cc.poe2_ledger, character=cc.poe2_character, lang=cc.lang)
        lines.append("")
        lines.append(
            f"=== Takılı Ekipman Denetimi ({audit.equipped_count} kayıtlı • {cc.poe2_character}) ==="
            if tr_mode
            else f"=== Equipped Gear Audit ({audit.equipped_count} recorded • {cc.poe2_character}) ==="
        )
        for f_txt in audit.findings:
            lines.append(f"• {f_txt}")
        cap_out.setPlainText("\n".join(lines))

    def _fill_from_gear() -> None:
        bid = b.id if b else "default"
        tot = cc.poe2_ledger.aggregate_gear_totals(bid, character=cc.poe2_character)
        # Apply -60% campaign penalty baseline + 10% permanent act res bonuses estimate when filling raw gear totals
        sp_fire.setValue(max(-60.0, min(90.0, tot["fire_res"] - 50.0)))
        sp_cold.setValue(max(-60.0, min(90.0, tot["cold_res"] - 50.0)))
        sp_light.setValue(max(-60.0, min(90.0, tot["lightning_res"] - 50.0)))
        sp_chaos.setValue(max(-60.0, min(90.0, tot["chaos_res"])))
        sp_spirit_avail.setValue(min(600, int(100 + tot["spirit_gear"])))
        _run(save_stats=True)

    btn_chk.clicked.connect(lambda: _run(save_stats=True))
    btn_from_gear.clicked.connect(_fill_from_gear)
    _run(save_stats=False)
    cols.addWidget(out_card, 1)
    vl.addLayout(cols, 1)
    return page


# =============================================================================
# PAGE 4: POE 2 PINNACLE BOSS LADDER & GLOSSARY
# =============================================================================
def build_poe2_guides_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    page = QWidget()
    vl = QVBoxLayout(page)
    vl.setContentsMargins(22, 18, 22, 18)
    vl.setSpacing(12)

    t = QLabel("PoE 2 Pinnacle Bosslar & Terimler Sözlüğü" if tr_mode else "PoE 2 Pinnacle Boss Ladder & Glossary")
    t.setObjectName("pageTitle")
    vl.addWidget(t)

    tabs = QTabWidget()

    # Sub-tab 1: Boss Ladder
    b_in = QWidget()
    bl = QVBoxLayout(b_in)
    bl.setContentsMargins(14, 14, 14, 14)
    bl.setSpacing(10)
    rew_lbl = "Önemli Ödüller:" if tr_mode else "Key Drops:"
    for row in POE2_BOSS_LADDER:
        c = QFrame()
        c.setObjectName("card")
        cl = QVBoxLayout(c)
        cl.setContentsMargins(14, 10, 14, 10)
        lbl = QLabel(
            f"<b style='color:#7cc4f5;'>{html.escape(row.mechanic)}</b> &rarr; "
            f"<b style='color:#ecc77d;'>{html.escape(row.fragment)}</b> &rarr; "
            f"<b style='color:#f28b82;'>{html.escape(row.boss)}</b><br>"
            f"<span style='color:#a89e92; font-size:11.5px;'>{rew_lbl} {html.escape(row.rewards(cc.lang))}</span>"
        )
        lbl.setWordWrap(True)
        cl.addWidget(lbl)
        bl.addWidget(c)
    bl.addStretch(1)
    tabs.addTab(_scroll(b_in), "Pinnacle Boss & Atlas" if tr_mode else "Pinnacle Boss Ladder")

    # Sub-tab 2: Searchable Glossary
    g_in = QWidget()
    gl = QVBoxLayout(g_in)
    gl.setContentsMargins(14, 14, 14, 14)
    gl.setSpacing(8)
    search = QLineEdit()
    search.setPlaceholderText(
        "Terim ara (örn: Prefix, Spirit, Waystone, Omen, Soul Core, Anoint, Honour)..."
        if tr_mode
        else "Search terms (e.g. Prefix, Spirit, Waystone, Omen, Soul Core, Anoint, Honour)..."
    )
    gl.addWidget(search)
    view = QTextBrowser()
    gl.addWidget(view, 1)

    def _filt(q: str) -> None:
        ql = q.strip().lower()
        blocks = []
        for entry in POE2_GLOSSARY:
            txt = entry.text(cc.lang)
            if ql and ql not in entry.term.lower() and ql not in txt.lower():
                continue
            blocks.append(
                f"<div style='margin-bottom:10px; padding-bottom:8px; border-bottom:1px solid #26211d;'>"
                f"<b style='color:#3fb984; font-size:13px;'>{html.escape(entry.term)}</b><br>"
                f"<span style='color:#d9d0c4; font-size:12px;'>{html.escape(txt)}</span></div>"
            )
        if not blocks:
            blocks.append("<span style='color:#8f857a;'>Eşleşen terim yok.</span>" if tr_mode else "<span style='color:#8f857a;'>No matching terms.</span>")
        view.setHtml("".join(blocks))

    search.textChanged.connect(_filt)
    _filt("")
    tabs.addTab(g_in, "PoE 2 Terimler Sözlüğü" if tr_mode else "PoE 2 Glossary")

    vl.addWidget(tabs, 1)
    return page


# =============================================================================
# PAGE 5: POE 2 & SANCTUMFORGE SHARED SETTINGS
# =============================================================================
def build_poe2_settings_page(cc: ControlCenterDialog) -> QWidget:
    tr_mode = cc.lang == "tr"
    inner = QWidget()
    vl = QVBoxLayout(inner)
    vl.setContentsMargins(22, 18, 22, 22)
    vl.setSpacing(14)

    t = QLabel("SanctumForge Ayarları (Path of Exile 2 Modu)" if tr_mode else "SanctumForge Settings (Path of Exile 2 Mode)")
    t.setObjectName("pageTitle")
    vl.addWidget(t)

    # Card 1: Game Mode & Language
    c1 = QFrame()
    c1.setObjectName("card")
    c1l = QVBoxLayout(c1)
    c1l.setContentsMargins(16, 14, 16, 14)
    c1l.setSpacing(10)
    sh1 = QLabel("Oyun Modu ve Koç Dili" if tr_mode else "Game Mode & Coach Language")
    sh1.setObjectName("sectionTitle")
    c1l.addWidget(sh1)

    mrow = QHBoxLayout()
    mrow.addWidget(QLabel("Aktif Oyun Modu:" if tr_mode else "Active Game Mode:"))
    mode_cb = QComboBox()
    mode_cb.addItem("Otomatik (Diablo IV / PoE 2 Algıla)" if tr_mode else "Auto-Detect Foreground Game", "auto")
    mode_cb.addItem("Diablo IV", "d4")
    mode_cb.addItem("Path of Exile 2", "poe2")
    idx_map = {"auto": 0, "d4": 1, "poe2": 2}
    mode_cb.setCurrentIndex(idx_map.get(cc.game_mode, 0))
    mode_cb.currentIndexChanged.connect(lambda _i: cc._switch_game_mode(str(mode_cb.currentData())))
    mrow.addWidget(mode_cb)
    mrow.addStretch(1)
    c1l.addLayout(mrow)

    lrow = QHBoxLayout()
    lrow.addWidget(QLabel("Koç Dili:" if tr_mode else "Coach Language:"))
    b_tr = QPushButton("Türkçe")
    b_tr.setObjectName("primaryBtn" if cc.lang == "tr" else "")
    b_tr.clicked.connect(lambda: cc._switch_language("tr"))
    b_en = QPushButton("English")
    b_en.setObjectName("primaryBtn" if cc.lang == "en" else "")
    b_en.clicked.connect(lambda: cc._switch_language("en"))
    lrow.addWidget(b_tr)
    lrow.addWidget(b_en)
    lrow.addStretch(1)
    c1l.addLayout(lrow)
    vl.addWidget(c1)

    # Card 2: PoE 2 Clipboard Watcher & League
    c2 = QFrame()
    c2.setObjectName("card")
    c2l = QVBoxLayout(c2)
    c2l.setContentsMargins(16, 14, 16, 14)
    c2l.setSpacing(10)
    sh2 = QLabel("PoE 2 Pano İzleyici & Ticaret Ayarları" if tr_mode else "PoE 2 Clipboard Watcher & Trade")
    sh2.setObjectName("sectionTitle")
    c2l.addWidget(sh2)

    cb_watch = QCheckBox(
        "Pasif Ctrl+C / Ctrl+Alt+C Pano İzleyici (<5 ms anlık kart, sıfır otomasyon — %100 GGG ToS güvenli)"
        if tr_mode
        else "Passive Ctrl+C / Ctrl+Alt+C Clipboard Watcher (<5 ms instant card, zero automation — 100% GGG ToS-safe)"
    )
    cb_watch.setChecked(cc.poe2_clipboard_watch)
    cb_watch.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_poe2_watch, v, "poe2_clipboard_watch"))
    c2l.addWidget(cb_watch)

    cb_fg = QCheckBox(
        "Yalnızca Path of Exile 2 penceresi öndeyken otomatik tarama yap"
        if tr_mode
        else "Only auto-evaluate clipboard when Path of Exile 2 is the active foreground window"
    )
    cb_fg.setChecked(cc.diablo_only)
    cb_fg.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_diablo_only, v, "diablo_only"))
    c2l.addWidget(cb_fg)

    cb_man = QCheckBox(
        f"Kartı manuel kapat ({cc.scan_hotkey} ile aç/kapat; otomatik gizlenmez)"
        if tr_mode
        else f"Manual card dismiss (press {cc.scan_hotkey} to hide; disables auto-hide timer)"
    )
    cb_man.setChecked(cc.overlay_manual_dismiss)
    cb_man.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_overlay_manual_dismiss, v, "overlay_manual_dismiss"))
    c2l.addWidget(cb_man)

    cb_m2 = QCheckBox(
        f"Yardımcı pencereleri ({cc.skill_hotkey} / {cc.paragon_hotkey} / Kontrol Merkezi) 2. Monitörde aç"
        if tr_mode
        else f"Pin helper windows ({cc.skill_hotkey} / {cc.paragon_hotkey} / Control Center) to Monitor 2"
    )
    cb_m2.setChecked(cc.prefer_secondary_monitor)
    cb_m2.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_prefer_secondary_monitor, v, "prefer_secondary_monitor"))
    c2l.addWidget(cb_m2)

    cb_hud = QCheckBox(
        "Oyun üstü ince 1-satır Mini Durum Şeridi (Monitör 1)"
        if tr_mode
        else "Show thin 1-line In-Game Mini Status Strip (Monitor 1)"
    )
    cb_hud.setChecked(cc.show_mini_hud)
    cb_hud.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_show_mini_hud, v, "show_mini_hud"))
    c2l.addWidget(cb_hud)

    cb_snd = QCheckBox(
        "Değerli eşya / Tehlikeli Waystone için hafif uyarı sesi çal"
        if tr_mode
        else "Play gentle alert chime on valuable drops & Deadly Waystones"
    )
    cb_snd.setChecked(cc.triage_sound)
    cb_snd.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_triage_sound, v, "triage_sound"))
    c2l.addWidget(cb_snd)

    cb_br = QCheckBox(
        f"1-Tık Tarayıcı Yer İmi Köprüsü (127.0.0.1:{cc.bridge_port})"
        if tr_mode
        else f"1-Click Browser Bookmarklet Bridge (127.0.0.1:{cc.bridge_port})"
    )
    cb_br.setChecked(cc.bridge_enabled)
    cb_br.toggled.connect(lambda v: cc._call_opt(cc._cb_toggle_bridge, v, "bridge_enabled"))
    c2l.addWidget(cb_br)

    cb_auto = QCheckBox("Windows açılışında sessiz başlat" if tr_mode else "Start quietly with Windows")
    cb_auto.setChecked(is_autostart_enabled())
    cb_auto.toggled.connect(cc._on_autostart_toggle)
    c2l.addWidget(cb_auto)

    lg_row = QHBoxLayout()
    lg_row.addWidget(QLabel("PoE 2 Trade Ligi:" if tr_mode else "PoE 2 Trade League:"))
    lg_ed = QLineEdit(cc.poe2_league)
    lg_ed.setMaximumWidth(220)
    lg_btn = QPushButton("Kaydet" if tr_mode else "Save")
    lg_status = QLabel("")
    lg_status.setStyleSheet("color: #5fe39d; font-size: 11px;")

    def _save_lg() -> None:
        val = lg_ed.text().strip() or "Standard"
        cc.poe2_league = val
        if cc._cb_set_poe2_league is not None:
            cc._cb_set_poe2_league(val)
        lg_status.setText(f"✓ Kaydedildi ({val})" if tr_mode else f"✓ Saved ({val})")

    lg_btn.clicked.connect(_save_lg)
    lg_row.addWidget(lg_ed)
    lg_row.addWidget(lg_btn)
    lg_row.addWidget(lg_status)
    lg_row.addStretch(1)

    b_data = QPushButton("Veri Klasörünü Aç" if tr_mode else "Open Data Folder")

    def _open_data_dir() -> None:
        from d4companion.paths import get_runtime_root

        p = get_runtime_root()
        p.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            webbrowser.open(p.as_uri())

    b_data.clicked.connect(_open_data_dir)
    lg_row.addWidget(b_data)
    c2l.addLayout(lg_row)
    vl.addWidget(c2)

    # Card 3: Live PoE 2 Hotkeys Editor & Summary
    c3 = QFrame()
    c3.setObjectName("card")
    c3l = QVBoxLayout(c3)
    c3l.setContentsMargins(16, 14, 16, 14)
    c3l.setSpacing(8)
    sh3 = QLabel("Path of Exile 2 Kısayolları (Canlı Özelleştirilebilir)" if tr_mode else "Path of Exile 2 Hotkeys (Live Customizable)")
    sh3.setObjectName("sectionTitle")
    c3l.addWidget(sh3)
    hk = QLabel(
        f"<b>Ctrl+C</b>: Hızlı eşya / Waystone değerlendir  •  "
        f"<b>Ctrl+Alt+C</b>: Tam Prefix/Suffix & Mod Tier (T1–T10)  •  "
        f"<b>{html.escape(cc.scan_hotkey)}</b>: Panodakini Aç/Kapat  •  "
        f"<b>{html.escape(cc.triage_hotkey)}</b>: Takılı Kaydet (↑ Kıyas)  •  "
        f"<b>{html.escape(cc.skill_hotkey)}</b>: Gem & Spirit  •  "
        f"<b>{html.escape(cc.paragon_hotkey)}</b>: Pasif & Atlas  •  "
        f"<b>{html.escape(cc.next_skill_hotkey)}</b>: +1 Seviye Adımı  •  "
        f"<b>{html.escape(cc.trade_hotkey)}</b>: Akıllı Ticaret (trade2)"
        if tr_mode
        else f"<b>Ctrl+C</b>: Instant item / Waystone eval  •  "
        f"<b>Ctrl+Alt+C</b>: Exact Prefix/Suffix & Mod Tiers (T1–T10)  •  "
        f"<b>{html.escape(cc.scan_hotkey)}</b>: Re-eval / Dismiss  •  "
        f"<b>{html.escape(cc.triage_hotkey)}</b>: Mark Equipped (↑ Compare)  •  "
        f"<b>{html.escape(cc.skill_hotkey)}</b>: Gems & Spirit  •  "
        f"<b>{html.escape(cc.paragon_hotkey)}</b>: Passives & Atlas  •  "
        f"<b>{html.escape(cc.next_skill_hotkey)}</b>: +1 Leveling Step  •  "
        f"<b>{html.escape(cc.trade_hotkey)}</b>: Smart Trade (trade2)"
    )
    hk.setWordWrap(True)
    c3l.addWidget(hk)

    if cc._cb_update_hotkeys is not None:
        hk_grid = QGridLayout()
        hk_grid.setSpacing(8)
        hk_edits: dict[str, QLineEdit] = {}
        fields = (
            ("scan", "Pano / Kart Kapat:" if tr_mode else "Eval / Dismiss:", cc.scan_hotkey),
            ("triage", "Takılı Kaydet:" if tr_mode else "Mark Equipped:", cc.triage_hotkey),
            ("skills", "Gem & Spirit Paneli:" if tr_mode else "Gems & Spirit Helper:", cc.skill_hotkey),
            ("paragon", "Pasif & Atlas Paneli:" if tr_mode else "Passives & Atlas Helper:", cc.paragon_hotkey),
            ("next_skill", "+1 Adım İşaretle:" if tr_mode else "+1 Leveling Step:", cc.next_skill_hotkey),
            ("trade", "Akıllı Ticaret:" if tr_mode else "Smart Trade Search:", cc.trade_hotkey),
        )
        for idx, (fkey, flbl, fval) in enumerate(fields):
            r, col = divmod(idx, 2)
            hk_grid.addWidget(QLabel(flbl), r, col * 2)
            ed = QLineEdit(fval)
            ed.setMaximumWidth(120)
            hk_edits[fkey] = ed
            hk_grid.addWidget(ed, r, col * 2 + 1)
        c3l.addLayout(hk_grid)

        hk_row = QHBoxLayout()
        b_apply_hk = QPushButton("Kısayolları Uygula" if tr_mode else "Apply Hotkeys")
        b_apply_hk.setObjectName("primaryBtn")
        hk_msg = QLabel("")
        hk_msg.setStyleSheet("color: #ecc77d; font-size: 11px;")

        def _apply_hk() -> None:
            new_map = {
                "scan": hk_edits["scan"].text().strip() or cc.scan_hotkey,
                "triage": hk_edits["triage"].text().strip() or cc.triage_hotkey,
                "skills": hk_edits["skills"].text().strip() or cc.skill_hotkey,
                "paragon": hk_edits["paragon"].text().strip() or cc.paragon_hotkey,
                "next_skill": hk_edits["next_skill"].text().strip() or cc.next_skill_hotkey,
                "trade": hk_edits["trade"].text().strip() or cc.trade_hotkey,
            }
            ok, msg = cc._cb_update_hotkeys(new_map)
            hk_msg.setStyleSheet(f"color: {'#5fe39d' if ok else '#f28b82'}; font-size: 11px;")
            hk_msg.setText(msg)
            if ok:
                cc.scan_hotkey = new_map["scan"]
                cc.triage_hotkey = new_map["triage"]
                cc.skill_hotkey = new_map["skills"]
                cc.paragon_hotkey = new_map["paragon"]
                cc.next_skill_hotkey = new_map["next_skill"]
                cc.trade_hotkey = new_map["trade"]

        b_apply_hk.clicked.connect(_apply_hk)
        hk_row.addWidget(b_apply_hk)
        hk_row.addWidget(hk_msg, 1)
        c3l.addLayout(hk_row)
    vl.addWidget(c3)

    vl.addStretch(1)
    return _scroll(inner)
