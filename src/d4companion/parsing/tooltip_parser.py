from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from d4companion.models import Affix, Aspect, Item, ItemStat, NumericRange, SocketEntry
from d4companion.ocr.base import OcrLine, OcrResult
from d4companion.parsing.affix_catalog import (
    fix_common_ocr_typos,
    has_turkish_skill_match,
    infer_rarity,
    infer_slot,
    match_affix_label,
    normalize_item_name,
    tr_fold,
)

_FOOTER_PATTERNS = (
    re.compile(r"\brequires\s+level\b", re.I),
    re.compile(r"\baccount\s+bound\b", re.I),
    re.compile(r"\bunique\s+equipped\b", re.I),
    re.compile(r"\bunlocks\s+new\s+look\b", re.I),
    re.compile(r"\b(?:sell|seli)\s+value\b", re.I),
    re.compile(r"\bdurability\s*:", re.I),
    re.compile(r"\btempers\s*:", re.I),
    re.compile(r"\bscroll\s+down\b", re.I),
    re.compile(r"^(?:[\W\dA-Za-z]{0,4}\s+)?(?:un)?equip\b", re.I),
    re.compile(r"\bmark\s*as\s*(?:junk|favorite)\b", re.I),
    re.compile(r"\bunmark\s+item\b", re.I),
    re.compile(r"\bhide\s+comparison\b", re.I),
    re.compile(r"\bproperties\s+lost\s+when\s+equipped\b", re.I),
    re.compile(r"\bcompare\s+other\s+slot\b", re.I),
)

# Turkish footer patterns matched against tr_fold(text)
_TR_FOOTER_PATTERNS = (
    re.compile(r"\bgereken\s+seviye\b"),
    re.compile(r"\bhesaba\s+bagli\b"),
    re.compile(r"\bessiz\s+kusanildi\b"),
    re.compile(r"\byeni\s+gorunum\s+acar\b"),
    re.compile(r"\bsatis\s+degeri\b"),
    re.compile(r"\bdayaniklilik\s*:"),
    re.compile(r"\b(?:tavlama|sertlestirme)(?:\s+hakki)?\s*:"),
    re.compile(r"\basagi\s+kaydir\b"),
    re.compile(r"\bcop\s+olarak\s+isaretle\b"),
    re.compile(r"\bfavori\s+olarak\s+isaretle\b"),
    re.compile(r"\bisareti\s+kaldir\b"),
    re.compile(r"\bkarsilastirmayi\s+gizle\b"),
    re.compile(r"\bkusanildiginda\s+kaybedilen\b"),
    re.compile(r"\bdiger\s+yuvayi\s+karsilastir\b"),
    re.compile(r"^(?:[\W\da-z]{0,5}\s+)?(?:kusan|cikar)\b"),
)

_TR_AUTODETECT_RE = re.compile(
    r"\b(?:esya\s+gucu|kusanildi|kusanilmis|efsanevi|essiz|mitik|saniye\s+basina\s+hasar|gereken\s+seviye|kusanildiginda)\b"
)

_TYPE_RARITY_RE = re.compile(
    r"\b(?:mythic|unique|legendary|rare|magic|common|sacred|ancestral|gem"
    r"|mitik|essiz|benzersiz|efsanevi|nadir|ender|sihirli|buyulu|siradan|atasal|kadim|kutsal|mucevher)\b",
    re.I,
)
_ITEM_POWER_RE = re.compile(
    r"(?:(\d+)(?:\s*\+\s*(\d+))?\s*(?:item\s*power|esya\s*gucu)"
    r"|(?:esya\s*gucu)\s*:?\s*(\d+)(?:\s*\+\s*(\d+))?)",
    re.I,
)
_QUALITY_RE = re.compile(r"(\d+)\s*\(?[^\d]*\+(\d+)(?:/(\d+))?\)?\s*(?:quality|kalite)", re.I)
_UPGRADES_RE = re.compile(r"(?:upgrades?|yukseltmeler?)\s*:\s*(\d+)\s*/\s*(\d+)", re.I)
_TEMPERS_RE = re.compile(r"(?:tempers?|tavlama(?:\s+hakki)?|sertlestirme)\s*:\s*(\d+)\s*/\s*(\d+)", re.I)
_REQ_LEVEL_RE = re.compile(r"(?:requires\s+level|gereken\s+seviye)\s*:?\s*(\d+)", re.I)

_ARMOR_RE = re.compile(
    r"^([\d,\.]+)\s*(?:Armor|Zırh|Zirh)(?:\s*\(\s*([+-]?%?\s*[\d,\.]+%?)\s*(%?\s*(?:Toughness|Dayanıklılık|Dayaniklilik))?\s*\))?",
    re.I,
)
_DPS_RE = re.compile(
    r"^([\d,\.]+)\s*(?:Damage\s*Per\s*Second|Saniye\s*Başına\s*Hasar|Saniye\s*Basina\s*Hasar)(?:\s*\(\s*([+-]?[\d,\.]+)\s*\))?",
    re.I,
)
_DPH_RE = re.compile(
    r"\[([\d,\.]+)\s*-\s*([\d,\.]+)\]\s*(?:Damage\s*per\s*Hit|Vuruş\s*Başına\s*Hasar|Vurus\s*Basina\s*Hasar)",
    re.I,
)
_APS_RE = re.compile(
    r"([\d,\.]+)\s*(?:Attacks\s*per\s*Second|Saniyede\s*Saldırı|Saniyede\s*Saldiri)",
    re.I,
)

