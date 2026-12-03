from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from src.game_data import GameCatalog
from src.profiles.affixes import GlobalUniqueModel  # ruff:ignore[TC001]
from src.profiles.equipment import DynamicCharmFilterModel, DynamicItemFilterModel, DynamicSealFilterModel  # ruff:ignore[TC001]
from src.profiles.paragon import ParagonPayloadModel  # ruff:ignore[TC001]
from src.profiles.sigils import SigilFilterModel, SigilPriority, TributeFilterModel
from src.profiles.validation.normalization import _as_string_keyed_dict, _first_present_key, _legacy_filter_values
from src.type_aliases import YamlObject, YamlValue  # ruff:ignore[TC001]


class ProfileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True)
    affixes: list[DynamicItemFilterModel] = Field(default=[], alias="Affixes")
    aspect_upgrades: list[str] = Field(default=[], alias="AspectUpgrades")
    charms: list[DynamicCharmFilterModel] = Field(default=[], alias="Charms")
    global_uniques: list[GlobalUniqueModel] = Field(default=[], alias="GlobalUniques")
    name: str
    seals: list[DynamicSealFilterModel] = Field(default=[], alias="Seals")
    sigils: SigilFilterModel = Field(
        default=SigilFilterModel(blacklist=[], whitelist=[], priority=SigilPriority.blacklist), alias="Sigils"
    )
    tributes: TributeFilterModel | None = Field(default=None, alias="Tributes")
    paragon: ParagonPayloadModel | None = Field(default=None, alias="Paragon")

    @model_validator(mode="before")
    @classmethod
    def migrate_list_tributes(cls, data: YamlValue) -> YamlValue:
        data_dict = _as_string_keyed_dict(data)
        if data_dict is None:
            return data
        key = _first_present_key(data_dict, "Tributes", "tributes")
        if key is None:
            return data
        tributes = data_dict[key]
        if not isinstance(tributes, list):
            return data
        names: list[YamlValue] = []
        rarities: list[YamlValue] = []
        for entry in tributes:
            entry_dict = _as_string_keyed_dict(entry)
            if entry_dict is None:
                msg = "Legacy Tributes entries must be mappings"
                raise ValueError(msg)
            unknown_keys = [key for key in entry_dict if key not in {"name", "rarity", "rarities"}]
            if unknown_keys:
                msg = f"Legacy Tributes entries contain unsupported keys: {unknown_keys}"
                raise ValueError(msg)
            if "rarity" in entry_dict and "rarities" in entry_dict:
                msg = "Legacy Tributes entries must not contain both rarity and rarities"
                raise ValueError(msg)
            for field, collected in (("name", names), ("rarity", rarities), ("rarities", rarities)):
                for value in _legacy_filter_values(entry_dict[field]) if field in entry_dict else []:
                    if value not in collected:
                        collected.append(value)
        return {**data_dict, key: {"name": names, "rarity": rarities} if names or rarities else {}}

    @field_validator("aspect_upgrades")
    @classmethod
    def aspects_must_exist(cls, aspects: list[str]) -> list[str]:
        all_aspects_list = GameCatalog().aspect_list
        if missing := [x for x in aspects if x not in all_aspects_list]:
            msg = f"The following aspects in AspectUpgrades do not exist in our data: {', '.join(missing)}"
            raise ValueError(msg)
        return aspects

    @model_validator(mode="before")
    @classmethod
    def normalize_paragon(cls, data: YamlValue) -> YamlValue:
        data_dict = _as_string_keyed_dict(data)
        if data_dict is None:
            return data

        key = _first_present_key(data_dict, "Paragon", "paragon")
        if key is None:
            return data

        paragon = data_dict[key]
        if not isinstance(paragon, list):
            return data
        if not paragon:
            return {**data_dict, key: None}
        if len(paragon) > 1:
            msg = "Paragon must contain at most one payload"
            raise ValueError(msg)
        paragon_payload = _as_string_keyed_dict(paragon[0])
        if paragon_payload is None:
            msg = "Paragon legacy list entries must be objects"
            raise ValueError(msg)
        normalized: YamlObject = {**data_dict, key: {**paragon_payload}}
        return normalized

    @field_serializer("paragon", when_used="json-unless-none")
    def serialize_paragon(self, paragon: ParagonPayloadModel) -> YamlObject:
        dumped = paragon.model_dump(mode="python", by_alias=True, exclude_none=True, exclude_defaults=True)
        serialized: YamlObject = {}
        for key, value in dumped.items():
            serialized[key] = value
        return serialized
