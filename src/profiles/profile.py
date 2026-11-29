from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from src.game_data import GameCatalog
from src.profiles.affixes import GlobalUniqueModel  # ruff:ignore[TC001]
from src.profiles.equipment import DynamicCharmFilterModel, DynamicItemFilterModel, DynamicSealFilterModel  # ruff:ignore[TC001]
from src.profiles.paragon import ParagonPayloadModel  # ruff:ignore[TC001]
from src.profiles.sigils import SigilFilterModel, SigilPriority, TributeFilterModel
from src.profiles.validation.normalization import _as_string_keyed_dict, _legacy_filter_values
from src.type_aliases import YamlObject, YamlValue  # ruff:ignore[TC001]


def _first_present_key(data: dict[str, YamlValue], *keys: str) -> str | None:
    """Return the first of the accepted spellings of a profile key that the raw data uses."""
    return next((key for key in keys if key in data), None)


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
        """Merge legacy list-shaped Tributes into a single object."""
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

            raw_names = entry_dict.get("name")
            names_in_entry = _legacy_filter_values(raw_names) if "name" in entry_dict else []
            for name in names_in_entry:
                if name not in names:
                    names.append(name)

            raw_rarities = entry_dict.get("rarity", entry_dict.get("rarities"))
            rarities_in_entry = (
                _legacy_filter_values(raw_rarities) if "rarity" in entry_dict or "rarities" in entry_dict else []
            )
            for rarity in rarities_in_entry:
                if rarity not in rarities:
                    rarities.append(rarity)
        return {**data_dict, key: {"name": names, "rarity": rarities} if names or rarities else {}}

    @model_validator(mode="before")
    @classmethod
    def aspects_must_exist(cls, data: YamlValue) -> YamlValue:
        data_dict = _as_string_keyed_dict(data)
        if data_dict is None:
            return data

        aspect_key = _first_present_key(data_dict, "aspect_upgrades", "AspectUpgrades")
        if aspect_key is None:
            return data

        all_aspects_list = GameCatalog().aspect_list
        raw_aspects = data_dict[aspect_key]
        if not isinstance(raw_aspects, list):
            return data
        aspect_names: list[str] = []
        for aspect in raw_aspects:
            if not isinstance(aspect, str):
                return data
            aspect_names.append(aspect)
        aspects_not_in_all_aspects = [x for x in aspect_names if x not in all_aspects_list]
        if aspects_not_in_all_aspects:
            msg = f"The following aspects in AspectUpgrades do not exist in our data: {', '.join(aspects_not_in_all_aspects)}"
            raise ValueError(msg)

        return data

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
        if paragon is None:
            return data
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
    def serialize_paragon(self, paragon: ParagonPayloadModel | None) -> YamlObject | None:
        if paragon is None:
            return None
        dumped = paragon.model_dump(mode="python", by_alias=True, exclude_none=True, exclude_defaults=True)
        serialized: YamlObject = {}
        for key, value in dumped.items():
            serialized[key] = value
        return serialized
