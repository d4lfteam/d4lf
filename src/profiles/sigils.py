import enum

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from src.game_data import SigilRules
from src.profiles.validation import Rarities  # ruff:ignore[TC001]
from src.profiles.validation.normalization import _normalize_tribute_names
from src.type_aliases import JsonObject  # ruff:ignore[TC001]


class SigilPriority(enum.StrEnum):
    blacklist = enum.auto()
    whitelist = enum.auto()


class SigilConditionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    condition: list[str] = []

    @model_validator(mode="before")
    @classmethod
    def parse_data(cls, data: str | list[str] | JsonObject) -> JsonObject:
        if isinstance(data, dict):
            return data
        if isinstance(data, str):
            return {"name": data}
        if isinstance(data, list):
            if not data:
                msg = "list cannot be empty"
                raise ValueError(msg)
            name, *conditions = data
            return {"name": name, "condition": conditions} if conditions else {"name": name}
        msg = "must be str or list"
        raise ValueError(msg)

    @field_validator("condition", "name")
    @classmethod
    def name_must_exist(cls, names_in: str | list[str]) -> str | list[str]:
        names = [names_in] if isinstance(names_in, str) else names_in
        sigil_rules = SigilRules.default()
        errors = [name for name in names if not sigil_rules.target(name).known]
        if errors:
            msg = f"The following affixes/dungeons do not exist: {errors}"
            raise ValueError(msg)
        return names_in


class SigilFilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    blacklist: list[SigilConditionModel] = []
    priority: SigilPriority = SigilPriority.blacklist
    rarities: Rarities = []
    whitelist: list[SigilConditionModel] = []

    @model_validator(mode="after")
    def data_integrity(self) -> SigilFilterModel:
        allowed = {(rule.name, tuple(rule.condition)) for rule in self.whitelist}
        errors = [item for item in self.blacklist if (item.name, tuple(item.condition)) in allowed]
        if errors:
            msg = f"blacklist and whitelist must not overlap: {errors}"
            raise ValueError(msg)
        return self


class TributeFilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    name: list[str] = []
    rarities: Rarities = Field(default=[], validation_alias=AliasChoices("rarity", "rarities"))

    @field_validator("name", mode="before")
    @classmethod
    def parse_names(cls, data: str | list[str] | None) -> list[str]:
        return _normalize_tribute_names(data)