_AFFIX_START_RE = re.compile(
    r"^(?:(?:weapon|armor|jewelry|silah|zırh|zirh|mücevher|mucevher|takı|taki)\s*:\s*)?"
    r"(?:[+\-xX]?\s*%?\s*\d[\d,\.]*%?|lucky\s+hit\s*:|şanslı\s+vuruş\s*:|sansli\s+vurus\s*:)",
    re.I,
)
_TR_SUFFIX_SKILL_RE = re.compile(
    r"^([A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû'\-\s]{3,52}?)\s*\+\s*(\d+)(?:\s*(?:\[|\(|$))"
)
_TR_SKILL_SUFFIX_HINT_RE = re.compile(
    r"(?:yetenegine|yeteneklerine|becerisine|becerilerine|yeteneklere|becerilere|kademe|seviye)"
)
_SOCKET_START_RE = re.compile(r"^[+xX]\s*%?\s*\d[\d,\.]*%?\s+[A-Za-zÇĞİÖŞÜçğıöşü]", re.I)
_RANGE_RE = re.compile(r"\[\s*%?\s*([\d,\.]+)(?:\s*-\s*%?\s*([\d,\.]+))?\s*%?\s*\]%?")
_EMPTY_SOCKET_RE = re.compile(r"^(?:empty\s+socket|boş\s+yuva|bos\s+yuva)\b", re.I)
_IMPRINTED_RE = re.compile(r"^(?:imprinted|işlenmiş|islenmis|damgalanmış|damgalanmis)\s*:", re.I)
_COMPARISON_DELTA_ONLY_RE = re.compile(r"^\(?[+-]\s*%?\s*[\d,\.]+%?\s*\)?$")
_CONTINUATION_START_WORDS = (
    # EN
    "multiplier",
    "damage",
    "chance",
    "reduction",
    "duration",
    "generation",
    "resistance",
    "skills",
    "enemies",
    "speed",
    "power",
    "seconds",
    "hits",
    "life",
    "armor",
    # TR (folded)
    "hasari",
    "hasar",
    "carpani",
    "sansi",
    "ihtimali",
    "azaltma",
    "suresi",
    "uretimi",
    "direnci",
    "direnc",
    "becerileri",
    "becerilerine",
    "becerisi",
    "yetenekleri",
    "yeteneklerine",
    "yetenegine",
    "dusmanlara",
    "dusmanlardan",
    "hizi",
    "can",
    "zirh",
    "elementlere",
    "verme",
)
_TRAILING_CONNECTORS = (
    # EN
    "with",
    "to",
    "of",
    "from",
    "for",
    "all",
    "and",
    "or",
    "by",
    "on",
    "in",
    "a",
    "an",
    "the",
    "-",
    # TR (folded)
    "ile",
    "ve",
    "veya",
    "icin",
    "tum",
    "en",
    "fazla",
    "kadar",
    "altindaki",
    "halindeyken",
    "basina",
)


def _to_float(num_str: str, ocr_lang: str = "en") -> float:
    s = num_str.replace("%", "").replace(" ", "").strip()
    if ocr_lang == "tr":
        if "." in s and "," in s:
            # Turkish '1.040,5' -> 1040.5
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            parts = s.split(",")
            # 1-2 digits after comma -> Turkish decimal ('12,5'); 3 digits -> thousands ('1,040')
            if len(parts) == 2 and 1 <= len(parts[1]) <= 2:
                s = f"{parts[0]}.{parts[1]}"
            else:
                s = s.replace(",", "")
        elif "." in s:
            parts = s.split(".")
            # 3 digits after dot -> Turkish thousands ('1.040' or '1.000.000')
            if len(parts) >= 2 and all(len(p) == 3 for p in parts[1:]) and parts[0].lstrip("+-").isdigit():
                s = "".join(parts)
        return float(s)
    return float(s.replace(",", ""))


def _is_footer_line(text: str, ocr_lang: str = "en") -> bool:
    if any(p.search(text) for p in _FOOTER_PATTERNS):
        return True
    if ocr_lang == "tr":
        folded = tr_fold(text)
        if any(p.search(folded) for p in _TR_FOOTER_PATTERNS):
            return True
    return False


def _is_tr_suffix_skill_line(cleaned: str) -> bool:
    m = _TR_SUFFIX_SKILL_RE.match(cleaned)
    if not m:
        return False
    cand = m.group(1).strip()
    if len(cand.split()) > 6:
        return False
    folded = tr_fold(cand)
    if _TR_SKILL_SUFFIX_HINT_RE.search(folded):
        return True
    return has_turkish_skill_match(cand)


def _is_tr_value_dropped_affix_line(cleaned: str) -> bool:
    """Detect a Turkish affix line where WinRT dropped the leading '+%11,5' prefix
    (e.g. 'Kritik Vuruş Şansı [%8,0 - %12,0]' or 'Kritik Vuruş Şansı -')."""
    probe = _RANGE_RE.sub("", cleaned)
    probe = re.sub(r"\[\s*%?\s*[\d,\.]+\s*-\s*$", "", probe)
    probe = re.sub(r"\(\s*[+-]?\s*%?\s*[\d,\.]+%?[^)]*\)", "", probe)
    probe = re.sub(r"\s*[-–—]\s*$", "", probe).strip()
    if not probe or len(probe.split()) > 6 or probe.endswith("."):
        return False
    if tr_fold(probe) in ("zirh", "armor"):
        return False
    _k, _d, score = match_affix_label(probe, score_cutoff=92.0, ocr_lang="tr")
    return score >= 92.0


