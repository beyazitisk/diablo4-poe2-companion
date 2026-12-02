from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TownTask:
    npc: str  # Blacksmith | Occultist | Jeweler | Purveyor
    action: str  # TEMPER | ENCHANT | IMPRINT | SOCKET | MASTERWORK | SALVAGE | ASPECT
    item_name: str
    slot: str
    detail: str


class TownChecklist:
    """Aggregates scanned bag items during a session into an NPC-grouped 'When You Return to Town' checklist."""

    def __init__(self) -> None:
        self._seen_keys: set[tuple[str, str, str]] = set()
        self.tasks: list[TownTask] = []
        self.salvage_count: int = 0
        self.aspect_salvage_items: list[str] = []

    def record_evaluation(self, ev: Any) -> None:
        if ev is None:
            return
        verdict = getattr(ev, "verdict", "")
        item_name = str(getattr(ev, "item_name", "Item"))
        slot = str(getattr(ev, "slot", "unknown"))

        if verdict == "SALVAGE":
            key = ("SALVAGE", item_name, slot)
            if key not in self._seen_keys:
                self._seen_keys.add(key)
                self.salvage_count += 1
            return

        if verdict == "ASPECT":
            key = ("ASPECT", item_name, slot)
            if key not in self._seen_keys:
                self._seen_keys.add(key)
                asp = getattr(ev, "aspect_match", "") or "Codex Aspect"
                self.aspect_salvage_items.append(f"{item_name} ({asp})")
            return

        if verdict in ("KEEP", "ENCHANT"):
            for step in getattr(ev, "crafting_plan", []) or []:
                act = str(step.action)
                npc = (
                    "Blacksmith"
                    if act in ("TEMPER", "MASTERWORK")
                    else ("Occultist" if act in ("ENCHANT", "IMPRINT") else "Jeweler")
                )
                key = (act, item_name, slot)
                if key not in self._seen_keys:
                    self._seen_keys.add(key)
                    self.tasks.append(
                        TownTask(
                            npc=npc,
                            action=act,
                            item_name=item_name,
                            slot=slot,
                            detail=str(step.detail),
                        )
                    )

    def grouped_by_npc(self) -> dict[str, list[TownTask]]:
        groups: dict[str, list[TownTask]] = {
            "Blacksmith": [],
            "Occultist": [],
            "Jeweler": [],
        }
        for t in self.tasks:
            groups.setdefault(t.npc, []).append(t)
        return groups

    def clear(self) -> None:
        self._seen_keys.clear()
        self.tasks.clear()
        self.salvage_count = 0
        self.aspect_salvage_items.clear()

    def format_text(self, lang: str = "en") -> str:
        groups = self.grouped_by_npc()
        lines: list[str] = []
        if lang == "tr":
            lines.append("=== Şehre Dönünce Yapılacaklar (Oturum Özeti) ===")
            if self.salvage_count or self.aspect_salvage_items:
                lines.append(
                    f"\n[Blacksmith -> Salvage] {self.salvage_count} çöp eşyayı parçala (SATMA! Materyal + Codex kazan)."
                )
                for a in self.aspect_salvage_items:
                    lines.append(f"  * Codex Aspect yükseltmesi için parçala: {a}")
            for npc, items in groups.items():
                if items:
                    lines.append(f"\n[{npc}] ({len(items)} işlem):")
                    for t in items:
                        lines.append(f"  * {t.item_name} ({t.slot}) -> [{t.action}] {t.detail}")
            if len(lines) == 1:
                lines.append("Henüz taranmış çanta eşyası yok. Eşyaların üzerine gelip F2'ye bas!")
        else:
            lines.append("=== When You Return to Town (Session Summary) ===")
            if self.salvage_count or self.aspect_salvage_items:
                lines.append(
                    f"\n[Blacksmith -> Salvage] Salvage {self.salvage_count} junk item(s) (don't sell — get mats + Codex upgrades)."
                )
                for a in self.aspect_salvage_items:
                    lines.append(f"  * Salvage to upgrade Codex Aspect: {a}")
            for npc, items in groups.items():
                if items:
                    lines.append(f"\n[{npc}] ({len(items)} action(s)):")
                    for t in items:
                        lines.append(f"  * {t.item_name} ({t.slot}) -> [{t.action}] {t.detail}")
            if len(lines) == 1:
                lines.append("No scanned bag items yet. Hover items and press F2 to populate your town checklist!")
        return "\n".join(lines)
