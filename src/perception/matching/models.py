from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

Rectangle = tuple[int, int, int, int]
TemplateReference = str | np.ndarray
TemplateReferences = TemplateReference | Sequence[TemplateReference]


@dataclass(frozen=True, slots=True)
class ImageMatch:
    region: Rectangle
    score: float


@dataclass(unsafe_hash=True)
class TemplateMatch:
    center: tuple[int, int]
    name: str = field(compare=False)
    region: list[int] = field(compare=False)
    score: float = -1.0


@dataclass
class SearchResult:
    matches: list[TemplateMatch] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return bool(self.matches)
