from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from pydantic import BaseModel, ValidationError
from pydantic_core import PydanticUndefined

from src.settings.loader import IniConfigLoader, IniConfigLoaderType
from src.settings.types import SettingValue

if TYPE_CHECKING:
    from src.settings.models import SectionModel

type CategorySetting = tuple[SectionModel, str, str]
type ResetChange = tuple[str, str, SettingValue]


@dataclass(frozen=True)
class SetValueResult:
    success: bool
    previous_value: SettingValue
    validation_error: str | None


class SettingsStore:
    def __init__(self, loader: IniConfigLoaderType | None = None) -> None:
        self._loader = loader or IniConfigLoader()

    def section_models(self) -> dict[str, SectionModel]:
        return self._loader.section_models

    def set_value(self, model: BaseModel, section: str, key: str, value: SettingValue) -> SetValueResult:
        previous_value = getattr(model, key)
        validated_values = model.model_dump(mode="python")
        validated_values[key] = value
        try:
            type(model)(**validated_values)
        except ValidationError as error:
            return SetValueResult(success=False, previous_value=previous_value, validation_error=str(error))

        self._loader.save_value(section, key, value)
        return SetValueResult(success=True, previous_value=previous_value, validation_error=None)

    def default_value_for(self, model: BaseModel, key: str) -> SettingValue:
        field = type(model).model_fields[key]
        if field.default is not PydanticUndefined:
            return cast("SettingValue", field.default)
        if field.default_factory is not None:
            validated_data = model.model_dump(mode="python")
            return cast("SettingValue", field.get_default(call_default_factory=True, validated_data=validated_data))
        return None

    def reset_category(self, settings: list[CategorySetting]) -> list[ResetChange]:
        reset_changes: list[ResetChange] = []
        for model, section, key in settings:
            reset_changes.append(self.reset_field(model, section, key))
        return reset_changes

    def reset_field(self, model: BaseModel, section: str, key: str) -> ResetChange:
        default_value = self.default_value_for(model, key)
        self._loader.save_value(section, key, default_value)
        return (section, key, default_value)

    def reset_all(self) -> None:
        self._loader.load(clear=True)
