import logging
from typing import TYPE_CHECKING

from src.game_data import SigilRules
from src.item.filter.matching import keep_mythic, match_entry, single_entry
from src.item.models import FilterResult, MatchedFilter
from src.profiles import CharmFilterModel, SigilPriority
from src.settings import CosmeticFilterType

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from src.item.filter.rules import EvaluationSettings, LoadedRules
    from src.item.models import Item
    from src.profiles import DynamicCharmFilterModel, DynamicSealFilterModel

LOGGER = logging.getLogger(__name__)


def check_cosmetic(settings: EvaluationSettings, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    if CosmeticFilterType(settings.handle_cosmetics) == CosmeticFilterType.junk or not item.cosmetic_upgrade:
        return res
    LOGGER.info(f"{item.original_name} -- Matched new cosmetic")
    res.keep = True
    res.matched.append(MatchedFilter("Cosmetics"))
    return res


def check_sigil(rules: LoadedRules, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    sigil_item = SigilRules.default().for_item(item)
    if not rules.sigil_filters.items():
        LOGGER.info(f"{item.original_name} -- Matched Sigils")
        res.keep = True
        res.matched.append(MatchedFilter("Sigils not filtered"))
    for profile_name, profile_filter in rules.sigil_filters.items():
        blacklist_empty = not profile_filter.blacklist
        is_in_blacklist = any(sigil_item.matches(rule) for rule in profile_filter.blacklist)
        blacklist_ok = True if blacklist_empty else not is_in_blacklist
        whitelist_empty = not profile_filter.whitelist
        is_in_whitelist = any(sigil_item.matches(rule) for rule in profile_filter.whitelist)
        rarity_match = bool(profile_filter.rarities) and (
            sigil_item.rarity is not None and sigil_item.rarity in profile_filter.rarities
        )
        if profile_filter.rarities and not rarity_match and not is_in_whitelist:
            continue
        whitelist_ok = True if whitelist_empty else is_in_whitelist or rarity_match
        if (blacklist_empty and not whitelist_empty and not whitelist_ok) or (
            whitelist_empty and not blacklist_empty and not blacklist_ok
        ):
            continue
        if not blacklist_empty and not whitelist_empty:
            if not blacklist_ok and not whitelist_ok:
                continue
            if is_in_blacklist and is_in_whitelist:
                if profile_filter.priority == SigilPriority.whitelist and not whitelist_ok:
                    continue
                if profile_filter.priority == SigilPriority.blacklist and not blacklist_ok:
                    continue
            elif (is_in_blacklist and not blacklist_ok) or (not is_in_whitelist and not whitelist_ok):
                continue
        LOGGER.info(f"{item.original_name} -- Matched {profile_name}.Sigils")
        res.keep = True
        res.matched.append(MatchedFilter(f"{profile_name}"))
    return keep_mythic(res, item.original_name, sigil_item.rarity, "sigil", "Mythic Sigil")


def check_seal_charm_filters(
    seal_or_charm: Item,
    seal_or_charm_filters: Mapping[str, Sequence[DynamicSealFilterModel | DynamicCharmFilterModel]],
    section_name: str,
    mythic_name: str,
) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    for profile_name, profile_filter in seal_or_charm_filters.items():
        for filter_item in profile_filter:
            filter_name, filter_spec = single_entry(filter_item.root)
            full_name = f"{profile_name}.{section_name}.{filter_name}"
            matched = match_entry(
                full_name, seal_or_charm, filter_spec, [(filter_spec.affix_pool, seal_or_charm.affixes)]
            )
            if matched is None:
                continue
            if (
                isinstance(filter_spec, CharmFilterModel) and filter_spec.set
            ):  # charms match either a set or unique aspect
                if seal_or_charm.set is None or seal_or_charm.set not in filter_spec.set:
                    continue
                matched.set_match = True
            LOGGER.info(
                f"{seal_or_charm.original_name} -- Matched {full_name}: "
                f"{[affix.name for affix in matched.matched_affixes]}"
            )
            if matched.aspect_match or matched.set_match:
                LOGGER.info(
                    f"{seal_or_charm.original_name} -- Matched {full_name}: "
                    f"{'Unique aspect' if matched.aspect_match else 'Set'}"
                )
            res.keep = True
            res.matched.append(matched)
    return keep_mythic(res, seal_or_charm.original_name, seal_or_charm.rarity, section_name.lower(), mythic_name)


def check_tribute(rules: LoadedRules, item: Item) -> FilterResult:
    res = FilterResult(keep=False, matched=[])
    if not rules.tribute_filters.items():
        LOGGER.info(f"{item.original_name} -- Matched Tributes")
        res.keep = True
        res.matched.append(MatchedFilter("Tributes not filtered"))
    for profile_name, filter_item in rules.tribute_filters.items():
        name_match = (
            item.name is not None
            and bool(filter_item.name)
            and any(item.name.startswith(name) for name in filter_item.name)
        )
        rarity_match = bool(filter_item.rarities) and item.rarity in filter_item.rarities
        if not name_match and not rarity_match:
            continue
        LOGGER.info(f"{item.original_name} -- Matched {profile_name}.Tributes")
        res.keep = True
        res.matched.append(MatchedFilter(f"{profile_name}"))
    return keep_mythic(res, item.original_name, item.rarity, "tribute", "Mythic Tribute")
