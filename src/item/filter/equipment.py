import logging
from typing import TYPE_CHECKING

from src.item import ASPECT_UPGRADES_LABEL
from src.item.data.affix import AffixType
from src.item.filter.matching import (
    greater_affix_count_ok,
    item_power_ok,
    item_type_ok,
    match_entry,
    roll_in_percent_range,
    single_entry,
)
from src.item.models import FilterResult, MatchedFilter
from src.settings import AspectFilterType, UnfilteredUniquesType

if TYPE_CHECKING:
    from src.item.filter.rules import EvaluationSettings, LoadedRules
    from src.item.models import Item

LOGGER = logging.getLogger(__name__)


def check_affixes(rules: LoadedRules, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    non_tempered_affixes = [affix for affix in item.affixes if affix.type != AffixType.tempered]
    for profile_name, profile_filter in rules.affix_filters.items():
        for filter_item in profile_filter:
            filter_name, filter_spec = single_entry(filter_item.root)
            if not item_type_ok(filter_spec.item_type, item.item_type) or not item_power_ok(
                filter_spec.min_power, item.power
            ):
                continue
            matched = match_entry(
                f"{profile_name}.{filter_name}",
                item,
                filter_spec,
                [(filter_spec.affix_pool, non_tempered_affixes), (filter_spec.inherent_pool, item.inherent)],
            )
            if matched is None:
                continue
            match_details = [
                f"{affix.name} (GA)" if affix.type == AffixType.greater else affix.name
                for affix in matched.matched_affixes
            ]
            LOGGER.info(f"{item.original_name} -- Matched {profile_name}.Affixes.{filter_name}: {match_details}")
            if filter_spec.unique_aspect:  # show the matched unique aspect
                LOGGER.info(f"{item.original_name} -- Matched {profile_name}.Affixes.{filter_name}: Unique aspect")
            res.keep = True
            res.matched.append(matched)
    return res


def check_aspect_upgrades(rules: LoadedRules, settings: EvaluationSettings, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    if item.codex_upgrade and rules.aspect_upgrade_filters:
        for profile_name, profile_filter in rules.aspect_upgrade_filters.items():
            if item.aspect and any(name == item.aspect.name for name in profile_filter):
                LOGGER.info(f"{item.original_name} -- Matched build-specific aspects that updates codex")
                res.keep = True
                res.matched.append(MatchedFilter(f"{profile_name}.{ASPECT_UPGRADES_LABEL}", aspect_match=True))
        if res.keep:
            return res
    if settings.keep_aspects == AspectFilterType.none or (
        settings.keep_aspects == AspectFilterType.upgrade and not item.codex_upgrade
    ):
        return res
    LOGGER.info(f"{item.original_name} -- Matched Aspects that updates codex")
    res.keep = True
    res.matched.append(MatchedFilter(ASPECT_UPGRADES_LABEL, aspect_match=True))
    return res


def check_global_unique_filter(rules: LoadedRules, settings: EvaluationSettings, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    if not rules.global_unique_filters:
        keep = settings.handle_uniques != UnfilteredUniquesType.junk
        return FilterResult(keep, [])
    for profile_name, profile_filter in rules.global_unique_filters.items():
        for filter_item in profile_filter:
            if item.aspect is None:
                continue
            if not item_power_ok(filter_item.min_power, item.power):
                continue
            if not greater_affix_count_ok(filter_item.min_greater_affix_count, item.affixes):
                continue
            if not roll_in_percent_range(filter_item.min_percent_of_aspect, item.aspect):
                continue
            LOGGER.info(f"{item.original_name} -- Matched {profile_name}.GlobalUniques: {item.aspect.name}")
            res.keep = True
            matched_full_name = f"{profile_name}.{item.aspect.name}"
            if filter_item.profile_alias:
                matched_full_name = f"{filter_item.profile_alias}.{item.aspect.name}"
            res.matched.append(MatchedFilter(matched_full_name, aspect_match=True))
    return res
