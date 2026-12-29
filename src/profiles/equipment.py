from typing import Annotated

from pydantic import AfterValidator, Field, RootModel, field_validator, model_validator

from src.game_data import GameCatalog, ItemType
from src.perception import correct_name
from src.profiles.affixes import AffixFilterCountModel, AspectUniqueFilterModel
from src.profiles.validation import GreaterAffixCount, NonNegativeInt, ProfileSectionModel, Rarities


def _unique_aspects(aspects: list[AspectUniqueFilterModel]) -> list[AspectUniqueFilterModel]:
    if len({aspect.name for aspect in aspects}) != len(aspects):
        msg = "uniqueAspect names must be unique"
        raise ValueError(msg)
    return aspects


def _validate_affix_pool_names(
    affix_pool: list[AffixFilterCountModel], valid_affixes: dict[str, str], field_name: str
) -> None:
    invalid_affix_names = sorted(
        {affix.name for affix_group in affix_pool for affix in affix_group.count if affix.name not in valid_affixes}
    )
    if invalid_affix_names:
        msg = f"{field_name} affix {', '.join(invalid_affix_names)} does not exist"
        raise ValueError(msg)


UniqueAspects = Annotated[list[AspectUniqueFilterModel], AfterValidator(_unique_aspects)]


class ItemFilterModel(ProfileSectionModel):
    affix_pool: list[AffixFilterCountModel] = Field(default=[], alias="affixPool")
    inherent_pool: list[AffixFilterCountModel] = Field(default=[], alias="inherentPool")
    item_type: list[ItemType] = Field(default=[], alias="itemType")
    min_greater_affix_count: GreaterAffixCount = Field(default=0, alias="minGreaterAffixCount")
    min_power: NonNegativeInt = Field(default=0, alias="minPower")
    rarities: Rarities = Field(default=[])
    unique_aspect: UniqueAspects = Field(default=[], alias="uniqueAspect")

    @field_validator("item_type", mode="before")
    @classmethod
    def parse_item_type(cls, data: str | ItemType | list[str | ItemType]) -> list[str | ItemType]:
        values = [data] if isinstance(data, (str, ItemType)) else data
        catalog = GameCatalog()
        return [
            value if isinstance(value, ItemType) else catalog.item_type_from_text(value) or value for value in values
        ]

    @model_validator(mode="after")
    def affix_names_must_match_item_pool(self) -> ItemFilterModel:
        affix_dict = GameCatalog().affix_dict
        _validate_affix_pool_names(self.affix_pool, affix_dict, "affixPool")
        _validate_affix_pool_names(self.inherent_pool, affix_dict, "inherentPool")
        return self


DynamicItemFilterModel = RootModel[dict[str, ItemFilterModel]]


class _BaseSealOrCharmFilterModel(ProfileSectionModel):
    affix_pool: list[AffixFilterCountModel] = Field(default=[], alias="affixPool")
    min_greater_affix_count: GreaterAffixCount = Field(default=0, alias="minGreaterAffixCount")
    rarities: Rarities = Field(default=[])
    unique_aspect: UniqueAspects = Field(default=[], alias="uniqueAspect")


class CharmFilterModel(_BaseSealOrCharmFilterModel):
    set: list[str] = Field(default=[])

    @field_validator("set")
    @classmethod
    def set_must_exist(cls, sets: list[str]) -> list[str]:
        normalized_sets = [correct_name(name) for name in sets]
        for name in normalized_sets:
            if name not in GameCatalog().set_list:
                msg = f"set {name} does not exist"
                raise ValueError(msg)
        return normalized_sets

    @model_validator(mode="after")
    def validate_charm(self) -> CharmFilterModel:
        if len(set(self.set)) != len(self.set):
            msg = "set names must be unique"
            raise ValueError(msg)

        if self.set and self.unique_aspect:
            msg = "can't define both set and unique aspect"
            raise ValueError(msg)

        _validate_affix_pool_names(self.affix_pool, GameCatalog().charm_affix_dict, "affixPool")
        return self


class SealFilterModel(_BaseSealOrCharmFilterModel):
    @model_validator(mode="after")
    def affix_names_must_match_seal_pool(self) -> SealFilterModel:
        _validate_affix_pool_names(self.affix_pool, GameCatalog().seal_affix_dict, "affixPool")
        return self


DynamicCharmFilterModel = RootModel[dict[str, CharmFilterModel]]
DynamicSealFilterModel = RootModel[dict[str, SealFilterModel]]
