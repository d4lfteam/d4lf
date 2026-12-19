from dataclasses import dataclass, field


@dataclass
class Aspect:
    name: str
    min_value: float | None = field(default=None, compare=False)
    max_value: float | None = field(default=None, compare=False)
    text: str = field(default="", compare=False)
    value: float | None = None
