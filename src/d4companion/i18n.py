from __future__ import annotations

# Bilingual Coach UI localization (OCR stays strictly English to match Diablo IV tooltips).
_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "verdict_KEEP": "KEEP",
        "verdict_ENCHANT": "ENCHANT",
        "verdict_ASPECT": "ASPECT",
        "verdict_SALVAGE": "SALVAGE",
        "verdict_IGNORE": "IGNORE",
        "verdict_UNKNOWN": "UNKNOWN",
        "upgrade_UPGRADE": "UPGRADE",
        "upgrade_SIDEGRADE": "SIDEGRADE",
        "upgrade_DOWNGRADE": "DOWNGRADE",
        "next_craft_step": "Next Craft Step",
        "then_steps": "Then",
        "build_target_for": "Build Target for",
        "affixes": "Affixes",
        "unique": "Unique",
        "aspect": "Aspect",
        "drops": "Drops",
        "source": "Source",
        "tempers": "Tempers",
        "gems_base": "Gems (Base Game)",
        "gems_runes": "Gems / Runes",
        "vs_equipped": "vs Equipped",
        "overlay_footer": "Scan • Click-through overlay",
        "compare_footer": "Compare Scan • Click-through overlay",
        "skill_helper_title": "Skill Tree Distribution Helper",
        "paragon_helper_title": "Paragon Board & Glyph Helper",
        "action_bar": "Action Bar (6 Slots)",
        "class_mechanic": "Class Mechanic",
        "no_dlc_alert": "No-DLC Alternative",
        "ctrl_click_tip": "Pro Tip: Hold Ctrl + Left Click in Diablo IV Paragon screen to auto-path straight to any node!",
        "board_of": "Board {i} of {n}",
        "rotate_label": "Rotation: {deg}° CW",
        "socket_glyph": "Socket Glyph",
        "legendary_node": "Legendary Node",
        "rare_nodes": "Key Rare Nodes",
        "glyph_tracker": "Pit Glyph Leveling Order (15 -> 46 -> 100)",
        "mark_board_done": "Mark Board Complete",
        "beginner_hub_title": "Diablo IV Beginner Hub & No-DLC Guide",
        "tab_setup": "Setup Checklist",
        "tab_nodlc": "No-DLC Alternatives",
        "tab_bosses": "Boss Ladder & Farm",
        "tab_caps": "Torment Caps (Armor/Res)",
        "tab_glossary": "Glossary",
        "tab_town": "Town Checklist",
    },
    "tr": {
        "verdict_KEEP": "SAKLA",
        "verdict_ENCHANT": "ENCHANT YAP",
        "verdict_ASPECT": "ASPECT AL",
        "verdict_SALVAGE": "PARÇALA",
        "verdict_IGNORE": "YOKSAY",
        "verdict_UNKNOWN": "BİLİNMİYOR",
        "upgrade_UPGRADE": "YÜKSELTME",
        "upgrade_SIDEGRADE": "BENZER",
        "upgrade_DOWNGRADE": "DAHA ZAYIF",
        "next_craft_step": "Sıradaki Craft Adımı",
        "then_steps": "Sonrası",
        "build_target_for": "Build Hedefi:",
        "affixes": "İstenen Statlar",
        "unique": "Hedef Unique",
        "aspect": "Hedef Aspect",
        "drops": "Nereden Düşer",
        "source": "Kaynak",
        "tempers": "Temper Önerisi",
        "gems_base": "Gem (DLC'siz Temel Oyun)",
        "gems_runes": "Gem / Rune",
        "vs_equipped": "Üstündekiyle Kıyas",
        "overlay_footer": "Tara • Tıklama geçirgen overlay",
        "compare_footer": "Karşılaştırmalı Tarama • Click-through",
        "skill_helper_title": "Yetenek Ağacı (Skill Tree) Yardımcısı",
        "paragon_helper_title": "Paragon Tahtası & Glyph Yardımcısı",
        "action_bar": "Yetenek Çubuğu (6 Tuş)",
        "class_mechanic": "Sınıf Mekaniği",
        "no_dlc_alert": "DLC'siz Alternatif Öneri",
        "ctrl_click_tip": "İpucu: Diablo IV Paragon ekranında Ctrl + Sol Tık basılı tutarak istediğin düğüme otomatik yol çizebilirsin!",
        "board_of": "Tahta {i} / {n}",
        "rotate_label": "Döndürme: Saat Yönü {deg}°",
        "socket_glyph": "Takılacak Glyph",
        "legendary_node": "Legendary Düğüm",
        "rare_nodes": "Önemli Rare Düğümler",
        "glyph_tracker": "Pit Glyph Seviye Sırası (15 -> 46 -> 100)",
        "mark_board_done": "Bu Tahtayı Tamamladım",
        "beginner_hub_title": "Diablo IV Çaylak Rehberi & DLC'siz Alternatif Merkezi",
        "tab_setup": "Başlangıç Ayarları",
        "tab_nodlc": "DLC'siz Alternatifler",
        "tab_bosses": "Boss Zinciri & Farm",
        "tab_caps": "Torment Limitleri",
        "tab_glossary": "Terimler Sözlüğü",
        "tab_town": "Şehir Yapılacaklar",
    },
}


def tr(key: str, lang: str = "en", **kwargs) -> str:
    table = _STRINGS.get(lang, _STRINGS["en"])
    text = table.get(key, _STRINGS["en"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def verdict_label(verdict: str, lang: str = "en") -> str:
    return tr(f"verdict_{verdict}", lang)


def upgrade_label(status: str, lang: str = "en") -> str:
    return tr(f"upgrade_{status}", lang)
