import enum
from dataclasses import dataclass, field


class AffixType(enum.Enum):
    greater = enum.auto()
    inherent = enum.auto()
    normal = enum.auto()
    tempered = enum.auto()


@dataclass
class Affix:
    max_value: float | None = None
    min_value: float | None = None
    name: str = ""
    text: str = field(default="", compare=False)
    type: AffixType = AffixType.normal
    value: float | None = None
