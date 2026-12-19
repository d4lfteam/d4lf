from typing import cast

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from src.game_data import GameCatalog
from src.profiles.affixes import GlobalUniqueModel  # ruff:ignore[TC001]
from src.profiles.equipment import DynamicCharmFilterModel, DynamicItemFilterModel, DynamicSealFilterModel  # ruff:ignore[TC001]
from src.profiles.paragon import ParagonPayloadModel  # ruff:ignore[TC001]
from src.profiles.sigils import SigilFilterModel, TributeFilterModel
from src.type_aliases import JsonObject  # ruff:ignore[TC001]


class ProfileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    affixes: list[DynamicItemFilterModel] = Field(default=[], alias="Affixes")
    aspect_upgrades: list[str] = Field(default=[], alias="AspectUpgrades")
    charms: list[DynamicCharmFilterModel] = Field(default=[], alias="Charms")
    global_uniques: list[GlobalUniqueModel] = Field(default=[], alias="GlobalUniques")
    name: str
    seals: list[DynamicSealFilterModel] = Field(default=[], alias="Seals")
    sigils: SigilFilterModel = Field(default_factory=SigilFilterModel, alias="Sigils")
    tributes: TributeFilterModel | None = Field(default=None, alias="Tributes")
    paragon: ParagonPayloadModel | None = Field(default=None, alias="Paragon")

    @field_validator("aspect_upgrades")
    @classmethod
    def aspects_must_exist(cls, aspects: list[str]) -> list[str]:
        all_aspects_list = GameCatalog().aspect_list
        if missing := [x for x in aspects if x not in all_aspects_list]:
            msg = f"The following aspects in AspectUpgrades do not exist in our data: {', '.join(missing)}"
            raise ValueError(msg)
        return aspects

    @field_serializer("paragon", when_used="json-unless-none")
    def serialize_paragon(self, paragon: ParagonPayloadModel) -> JsonObject:
        return cast(
            "JsonObject", paragon.model_dump(mode="json", by_alias=True, exclude_none=True, exclude_defaults=True)
        )
