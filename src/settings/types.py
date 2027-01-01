from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.settings.models.core import MoveItemsType

# Enum settings are StrEnum members and therefore covered by str.
type SettingValue = bool | int | str | list[int] | list[str] | list[MoveItemsType] | tuple[int, int] | None
