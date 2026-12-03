from pydantic import BaseModel, ConfigDict, Field, RootModel, field_validator, model_validator

from src.game_data import GameCatalog, ItemType
from src.perception import correct_name
from src.profiles.affixes import AffixFilterCountModel, AspectUniqueFilterModel  # ruff:ignore[TC001]
from src.profiles.validation import GreaterAffixCount, NonNegativeInt, Rarities  # ruff:ignore[TC001]
from src.profiles.validation.normalization import _parse_item_type_or_rarities, _validate_affix_pool_names
from src.type_aliases import JsonObject  # ruff:ignore[TC001]


class ItemFilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    affix_pool: list[AffixFilterCountModel] = Field(default=[], alias="affixPool")
    inherent_pool: list[AffixFilterCountModel] = Field(default=[], alias="inherentPool")
    item_type: list[ItemType] = Field(default=[], alias="itemType")
    min_greater_affix_count: GreaterAffixCount = Field(default=0, alias="minGreaterAffixCount")
    min_power: NonNegativeInt = Field(default=0, alias="minPower")
    rarities: Rarities = []
    unique_aspect: list[AspectUniqueFilterModel] = Field(default=[], alias="uniqueAspect")

    @field_validator("item_type", mode="before")
    @classmethod
    def parse_item_type(cls, data: str | ItemType | list[str | ItemType]) -> list[str]:
        return _parse_item_type_or_rarities(data)

    @field_validator("unique_aspect", mode="before")
    @classmethod
    def parse_unique_aspect(cls, data: JsonObject | list[JsonObject] | None) -> list[JsonObject]:
        if data is None or not data:
            return []
        if isinstance(data, dict):
            return [data]
        return data

    @model_validator(mode="after")
    def unique_aspect_names_must_be_unique(self) -> ItemFilterModel:
        if len({aspect.name for aspect in self.unique_aspect}) != len(self.unique_aspect):
            msg = "uniqueAspect names must be unique"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def affix_names_must_match_item_pool(self) -> ItemFilterModel:
        affix_dict = GameCatalog().affix_dict
        _validate_affix_pool_names(self.affix_pool, affix_dict, "affixPool")
        _validate_affix_pool_names(self.inherent_pool, affix_dict, "inherentPool")
        return self


DynamicItemFilterModel = RootModel[dict[str, ItemFilterModel]]


class _BaseSealOrCharmFilterModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    affix_pool: list[AffixFilterCountModel] = Field(default=[], alias="affixPool")
    min_greater_affix_count: GreaterAffixCount = Field(default=0, alias="minGreaterAffixCount")
    rarities: Rarities = []
    unique_aspect: list[AspectUniqueFilterModel] = Field(default=[], alias="uniqueAspect")

    @model_validator(mode="after")
    def unique_aspects_must_be_unique(self) -> _BaseSealOrCharmFilterModel:
        if len({aspect.name for aspect in self.unique_aspect}) != len(self.unique_aspect):
            msg = "uniqueAspect names must be unique"
            raise ValueError(msg)

        return self


class CharmFilterModel(_BaseSealOrCharmFilterModel):
    set: list[str] = Field(default=[], alias="set")

    @field_validator("set")
    @classmethod
    def set_must_exist(cls, sets: list[str]) -> list[str]:
        normalized_sets: list[str] = []
        for name in sets:
            normalized_name = correct_name(name)
            if normalized_name not in GameCatalog().set_list:
                msg = f"set {normalized_name} does not exist"
                raise ValueError(msg)
            normalized_sets.append(normalized_name)
        return normalized_sets

    @model_validator(mode="after")
    def set_and_unique_aspects_must_be_unique(self) -> CharmFilterModel:
        if len(set(self.set)) != len(self.set):
            msg = "set names must be unique"
            raise ValueError(msg)

        if self.set and self.unique_aspect:
            msg = "can't define both set and unique aspect"
            raise ValueError(msg)

        return self

    @model_validator(mode="after")
    def affix_names_must_match_charm_pool(self) -> CharmFilterModel:
        _validate_affix_pool_names(self.affix_pool, GameCatalog().charm_affix_dict, "affixPool")
        return self


class SealFilterModel(_BaseSealOrCharmFilterModel):
    @model_validator(mode="after")
    def affix_names_must_match_seal_pool(self) -> SealFilterModel:
        _validate_affix_pool_names(self.affix_pool, GameCatalog().seal_affix_dict, "affixPool")
        return self


DynamicCharmFilterModel = RootModel[dict[str, CharmFilterModel]]
DynamicSealFilterModel = RootModel[dict[str, SealFilterModel]]
