from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from .models import TemplateMatch

SearchMode = Literal["first", "all"]


@dataclass(frozen=True, slots=True)
class SearchConfig:
    threshold: float = 0.7
    roi: Sequence[int | float] | str | None = None
    use_grayscale: bool = False
    mode: SearchMode = "first"
    use_parallel: bool = True
    stop_condition: Callable[[list[TemplateMatch]], bool] | None = None