def _filter_noise_lines(lines: list[OcrLine], crop_w: int | None) -> list[OcrLine]:
    kept: list[OcrLine] = []
    for ln in lines:
        txt = ln.text.strip()
        if not txt:
            continue
        # Drop tiny isolated border artifacts (e.g. '4' at x=388 or 'i)' at x=3)
        if ln.bbox.width < 12 and ln.bbox.height < 14 and len(txt) <= 2:
            continue
        if crop_w is not None and len(txt) <= 2:
            if ln.bbox.x1 < 10 or ln.bbox.x2 > crop_w - 6:
                continue
        kept.append(ln)
    return kept


@dataclass
class _LineVisuals:
    has_red_icon: bool = False
    has_blue_icon: bool = False
    is_orange_or_gold_text: bool = False
    is_dim_text: bool = False


def _inspect_line_visuals(line: OcrLine, crop_bgr: np.ndarray | None) -> _LineVisuals:
    if crop_bgr is None or crop_bgr.size == 0:
        return _LineVisuals()
    h, w = crop_bgr.shape[:2]
    y1 = max(0, int(line.bbox.y1))
    y2 = min(h, max(y1 + 1, int(line.bbox.y2)))
    x1 = max(0, int(line.bbox.x1))
    x2 = min(w, max(x1 + 1, int(line.bbox.x2)))

    vis = _LineVisuals()
    # Left icon strip strictly to the left of the text box (avoid overlapping blue Quality numbers)
    ix1 = max(0, x1 - 32)
    ix2 = max(ix1, x1 - 2)
    if ix2 > ix1 and y2 > y1:
        icon_roi = crop_bgr[y1:y2, ix1:ix2]
        b = icon_roi[:, :, 0].astype(np.int16)
        g = icon_roi[:, :, 1].astype(np.int16)
        r = icon_roi[:, :, 2].astype(np.int16)
        red_px = int(((r > 155) & (r - g > 65) & (r - b > 65)).sum())
        blue_px = int(((b > 140) & (b - r > 45)).sum())
        vis.has_red_icon = red_px >= 12
        vis.has_blue_icon = blue_px >= 12

    # Text foreground color (brightest pixels inside text bbox; focus on first 180px so trailing blue values don't mask orange Aspect text)
    sample_x2 = min(x2, x1 + 190) if (x2 - x1) > 190 else x2
    text_roi = crop_bgr[y1:y2, x1:sample_x2]
    if text_roi.size > 0:
        maxc = text_roi.max(axis=2)
        bright = text_roi[maxc > 95]
        if len(bright) >= 15:
            med_b = float(np.median(bright[:, 0]))
            med_g = float(np.median(bright[:, 1]))
            med_r = float(np.median(bright[:, 2]))
            vis.is_orange_or_gold_text = (med_r > 150) and ((med_r - med_b) > 45)
            vis.is_dim_text = max(med_r, med_g, med_b) < 145
        else:
            vis.is_dim_text = True
    return vis


def _looks_like_affix_continuation(prev_text: str, curr_text: str, ocr_lang: str = "en") -> bool:
    curr = curr_text.strip()
    if not curr:
        return False
    if _EMPTY_SOCKET_RE.match(curr) or _IMPRINTED_RE.match(curr):
        return False
    # Pure wrapped comparison delta: '(+43)', '+43)', '(+3,556)', '(+5.0%)', '(+%12,5)'
    if _COMPARISON_DELTA_ONLY_RE.match(curr):
        return True
    # Range-only continuation: '[78.4]%', '[46.2 - 65.8]%', '[%10 - %18]', '117.6]%', '2,800] (+2,677)', '[30 -'
    if curr.startswith("[") or re.match(r"^%?\s*[\d,\.]+%?\]%?(?:\s*\([+-]?%?\s*[\d,\.%]+?\))?$", curr):
        return True
    prev_low = tr_fold(prev_text) if ocr_lang == "tr" else prev_text.strip().lower()
    # Never swallow a Unique/Legendary power prose sentence (e.g. '+ Defeating an Elite pack reduces your')
    if (
        re.match(r"^[+\*]?\s*[A-ZÇĞİÖŞÜ][a-zçğıöşü]+\s+[a-zçğıöşü]+\s+[A-Za-zÇĞİÖŞÜçğıöşü]+\s+[a-zçğıöşü]+", curr)
        and not curr.lower().startswith("lucky hit:")
        and not tr_fold(curr).startswith("sansli vurus:")
    ):
        return False
    # Unclosed square bracket or parenthesis from previous line (only if current line carries digits/brackets)
    if (prev_low.count("[") > prev_low.count("]") or prev_low.count("(") > prev_low.count(")")) and re.search(
        r"[\d\]\)]", curr
    ):
        return True
    # Wrapped affix tail containing a roll range (e.g. 'Multiplier [13 - 25]% (+21%)')
    first_raw = curr.split()[0] if curr.split() else ""
    first_word = re.sub(r"[^a-z]", "", tr_fold(first_raw) if ocr_lang == "tr" else first_raw.lower())
    if first_word in _CONTINUATION_START_WORDS and not curr.endswith("."):
        return True
    if "[" in curr and re.search(r"\[\s*%?\s*[\d,\.]+", curr) and not curr.endswith(".") and len(curr.split()) <= 6:
        return True
    # Previous line ended with a connector word ('with', 'to', 'of', 'all', 'ile', 've', etc.)
    last_word = prev_low.split()[-1].rstrip(",:") if prev_low.split() else ""
    if last_word in _TRAILING_CONNECTORS:
        return True
    # Lucky Hit continuation ('Deal +3,000 Fire Damage' / 'Ateş Hasarı verme')
    if prev_low.startswith("lucky hit:") and re.match(r"^(?:deal|restore|gain|stun|slow|make|heal)\b", curr, re.I):
        return True
    if prev_low.startswith("sansli vurus:") and not curr.endswith(".") and len(curr.split()) <= 6:
        return True
    # Short 1-2 word non-sentence wrap (e.g. 'Elements', 'Enemies', 'Azaltma', 'Hasarı')
    words = curr.split()
    if len(words) <= 2 and not curr.endswith(".") and not re.match(r"^(?:imprinted|when|you|your|işlenmiş|islenmis)\b", curr, re.I):
        return True
    return False


