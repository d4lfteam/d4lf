import logging
import re
from typing import TYPE_CHECKING

from src.game_data import GameCatalog, ItemRarity, ItemType
from src.importing.filters import create_charm_filter, create_seal_filter, is_unique_like_rarity, match_to_enum
from src.perception import correct_name

if TYPE_CHECKING:
    from src.importing.pipeline import Variant
    from src.item import Affix

LOGGER = logging.getLogger(__name__)
POSSESSIVE_REGEX = re.compile(r"(\w+)'s? (.+)")


def add_talisman(
    variant: Variant, item_type: ItemType, item_name: str, rarity: str, affixes: list[Affix], require_gas: bool
) -> None:
    unique_name = item_name if is_unique_like_rarity(rarity) else None
    set_name = _charm_set_name(item_name) if item_type == ItemType.Charm else None
    # The catalog calls every charm below unique "normal", so only the set tells the rarity.
    filter_rarity = ItemRarity.Set if set_name is not None else match_to_enum(ItemRarity, rarity)
    if not affixes and unique_name is None and set_name is None and filter_rarity is None:
        LOGGER.warning(f"Skipping {item_name} because it had no supported affixes, unique aspect, set, or rarity.")
        return
    if item_type == ItemType.Charm:
        talisman = create_charm_filter(affixes, require_gas, unique_name, set_name)
        variant.charm_filters.append(talisman)
    else:
        talisman = create_seal_filter(affixes, require_gas, unique_name)
        variant.seal_filters.append(talisman)
    talisman.rarities = [filter_rarity] if filter_rarity else []


def _charm_set_name(label: str) -> str | None:
    # Labels shorten the set: "Fer of the Crucible" belongs to Berserker's Crucible.
    set_label = label.partition(" of ")[2].removeprefix("the ")
    names = [correct_name(set_label)]
    if (possessive := POSSESSIVE_REGEX.fullmatch(set_label)) is not None:
        names.append(correct_name(f"{possessive[2]} of {possessive[1]}"))
    sets = GameCatalog().set_list
    for name in filter(None, names):
        if name in sets:
            return name
        candidates = [set_name for set_name in sets if name in set_name]
        if len(candidates) == 1:
            return candidates[0]
    return None
