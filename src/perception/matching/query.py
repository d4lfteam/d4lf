from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.perception.capture.core import Cam

from .config import SearchConfig
from .engine import search
from .resources import resolve_roi

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy as np

    from .models import SearchResult, TemplateReferences


@dataclass
class SearchArgs:
    ref: TemplateReferences
    threshold: float = 0.68
    roi: Sequence[int | float] | str | None = None
    use_grayscale: bool = False

    def detect(self, img: np.ndarray | None = None) -> SearchResult:
        if img is None and isinstance(self.roi, str):
            region = resolve_roi(self.roi)
            if region is None:
                raise ValueError(self.roi)
            x, y, w, h = map(int, region)
            result = search(
                self.ref,
                Cam().grab(region=(x, y, w, h)),
                SearchConfig(threshold=self.threshold, use_grayscale=self.use_grayscale),
            )
            for match in result.matches:
                match.center = (match.center[0] + x, match.center[1] + y)
                match.region[0] += x
                match.region[1] += y
            return result
        return search(
            ref=self.ref,
            inp_img=Cam().grab() if img is None else img,
            config=SearchConfig(threshold=self.threshold, roi=self.roi, use_grayscale=self.use_grayscale),
        )
