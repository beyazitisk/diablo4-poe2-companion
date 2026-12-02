from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from d4companion.ocr.base import OcrBackend, OcrLine, OcrResult

_NUM_RE = re.compile(r"([+-]?\d[\d,\.]*)\s*(%?)")

_STAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("fire", re.compile(r"\bfire\s+res(?:istance)?\b", re.I)),
    ("cold", re.compile(r"\bcold\s+res(?:istance)?\b", re.I)),
    ("lightning", re.compile(r"\blightning\s+res(?:istance)?\b", re.I)),
    ("poison", re.compile(r"\bpoison\s+res(?:istance)?\b", re.I)),
    ("shadow", re.compile(r"\bshadow\s+res(?:istance)?\b", re.I)),
    ("armor", re.compile(r"^(?:total\s+)?armor\b|\barmor\b(?!\s*contribution|\s*reduction)", re.I)),
    ("maximum_life", re.compile(r"\bmaximum\s+life\b|\bmax\s+life\b", re.I)),
    ("critical_strike_chance", re.compile(r"\bcritical\s+strike\s+chance\b", re.I)),
    ("attack_speed_bonus", re.compile(r"\battack\s+speed\s+bonus\b|\battack\s+speed\b", re.I)),
    ("cooldown_reduction", re.compile(r"\bcooldown\s+reduction\b", re.I)),
    ("movement_speed", re.compile(r"\bmovement\s+speed\b", re.I)),
)

_ELEM_KEY_TO_LABEL = {
    "fire": "Fire",
    "cold": "Cold",
    "lightning": "Lightning",
    "poison": "Poison",
    "shadow": "Shadow",
}


@dataclass
class CharacterStatsSnapshot:
    armor: int | None = None
    maximum_life: int | None = None
    resistances: dict[str, float] = field(default_factory=dict)
    critical_strike_chance: float | None = None
    attack_speed_bonus: float | None = None
    cooldown_reduction: float | None = None
    movement_speed: float | None = None
    raw_rows: list[str] = field(default_factory=list)

    @property
    def found_any(self) -> bool:
        return self.armor is not None or bool(self.resistances) or self.maximum_life is not None

    @property
    def parsed_field_count(self) -> int:
        count = len(self.resistances)
        for val in (
            self.armor,
            self.maximum_life,
            self.critical_strike_chance,
            self.attack_speed_bonus,
            self.cooldown_reduction,
            self.movement_speed,
        ):
            if val is not None:
                count += 1
        return count

    @property
    def max_life(self) -> int | None:
        return self.maximum_life

    @property
    def crit_chance(self) -> float | None:
        return self.critical_strike_chance

    @property
    def attack_speed(self) -> float | None:
        return self.attack_speed_bonus

    def to_dict(self) -> dict[str, object]:
        return {
            "armor": self.armor,
            "maximum_life": self.maximum_life,
            "resistances": dict(self.resistances),
            "critical_strike_chance": self.critical_strike_chance,
            "attack_speed_bonus": self.attack_speed_bonus,
            "cooldown_reduction": self.cooldown_reduction,
            "movement_speed": self.movement_speed,
        }

    def format_summary(self, lang: str = "en") -> str:
        lines: list[str] = [
            "=== Karakter Stat Özeti (C Paneli) ===" if lang == "tr" else "=== Character Stats Summary (C Panel) ==="
        ]
        if self.armor is not None:
            lines.append(f"  Armor: {self.armor:,}")
        if self.resistances:
            res_str = " | ".join(f"{k}: {v:.1f}%" for k, v in self.resistances.items())
            lines.append(f"  {'Dirençler' if lang == 'tr' else 'Resistances'}: {res_str}")
        extras: list[str] = []
        if self.maximum_life is not None:
            extras.append(f"Max Life: {self.maximum_life:,}")
        if self.critical_strike_chance is not None:
            extras.append(f"Crit: {self.critical_strike_chance:.1f}%")
        if self.attack_speed_bonus is not None:
            extras.append(f"Atk Spd: {self.attack_speed_bonus:.1f}%")
        if self.cooldown_reduction is not None:
            extras.append(f"CDR: {self.cooldown_reduction:.1f}%")
        if self.movement_speed is not None:
            extras.append(f"Move Spd: {self.movement_speed:.1f}%")
        if extras:
            lines.append("  " + " | ".join(extras))
        return "\n".join(lines)


