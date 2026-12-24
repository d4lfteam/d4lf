from typing import TYPE_CHECKING

from src.game_data import GameCatalog
from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QWidget


def get_set_and_base_for_key(key: str, set_list: list[str]) -> tuple[str | None, str]:
    return _split_set(key, set(set_list))


def _split_set(key: str, sets: set[str]) -> tuple[str | None, str]:
    prefix, separator, _ = key.rpartition("_")
    while separator:
        if prefix in sets:
            return prefix, key[len(prefix) + 1 :]
        prefix, separator, _ = prefix.rpartition("_")
    return None, key


def get_affixes_for_set(affix_dict: dict[str, str], set_list: list[str], target_set: str | None) -> dict[str, str]:
    result = {}
    sets = set(set_list)
    for key, value in affix_dict.items():
        set_name, _ = _split_set(key, sets)
        if set_name == target_set:
            if set_name is not None:
                prefix = set_name.replace("_", " ") + " "
                result[key] = value.removeprefix(prefix)
            else:
                result[key] = value
    return result


def parent_config(widget: QWidget) -> ItemFilterModel | CharmFilterModel | SealFilterModel | None:
    current = widget
    while current:
        config = getattr(current, "config", None)
        if isinstance(config, ItemFilterModel | CharmFilterModel | SealFilterModel):
            return config
        current = current.parent()
    return None


def affix_dict_for_widget(widget: QWidget) -> dict[str, str]:
    config = parent_config(widget)
    if isinstance(config, SealFilterModel):
        return GameCatalog().seal_affix_dict
    if isinstance(config, CharmFilterModel):
        return GameCatalog().charm_affix_dict
    return GameCatalog().affix_dict