def _looks_like_aspect_prose_line(cleaned: str, ocr_lang: str = "en") -> bool:
    """Detect Unique/Legendary power prose lines that happen to start with 'Lucky Hit:' / 'Şanslı Vuruş:'."""
    low = tr_fold(cleaned) if ocr_lang == "tr" else cleaned.lower()
    if low.startswith("lucky hit:") and not re.search(r"\bchance\s+to\s+(?:deal|restore|make|heal|stun|slow|execute)\b", low):
        # Standard Lucky Hit affixes say 'Lucky Hit: Up to a X% Chance to Deal/Restore...'
        # Unique powers say 'Lucky Hit: Imbued Skills have up to a 40% chance to trigger...'
        if re.search(r"\b(?:skills?\s+have|trigger|cast|explode|explosion|summon|grant)\b", low):
            return True
    if ocr_lang == "tr" and low.startswith("sansli vurus:"):
        if re.search(r"\b(?:tetikler|patlar|patlama|cagirir|saldirilar|becerileri\s+en\s+fazla)\b", low):
            return True
    return False


def _parse_affix_text(
    raw_text: str,
    is_ga: bool = False,
    is_enchanted: bool = False,
    ocr_lang: str = "en",
) -> Affix:
    cleaned = fix_common_ocr_typos(raw_text, ocr_lang=ocr_lang)

    # Optional Gem slot scope prefix ('Weapon:', 'Armor:', 'Jewelry:', 'Silah:', 'Zırh:', 'Mücevher:')
    slot_scope: str | None = None
    m_scope = re.match(r"^(weapon|armor|jewelry|silah|zırh|zirh|mücevher|mucevher|takı|taki)\s*:\s*(.+)$", cleaned, flags=re.I)
    if m_scope:
        scope_map = {
            "weapon": "weapon",
            "silah": "weapon",
            "armor": "armor",
            "zırh": "armor",
            "zirh": "armor",
            "jewelry": "jewelry",
            "mücevher": "jewelry",
            "mucevher": "jewelry",
            "takı": "jewelry",
            "taki": "jewelry",
        }
        slot_scope = scope_map.get(tr_fold(m_scope.group(1)), m_scope.group(1).lower())
        cleaned = m_scope.group(2).strip()

    # Extract optional roll range '[min - max]%', '[%min - %max]', or '[val]%'
    roll_range: NumericRange | None = None
    m_rng = _RANGE_RE.search(cleaned)
    if m_rng:
        v1 = _to_float(m_rng.group(1), ocr_lang=ocr_lang)
        v2 = _to_float(m_rng.group(2), ocr_lang=ocr_lang) if m_rng.group(2) else v1
        roll_range = NumericRange(min_value=v1, max_value=v2)
        cleaned_no_range = (cleaned[: m_rng.start()] + cleaned[m_rng.end() :]).strip()
    else:
        # Handle partially clipped trailing range '[46.2 -' or '[%10 -'
        cleaned_no_range = re.sub(r"\[\s*%?\s*[\d,\.]+\s*-\s*$", "", cleaned).strip()

    # Strip green/red comparison deltas like '(+284)', '(+21%)', '(+%12,5)', '(-16.2% Toughness)' and stray trailing '+'
    cleaned_no_range = re.sub(
        r"\(\s*[+-]?\s*%?\s*[\d,\.]+%?(?:\s+[A-Za-zÇĞİÖŞÜçğıöşü]+)?\s*\)", "", cleaned_no_range
    )
    cleaned_no_range = re.sub(r"\(\s*[+-]?\s*%?\s*[\d,\.]+%?\s*$", "", cleaned_no_range)
    cleaned_no_range = re.sub(r"\[\s*%?\s*[\d,\.]+\s*-\s*$", "", cleaned_no_range)
    cleaned_no_range = re.sub(r"\s+[+\-–—]\s*$", "", cleaned_no_range)
    cleaned_no_range = re.sub(r"\s+", " ", cleaned_no_range).strip()

    value: float | None = None
    is_percent = False
    is_multiplicative = False
    label_part = cleaned_no_range

    # Support BOTH EN ('+14.5% Critical Strike Damage', 'x20% Shadow...') and TR ('+%14,5 Kritik...', 'x%20 Gölge...', '+1.040 Maksimum Can')
    m_lead = re.match(r"^([+xX-])?\s*(%)?\s*(\d[\d,\.]*)\s*(%)?\s+(.+)$", cleaned_no_range)
    if m_lead:
        sign_or_x, lead_pct, num_s, trail_pct, rest = m_lead.groups()
        value = _to_float(num_s, ocr_lang=ocr_lang)
        if sign_or_x == "-":
            value = -value
        is_multiplicative = (sign_or_x or "").lower() == "x"
        is_percent = (lead_pct == "%") or (trail_pct == "%")
        label_part = rest.strip()
    elif ocr_lang == "tr" and _is_tr_suffix_skill_line(cleaned_no_range):
        m_suf = _TR_SUFFIX_SKILL_RE.match(cleaned_no_range)
        if m_suf:
            label_part = m_suf.group(1).strip()
            value = float(m_suf.group(2))
    elif cleaned_no_range.lower().startswith("lucky hit:") or tr_fold(cleaned_no_range).startswith("sansli vurus:"):
        # Extract primary numeric value (prefer '+N' / '+%N' deal/restore value, else chance %)
        m_deal = re.search(r"\+\s*(%)?\s*(\d[\d,\.]*)\s*(%)?", cleaned_no_range)
        if m_deal:
            value = _to_float(m_deal.group(2), ocr_lang=ocr_lang)
            is_percent = (m_deal.group(1) == "%") or (m_deal.group(3) == "%")
        else:
            m_pct = re.search(r"(?:%\s*(\d[\d,\.]*)|(\d[\d,\.]*)\s*%)", cleaned_no_range)
            if m_pct:
                value = _to_float(m_pct.group(1) or m_pct.group(2), ocr_lang=ocr_lang)
                is_percent = True
        label_part = cleaned_no_range

    canonical_key, display_name, match_score = match_affix_label(label_part, ocr_lang=ocr_lang)
    return Affix(
        canonical_name=canonical_key,
        display_name=display_name or label_part,
        raw_text=raw_text.strip(),
        value=value,
        is_percent=is_percent,
        is_multiplicative=is_multiplicative,
        roll_range=roll_range,
        is_greater_affix=is_ga,
        is_enchanted=is_enchanted,
        match_score=match_score,
        slot_scope=slot_scope,
    )


