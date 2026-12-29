import enum

from pydantic import Field, field_validator, model_validator

from src.game_data import GameCatalog, SigilRules
from src.profiles.validation import ProfileSectionModel, Rarities
from src.type_aliases import JsonObject  # ruff:ignore[TC001]


class SigilPriority(enum.StrEnum):
    blacklist = enum.auto()
    whitelist = enum.auto()


class SigilConditionModel(ProfileSectionModel):
    name: str
    condition: list[str] = Field(default=[])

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
            return {"name": name, "condition": conditions}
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


class SigilFilterModel(ProfileSectionModel):
    blacklist: list[SigilConditionModel] = Field(default=[])
    priority: SigilPriority = SigilPriority.blacklist
    rarities: Rarities = Field(default=[])
    whitelist: list[SigilConditionModel] = Field(default=[])

    @model_validator(mode="after")
    def data_integrity(self) -> SigilFilterModel:
        allowed = {(rule.name, tuple(rule.condition)) for rule in self.whitelist}
        errors = [item for item in self.blacklist if (item.name, tuple(item.condition)) in allowed]
        if errors:
            msg = f"blacklist and whitelist must not overlap: {errors}"
            raise ValueError(msg)
        return self


class TributeFilterModel(ProfileSectionModel):
    name: list[str] = Field(default=[])
    rarities: Rarities = Field(default=[])

    @field_validator("name", mode="before")
    @classmethod
    def parse_names(cls, data: str | list[str] | None) -> list[str]:
        tribute_dict = GameCatalog().tribute_dict
        normalized_names: list[str] = []
        for name in [data] if isinstance(data, str) else data or []:
            if not name:
                continue
            candidates = (name, f"tribute_of_{name}")
            tribute = next((candidate for candidate in candidates if candidate in tribute_dict), None)
            if tribute is None:
                msg = f"No tribute named {' or '.join(candidates)} exists"
                raise ValueError(msg)
            normalized_names.append(tribute)
        return normalized_names
