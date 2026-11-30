from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import numpy as np


@dataclass(frozen=True)
class BBox:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2.0


@dataclass(frozen=True)
class OcrLine:
    text: str
    raw_text: str
    confidence: float
    bbox: BBox


@dataclass
class OcrResult:
    lines: list[OcrLine]
    engine: str
    elapsed_ms: float
    language: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(line.text for line in self.lines)


class OcrBackend(Protocol):
    name: str

    def recognize(self, image_bgr: np.ndarray) -> OcrResult: ...