def _parse_socket_text(raw_text: str, ocr_lang: str = "en") -> SocketEntry:
    aff = _parse_affix_text(raw_text, ocr_lang=ocr_lang)
    return SocketEntry(
        display_name=aff.display_name,
        raw_text=raw_text.strip(),
        canonical_name=aff.canonical_name,
        value=aff.value,
        is_percent=aff.is_percent,
        is_multiplicative=aff.is_multiplicative,
    )


def _extract_aspect_values(text: str, ocr_lang: str = "en") -> list[float]:
    # Ignore bracketed ranges '[120 - 200]%' / '[%120 - %200]' so we only capture rolled values
    no_ranges = _RANGE_RE.sub("", text)
    nums = re.findall(r"(?<![A-Za-zÇĞİÖŞÜçğıöşü])(\d[\d,\.]*)", no_ranges)
    out: list[float] = []
    for n in nums:
        try:
            out.append(_to_float(n.rstrip(".,"), ocr_lang=ocr_lang))
        except ValueError:
            continue
    return out


def parse_tooltip(
    ocr_result: OcrResult,
    crop_bgr: np.ndarray | None = None,
    rarity_hint: str | None = None,
    is_equipped_hint: bool = False,
    ocr_lang: str = "en",
) -> Item:
    """Parse OCR lines (and optional tooltip image crop) into a structured Item (EN or TR)."""
    crop_w = crop_bgr.shape[1] if crop_bgr is not None else None
    crop_h = crop_bgr.shape[0] if crop_bgr is not None else None

    raw_ocr_lines = [ln.text for ln in ocr_result.lines]
    eff_ocr_lang = "tr" if (ocr_lang or "").strip().lower() == "tr" else "en"
    if eff_ocr_lang == "en":
        # Safe auto-detect fallback ONLY when unmistakable Turkish D4 markers are present
        joined_fold = " ".join(tr_fold(t) for t in raw_ocr_lines[:15])
        if _TR_AUTODETECT_RE.search(joined_fold):
            eff_ocr_lang = "tr"

    lines = _filter_noise_lines(ocr_result.lines, crop_w=crop_w)
    warnings: list[str] = list(ocr_result.warnings)

    # Determine equipped status strictly from OCR cues ('EQUIPPED'/'KUŞANILDI' banner or 'Unequip'/'Çıkar' vs 'Equip'/'Kuşan')
    is_equipped = False
    saw_equip_action = False
    # 1. Strip EQUIPPED / KUŞANILDI banner and any stray HUD text above it
    for idx, ln in enumerate(lines[:5]):
        f_txt = tr_fold(ln.text.strip())
        if f_txt in ("equipped", "kusanildi", "kusanilmis"):
            is_equipped = True
            lines = lines[idx + 1 :]
            break

    # 2. Split body vs footer at first footer anchor
    footer_idx = len(lines)
    for idx, ln in enumerate(lines):
        if _is_footer_line(ln.text, ocr_lang=eff_ocr_lang):
            footer_idx = idx
            break

    main_lines = lines[:footer_idx]
    footer_lines = lines[footer_idx:]

    # Parse footer metadata (stop before below-tooltip keyword boxes!)
    required_level: int | None = None
    tempers_current: int | None = None
    tempers_max: int | None = None
    for ln in footer_lines:
        txt = ln.text.strip()
        f_txt = tr_fold(txt)
        if re.search(r"\bunequip\b", txt, flags=re.I) or (
            eff_ocr_lang == "tr" and re.search(r"\bcikar\b", f_txt)
        ):
            is_equipped = True
        elif re.search(r"\bequip\b", txt, flags=re.I) or (
            eff_ocr_lang == "tr" and re.search(r"\bkusan\b", f_txt) and "kusanildiginda" not in f_txt
        ):
            saw_equip_action = True
        if required_level is None:
            m_lvl = _REQ_LEVEL_RE.search(f_txt)
            if m_lvl:
                required_level = int(m_lvl.group(1))
        if tempers_current is None:
            m_tmp = _TEMPERS_RE.search(f_txt)
            if m_tmp:
                tempers_current = int(m_tmp.group(1))
                tempers_max = int(m_tmp.group(2))

    if not is_equipped and not saw_equip_action and is_equipped_hint:
        is_equipped = True

    # 3. Locate Item Power / Eşya Gücü (or Gem / Mücevher marker) to separate header from body
    ip_idx = -1
    item_power: int | None = None
    item_power_bonus: int | None = None
    for idx, ln in enumerate(main_lines):
        cleaned_ip = fix_common_ocr_typos(ln.text, ocr_lang=eff_ocr_lang)
        m_ip = _ITEM_POWER_RE.search(tr_fold(cleaned_ip))
        if m_ip:
            ip_idx = idx
            ip_s = m_ip.group(1) or m_ip.group(3)
            bonus_s = m_ip.group(2) or m_ip.group(4)
            item_power = int(ip_s)
            item_power_bonus = int(bonus_s) if bonus_s else None
            break

    gem_idx = -1
    if ip_idx == -1:
        for idx, ln in enumerate(main_lines):
            if tr_fold(ln.text.strip()) in ("gem", "mucevher"):
                gem_idx = idx
                break

    # 4. Parse Header (Name + Item Type)
    if ip_idx != -1:
        header_lines = main_lines[:ip_idx]
        body_lines = main_lines[ip_idx + 1 :]
    elif gem_idx != -1:
        header_lines = main_lines[: gem_idx + 1]
        body_lines = main_lines[gem_idx + 1 :]
    else:
        header_lines = main_lines[:3]
        body_lines = main_lines[3:]
        warnings.append("Could not find 'Item Power' or 'Gem' anchor in tooltip header.")

    # Split header_lines into item_name vs item_type
    type_start = -1
    for idx, ln in enumerate(header_lines):
        txt = ln.text.strip()
        f_txt = tr_fold(txt)
        # Item type is Title Case (not ALL CAPS) OR explicitly 'Gem' / 'Mücevher'
        is_all_caps = txt == txt.upper() and any(c.isalpha() for c in txt)
        if f_txt in ("gem", "mucevher") or (_TYPE_RARITY_RE.search(f_txt) and not is_all_caps):
            type_start = idx
            break

    if type_start != -1:
        name_lines = header_lines[:type_start]
        type_lines = header_lines[type_start:]
    elif len(header_lines) >= 2:
        name_lines = header_lines[:-1]
        type_lines = header_lines[-1:]
    else:
        name_lines = header_lines
        type_lines = []

    raw_item_type = fix_common_ocr_typos(
        " ".join(ln.text.strip() for ln in type_lines), ocr_lang=eff_ocr_lang
    )
    raw_type_fold = tr_fold(raw_item_type)
    rarity = infer_rarity(raw_item_type, rarity_hint=rarity_hint, ocr_lang=eff_ocr_lang)
    slot = infer_slot(raw_item_type, ocr_lang=eff_ocr_lang)
    is_gem = rarity == "gem" or slot == "gem"
    is_ancestral = bool(re.search(r"\b(?:ancestral|atasal|kadim)\b", raw_type_fold))
    is_sacred = bool(re.search(r"\b(?:sacred|kutsal)\b", raw_type_fold))

    raw_name = " ".join(ln.text.strip() for ln in name_lines)
    item_name = normalize_item_name(raw_name, is_gem=is_gem, rarity=rarity, ocr_lang=eff_ocr_lang)

    # 5. Parse optional Quality / Upgrades lines right after Item Power
    quality: int | None = None
    quality_max: int | None = None
    upgrades_current: int | None = None
    upgrades_max: int | None = None

    while body_lines:
        first_clean = fix_common_ocr_typos(body_lines[0].text, ocr_lang=eff_ocr_lang)
        first_fold = tr_fold(first_clean)
        m_q = _QUALITY_RE.search(first_fold)
        if m_q:
            quality = int(m_q.group(1))
            quality_max = int(m_q.group(3)) if m_q.group(3) else quality
            body_lines = body_lines[1:]
            continue
        m_u = _UPGRADES_RE.search(first_fold)
        if m_u:
            upgrades_current = int(m_u.group(1))
            upgrades_max = int(m_u.group(2))
            body_lines = body_lines[1:]
            continue
        # For Gems, skip instructional line 'Can be inserted into equipment with sockets.'
        if is_gem and re.search(r"can be inserted|sockets\.?$|yuvali ekipman|yuvalara yerlestirilebilir", first_fold):
            body_lines = body_lines[1:]
            continue
        break

    # 6. Parse Base Stats (Armor / Zırh / DPS / Damage per Hit / Attacks per Second)
    stats: list[ItemStat] = []
    consumed = 0
    for idx, ln in enumerate(body_lines):
        cleaned = fix_common_ocr_typos(ln.text, ocr_lang=eff_ocr_lang)
        m_arm = _ARMOR_RE.search(cleaned)
        if m_arm:
            delta = _to_float(m_arm.group(2), ocr_lang=eff_ocr_lang) if m_arm.group(2) else None
            unit = m_arm.group(3).strip() if m_arm.group(3) else None
            stats.append(
                ItemStat(
                    kind="armor",
                    raw_text=cleaned,
                    value=_to_float(m_arm.group(1), ocr_lang=eff_ocr_lang),
                    comparison_delta=delta,
                    comparison_unit=unit,
                )
            )
            consumed = idx + 1
            continue

        m_dps = _DPS_RE.search(cleaned)
        if m_dps:
            delta = _to_float(m_dps.group(2), ocr_lang=eff_ocr_lang) if m_dps.group(2) else None
            stats.append(
                ItemStat(
                    kind="dps",
                    raw_text=cleaned,
                    value=_to_float(m_dps.group(1), ocr_lang=eff_ocr_lang),
                    comparison_delta=delta,
                    comparison_unit="dps" if delta is not None else None,
                )
            )
            consumed = idx + 1
            continue

        m_dph = _DPH_RE.search(cleaned)
        if m_dph:
            rmin = _to_float(m_dph.group(1), ocr_lang=eff_ocr_lang)
            rmax = _to_float(m_dph.group(2), ocr_lang=eff_ocr_lang)
            stats.append(
                ItemStat(
                    kind="damage_per_hit",
                    raw_text=cleaned[m_dph.start() :],
                    range=NumericRange(min_value=rmin, max_value=rmax),
                )
            )
            consumed = idx + 1
            continue

        m_aps = _APS_RE.search(cleaned)
        if m_aps:
            stats.append(
                ItemStat(
                    kind="attacks_per_second",
                    raw_text=cleaned,
                    value=_to_float(m_aps.group(1), ocr_lang=eff_ocr_lang),
                )
            )
            consumed = idx + 1
            continue

        # Handle wrapped 'Weapon)' / 'Silah)' line right after '0.90 Attacks per Second (Slow'
        if stats and stats[-1].kind == "attacks_per_second" and re.fullmatch(r"(?:weapon|silah)\)", tr_fold(cleaned)):
            stats[-1].raw_text = f"{stats[-1].raw_text} {cleaned}"
            consumed = idx + 1
            continue

        # Once we reach a non-base-stat line, stop base-stat scan
        break

    rest_lines = body_lines[consumed:]

    # 7. Parse Affixes, Aspect / Unique Power, Sockets, and skip Lore
    affix_buffers: list[tuple[list[str], bool, bool]] = []  # (lines, is_ga, is_enchanted)
    aspect_lines: list[str] = []
    aspect_is_imprinted = False
    aspect_is_unique = False
    aspect_x1: float | None = None
    socket_buffers: list[list[str]] = []

    state = "affixes"
    affix_x1_samples: list[float] = []

    for ln in rest_lines:
        raw = ln.text.strip()
        cleaned = fix_common_ocr_typos(raw, ocr_lang=eff_ocr_lang)
        vis = _inspect_line_visuals(ln, crop_bgr)

        if state == "lore":
            continue

        if state == "affixes":
            # Skip Empty Socket / Boş Yuva lines (never attach to affixes or trigger aspect)
            if _EMPTY_SOCKET_RE.match(cleaned):
                state = "sockets"
                continue

            # Pure comparison delta wrapped onto its own line ('(+43)', '+3,556)', '(+5.0%)', '(+%12,5)')
            if _COMPARISON_DELTA_ONLY_RE.match(cleaned):
                if affix_buffers:
                    affix_buffers[-1][0].append(cleaned)
                continue

            # Explicit Legendary Imprinted aspect
            if _IMPRINTED_RE.match(cleaned):
                state = "aspect"
                aspect_is_imprinted = True
                aspect_x1 = ln.bbox.x1
                aspect_lines.append(cleaned)
                continue

            # Orange / gold text after regular white affixes is ALWAYS the Legendary Aspect or Unique Power
            # (fixes Unique powers starting with 'Lucky Hit: ...' or '40% chance...' leaking into affixes!)
            if (
                rarity in ("unique", "mythic", "legendary")
                and affix_buffers
                and (vis.is_orange_or_gold_text or _looks_like_aspect_prose_line(cleaned, ocr_lang=eff_ocr_lang))
            ):
                state = "aspect"
                aspect_is_unique = rarity in ("unique", "mythic")
                aspect_x1 = ln.bbox.x1
                aspect_lines.append(cleaned)
                continue

            # New affix line? (Supports EN leading numbers, TR '+%N', 'x%N', TR suffix-number skills, and TR value-dropped lines)
            if _AFFIX_START_RE.match(cleaned) or (
                eff_ocr_lang == "tr"
                and (_is_tr_suffix_skill_line(cleaned) or _is_tr_value_dropped_affix_line(cleaned))
            ):
                # Avoid mistaking a trailing range-only line like '117.6]%' or '2,800] (+2,677)' for a new affix
                if affix_buffers and re.match(r"^%?\s*[\d,\.]+%?\]%?(?:\s*\([+-]?%?\s*[\d,\.%]+?\))?$", cleaned):
                    affix_buffers[-1][0].append(cleaned)
                    continue
                is_ga = vis.has_red_icon and not is_gem
                is_ench = vis.has_blue_icon and not is_gem
                affix_buffers.append(([cleaned], is_ga, is_ench))
                affix_x1_samples.append(ln.bbox.x1)
                continue

            # Wrapped continuation of current affix?
            if affix_buffers and _looks_like_affix_continuation(
                " ".join(affix_buffers[-1][0]), cleaned, ocr_lang=eff_ocr_lang
            ):
                affix_buffers[-1][0].append(cleaned)
                continue

            # Gem flavor text (e.g. 'Courage washes over you in its presence.')
            if is_gem:
                state = "lore"
                continue

            # Unique / Mythic / Legendary power prose block
            if rarity in ("unique", "mythic", "legendary") and affix_buffers:
                state = "aspect"
                aspect_is_unique = rarity in ("unique", "mythic")
                aspect_x1 = ln.bbox.x1
                aspect_lines.append(cleaned)
                continue

            # Fallback: attach to previous affix if available, else ignore as lore
            if affix_buffers and len(cleaned.split()) <= 5:
                affix_buffers[-1][0].append(cleaned)
            else:
                state = "lore"
            continue

        if state == "aspect":
            if _EMPTY_SOCKET_RE.match(cleaned):
                state = "sockets"
                continue

            # Guard against false aspect transition: sockets NEVER carry '[min - max]' roll ranges, only affixes do!
            if (
                (_AFFIX_START_RE.match(cleaned) or (eff_ocr_lang == "tr" and _is_tr_suffix_skill_line(cleaned)))
                and ("[" in cleaned)
                and not vis.is_orange_or_gold_text
                and len(aspect_lines) <= 1
            ):
                if aspect_lines and affix_buffers:
                    affix_buffers[-1][0].extend(aspect_lines)
                    aspect_lines.clear()
                state = "affixes"
                is_ga = vis.has_red_icon and not is_gem
                is_ench = vis.has_blue_icon and not is_gem
                affix_buffers.append(([cleaned], is_ga, is_ench))
                continue

            # Socket line right after aspect/unique power (e.g. '+450 Lightning Resistance', 'x%20 Gölge Hasarı Çarpanı')
            if _SOCKET_START_RE.match(cleaned) and not vis.is_orange_or_gold_text and "[" not in cleaned:
                state = "sockets"
                socket_buffers.append([cleaned])
                continue

            # Lore text starts flush-left (much smaller x1 than indented aspect) or starts with quote '"'
            if raw.startswith('"') or raw.startswith("“"):
                state = "lore"
                continue
            if aspect_x1 is not None and ln.bbox.x1 < (aspect_x1 - 12.0) and not vis.is_orange_or_gold_text:
                state = "lore"
                continue

            aspect_lines.append(cleaned)
            continue

        if state == "sockets":
            if _SOCKET_START_RE.match(cleaned):
                socket_buffers.append([cleaned])
                continue
            # Flush-left italic lore text after sockets
            if raw.startswith('"') or raw.startswith("“") or len(cleaned.split()) >= 4:
                state = "lore"
                continue
            if socket_buffers:
                socket_buffers[-1].append(cleaned)

    affixes = [
        _parse_affix_text(" ".join(buf), is_ga=is_ga, is_enchanted=is_ench, ocr_lang=eff_ocr_lang)
        for buf, is_ga, is_ench in affix_buffers
    ]

    aspect: Aspect | None = None
    if aspect_lines:
        aspect_text = fix_common_ocr_typos(" ".join(aspect_lines), ocr_lang=eff_ocr_lang)
        # Strip leading OCR'd starburst/bullet icon ('+ Every consecutive...' -> 'Every consecutive...')
        aspect_text = re.sub(r"^[+\*•·\u2736\u2738]+\s+", "", aspect_text).strip()
        aspect = Aspect(
            text=aspect_text,
            is_imprinted=aspect_is_imprinted,
            is_unique_power=aspect_is_unique,
            values=_extract_aspect_values(aspect_text, ocr_lang=eff_ocr_lang),
        )

    sockets = [_parse_socket_text(" ".join(buf), ocr_lang=eff_ocr_lang) for buf in socket_buffers]

    return Item(
        name=item_name,
        rarity=rarity,
        slot=slot,
        item_type=raw_item_type,
        is_ancestral=is_ancestral,
        is_sacred=is_sacred,
        is_equipped=is_equipped,
        item_power=item_power,
        item_power_bonus=item_power_bonus,
        quality=quality,
        quality_max=quality_max,
        upgrades_current=upgrades_current,
        upgrades_max=upgrades_max,
        required_level=required_level,
        tempers_current=tempers_current,
        tempers_max=tempers_max,
        stats=stats,
        affixes=affixes,
        aspect=aspect,
        sockets=sockets,
        parse_warnings=warnings,
        raw_ocr_lines=raw_ocr_lines,
    )
