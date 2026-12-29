from typing import TYPE_CHECKING, Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from src.game_data import ItemRarity

if TYPE_CHECKING:
    from collections.abc import Sequence

MAX_PERCENT = 100
MAX_GREATER_AFFIX_COUNT = 4


class ProfileSectionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)


def _validate_non_negative(v: int) -> int:
    if v < 0:
        msg = "must be greater than zero"
        raise ValueError(msg)
    return v


def _validate_percent(v: int) -> int:
    _validate_non_negative(v)
    if v > MAX_PERCENT:
        msg = "must be less than or equal to 100"
        raise ValueError(msg)
    return v


def _validate_greater_affix_count(v: int) -> int:
    if not 0 <= v <= MAX_GREATER_AFFIX_COUNT:
        msg = "must be in [0, 4]"
        raise ValueError(msg)
    return v


def _normalize_rarities(data: str | ItemRarity | int | Sequence[str | ItemRarity | int]) -> list[str]:
    values = [data] if isinstance(data, (str, ItemRarity, int)) else data
    normalized: list[str] = []
    for value in values:
        text = value.value if isinstance(value, ItemRarity) else value
        if not isinstance(text, str):
            msg = "rarities must be strings or item rarity values"
            raise ValueError(msg)
        normalized.append(text.lower())
    return normalized


NonNegativeInt = Annotated[int, AfterValidator(_validate_non_negative)]
Percent = Annotated[int, AfterValidator(_validate_percent)]
GreaterAffixCount = Annotated[int, AfterValidator(_validate_greater_affix_count)]
Rarities = Annotated[
    list[ItemRarity],
    BeforeValidator(_normalize_rarities),
    Field(validation_alias="rarity", serialization_alias="rarity"),
]
