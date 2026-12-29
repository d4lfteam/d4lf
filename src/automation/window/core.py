from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclass
class WindowSpec:
    process_name: str
    cached_handle: int | None = field(default=None, init=False, compare=False)
    foreground_probe: Callable[[], bool | None] | None = field(default=None, init=False, compare=False, repr=False)
