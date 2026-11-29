import sys
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.game_data import GameCatalog
from src.profiles.validation import GreaterAffixCount, NonNegativeInt, Percent  # ruff:ignore[TC001]

AFFIX_LIST_MAX_LENGTH = 2
AFFIX_LIST_VALUE_LENGTH = 2


class AffixAspectFilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    value: float | None = None

    @model_validator(mode="before")
    @classmethod
    def parse_data(cls, data: str | list[str] | list[str | float] | dict[str, str | float]) -> dict[str, str | float]:
        if isinstance(data, dict):
            return data
        if isinstance(data, str):
            return {"name": data}
        if isinstance(data, list):
            if not data or len(data) > AFFIX_LIST_MAX_LENGTH:
                msg = "list, cannot be empty or larger than 2 items"
                raise ValueError(msg)
            result = {}
            if len(data) >= 1:
                result["name"] = data[0]
            if len(data) >= AFFIX_LIST_VALUE_LENGTH:
                result["value"] = data[1]
            return result
        msg = "must be str or list"
        raise ValueError(msg)


class _ThresholdFilterModel(AffixAspectFilterModel):
    """Filter whose explicit value and minimum-percent threshold are mutually exclusive."""

    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    percent_field: ClassVar[str]

    @property
    def min_percent(self) -> int:
        return int(getattr(self, self.percent_field))

    @min_percent.setter
    def min_percent(self, percent: int) -> None:
        setattr(self, self.percent_field, percent)

    @model_validator(mode="after")
    def value_and_percent_are_mutually_exclusive(self) -> Self:
        if self.value not in (None, 0) and self.min_percent:
            msg = f"value and {type(self).model_fields[self.percent_field].alias} cannot both be set"
            raise ValueError(msg)
        return self


class AffixFilterModel(_ThresholdFilterModel):
    percent_field: ClassVar[str] = "min_percent_of_affix"
    min_percent_of_affix: Percent = Field(default=0, alias="minPercentOfAffix")
    want_greater: bool = False

    @field_validator("name")
    @classmethod
    def name_must_exist(cls, name: str) -> str:
        if (
            name not in GameCatalog().affix_dict
            and name not in GameCatalog().charm_affix_dict
            and name not in GameCatalog().seal_affix_dict
        ):
            msg = f"affix {name} does not exist"
            raise ValueError(msg)
        return name


class AffixFilterCountModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    count: list[AffixFilterModel] = []
    max_count: NonNegativeInt = Field(default=sys.maxsize, alias="maxCount")
    min_count: NonNegativeInt = Field(default=0, alias="minCount")

    @model_validator(mode="after")
    def model_validator(self) -> AffixFilterCountModel:
        # If minCount and maxCount are not set, we assume that the lengths of the count list is the only thing that matters.
        # To not show up in the model.dict() we need to remove them from the model_fields_set property
        if "min_count" not in self.model_fields_set and "max_count" not in self.model_fields_set:
            self.min_count = len(self.count)
            self.max_count = len(self.count)
            self.model_fields_set.remove("min_count")
            self.model_fields_set.remove("max_count")
        if self.min_count > self.max_count:
            msg = "minCount must be smaller than maxCount"
            raise ValueError(msg)
        if not self.count:
            msg = "count must not be empty"
            raise ValueError(msg)
        return self


class AspectUniqueFilterModel(_ThresholdFilterModel):
    percent_field: ClassVar[str] = "min_percent_of_aspect"
    min_percent_of_aspect: Percent = Field(default=0, alias="minPercentOfAspect")

    @field_validator("name")
    @classmethod
    def name_must_exist(cls, name: str) -> str:
        # Ensure name is in format we expect
        name = name.lower().replace("'", "").replace(" ", "_").replace(",", "")

        if name not in GameCatalog().aspect_unique_dict:
            msg = f"aspect {name} does not exist"
            raise ValueError(msg)
        return name


class GlobalUniqueModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    profile_alias: str = Field(default="", alias="profileAlias")
    min_greater_affix_count: GreaterAffixCount = Field(default=0, alias="minGreaterAffixCount")
    min_percent_of_aspect: Percent = Field(default=0, alias="minPercentOfAspect")
    min_power: NonNegativeInt = Field(default=0, alias="minPower")
