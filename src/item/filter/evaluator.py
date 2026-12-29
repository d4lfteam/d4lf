import logging
from typing import TYPE_CHECKING

from src.game_data import ItemRarity, ItemType, is_sigil
from src.item import MYTHICS_ALWAYS_KEPT_LABEL
from src.item.filter.equipment import check_affixes, check_aspect_upgrades, check_global_unique_filter
from src.item.filter.special import check_cosmetic, check_seal_charm_filters, check_sigil, check_tribute
from src.item.models import FilterResult, MatchedFilter
from src.settings import GeneralModel

if TYPE_CHECKING:
    from src.item.filter.rules import LoadedRules
    from src.item.models import Item

LOGGER = logging.getLogger(__name__)


class FilterEvaluator:
    def __init__(self, rules: LoadedRules, evaluation_settings: GeneralModel | None = None) -> None:
        self._rules = rules
        self.evaluation_settings = evaluation_settings or GeneralModel()

    @property
    def rules(self) -> LoadedRules:
        return self._rules

    def should_keep(self, item: Item) -> FilterResult:
        settings = self.evaluation_settings
        if is_sigil(item.item_type):
            if settings.filter_sigils:
                return check_sigil(self.rules, item)
        elif item.item_type == ItemType.Tribute:
            if settings.filter_tributes:
                return check_tribute(self.rules, item)
        elif item.item_type == ItemType.HoradricSeal:
            if settings.filter_seals:
                return check_seal_charm_filters(item, self.rules.seal_filters, "Seals", "Mythic Seal")
        elif item.item_type == ItemType.Charm:
            if settings.filter_charms:
                return check_seal_charm_filters(item, self.rules.charm_filters, "Charms", "Mythic Charm")
        elif item.item_type is None or item.power is None:
            return FilterResult()
        elif settings.filter_equipment:
            return self._check_equipment(item)
        LOGGER.debug("%s -- Skipped by loot filter override", item.original_name)
        return FilterResult(skipped=True)

    def _check_equipment(self, item: Item) -> FilterResult:
        result = check_affixes(self.rules, item)
        if result.keep:
            return result
        if item.rarity == ItemRarity.Legendary:
            result = check_aspect_upgrades(self.rules, self.evaluation_settings, item)
        elif item.rarity == ItemRarity.Unique:
            result = check_global_unique_filter(self.rules, self.evaluation_settings, item)
        elif item.rarity == ItemRarity.Mythic:
            result = FilterResult(
                keep=True, matched=[MatchedFilter(profile=MYTHICS_ALWAYS_KEPT_LABEL, aspect_match=True)]
            )
        if not result.keep:
            return check_cosmetic(self.evaluation_settings, item)
        return result