def _group_ocr_lines_into_rows(lines: list[OcrLine], y_tol_px: float = 16.0) -> list[str]:
    """Merge horizontally aligned two-column OCR lines (label on left, value on right) into single rows."""
    if not lines:
        return []
    ordered = sorted(lines, key=lambda ln: (ln.bbox.y1 + ln.bbox.y2) * 0.5)
    rows: list[list[OcrLine]] = []
    for ln in ordered:
        yc = (ln.bbox.y1 + ln.bbox.y2) * 0.5
        placed = False
        for row in reversed(rows[-4:]):
            rc = sum((r.bbox.y1 + r.bbox.y2) * 0.5 for r in row) / len(row)
            if abs(yc - rc) <= y_tol_px:
                row.append(ln)
                placed = True
                break
        if not placed:
            rows.append([ln])

    merged: list[str] = []
    for row in rows:
        row.sort(key=lambda ln: ln.bbox.x1)
        merged.append(" ".join(ln.text.strip() for ln in row if ln.text.strip()))
    return merged


def parse_character_stats_lines(rows: list[str]) -> CharacterStatsSnapshot:
    """Parse Diablo IV 'C -> Stats & Materials' rows into structured Armor, Resistances & Combat stats."""
    snap = CharacterStatsSnapshot(raw_rows=list(rows))
    for row in rows:
        clean = row.strip()
        if not clean:
            continue
        for key, pat in _STAT_PATTERNS:
            m = pat.search(clean)
            if not m:
                continue
            # Look for the numeric value AFTER the stat label first, fallback to anywhere in row
            tail = clean[m.end() :]
            m_num = _NUM_RE.search(tail) or _NUM_RE.search(clean)
            if not m_num:
                continue
            try:
                val = float(m_num.group(1).replace(",", ""))
            except ValueError:
                continue
            if key in _ELEM_KEY_TO_LABEL:
                el = _ELEM_KEY_TO_LABEL[key]
                if el not in snap.resistances:
                    snap.resistances[el] = round(val, 1)
            elif key == "armor" and snap.armor is None:
                snap.armor = int(round(val))
            elif key == "maximum_life" and snap.maximum_life is None:
                snap.maximum_life = int(round(val))
            elif key == "critical_strike_chance" and snap.critical_strike_chance is None:
                snap.critical_strike_chance = round(val, 1)
            elif key == "attack_speed_bonus" and snap.attack_speed_bonus is None:
                snap.attack_speed_bonus = round(val, 1)
            elif key == "cooldown_reduction" and snap.cooldown_reduction is None:
                snap.cooldown_reduction = round(val, 1)
            elif key == "movement_speed" and snap.movement_speed is None:
                snap.movement_speed = round(val, 1)
            break
    return snap


def parse_character_stats_ocr(ocr_result: OcrResult) -> CharacterStatsSnapshot:
    rows = _group_ocr_lines_into_rows(ocr_result.lines)
    return parse_character_stats_lines(rows)


def scan_character_stats_image(
    image_bgr: np.ndarray,
    backend: OcrBackend,
) -> CharacterStatsSnapshot:
    """Scan a full-screen screenshot (with 'C -> Stats & Materials' open) or cropped stats panel."""
    h, w = image_bgr.shape[:2]
    # On full-screen images (e.g. 1920x1080, 2560x1440, 3440x1440), crop the Stats & Materials column first
    if w >= 1200 and h >= 700:
        x1 = int(w * 0.44)
        x2 = int(w * 0.88)
        y1 = int(h * 0.08)
        y2 = int(h * 0.94)
        roi = image_bgr[y1:y2, x1:x2]
        snap = parse_character_stats_ocr(backend.recognize(roi))
        if snap.found_any:
            return snap
    return parse_character_stats_ocr(backend.recognize(image_bgr))
