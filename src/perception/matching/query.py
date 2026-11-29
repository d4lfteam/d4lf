"""Executable template-query behavior."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.perception.capture.core import Cam

from .config import SearchConfig
from .engine import search

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy as np

    from .models import SearchResult, TemplateReferences


@dataclass
class SearchArgs:
    """A reusable template search against a supplied or freshly captured image."""

    ref: TemplateReferences
    threshold: float = 0.68
    roi: Sequence[int | float] | str | None = None
    use_grayscale: bool = False

    def detect(self, img: np.ndarray | None = None) -> SearchResult:
        return search(
            ref=self.ref,
            inp_img=Cam().grab() if img is None else img,
            config=SearchConfig(threshold=self.threshold, roi=self.roi, use_grayscale=self.use_grayscale),
        )
