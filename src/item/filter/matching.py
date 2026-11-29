import logging
import sys
from typing import TYPE_CHECKING

from src.game_data import ItemRarity, ItemType
from src.item.data.affix import Affix, AffixType
from src.item.data.aspect import Aspect  # ruff:ignore[TC001]
from src.item.models import FilterResult, MatchedFilter

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.item.models import Item
    from src.profiles import (
        AffixAspectFilterModel,
        AffixFilterCountModel,
        AffixFilterModel,
        AspectUniqueFilterModel,
        CharmFilterModel,
        ItemFilterModel,
        SealFilterModel,
    )

    type AffixPools = list[tuple[list[AffixFilterCountModel], list[Affix]]]

LOGGER = logging.getLogger(__name__)


def single_entry[T](root: Mapping[str, T]) -> tuple[str, T]:
    name = next(iter(root.keys()))
    return name, root[name]


def keep_mythic(res: FilterResult, name: str | None, rarity: ItemRarity | None, kind: str, label: str) -> FilterResult:
    if not res.keep and rarity == ItemRarity.Mythic:
        LOGGER.info(f"{name} -- Matched mythic {kind}, always kept")
        res.keep = True
        res.matched.append(MatchedFilter(label))
    return res


def unique_aspects_match(item: Item, unique_aspects: list[AspectUniqueFilterModel]) -> bool:
    matched_unique_aspect = None  # model enforces aspect-name uniqueness
    for unique_aspect in unique_aspects:
        if aspect_or_affix_matches(expected_aspect=unique_aspect, item_aspect=item.aspect):
            matched_unique_aspect = unique_aspect
            break
    if unique_aspects and not matched_unique_aspect:
        return False
    if item.rarity in [ItemRarity.Unique, ItemRarity.Mythic] and not matched_unique_aspect:  # don't check affixes
        return False
    if matched_unique_aspect is None:
        return True
    if item.aspect is None:
        return False
    return roll_in_percent_range(
        expected_percent=matched_unique_aspect.min_percent_of_aspect, item_aspect_or_affix=item.aspect
    )


def _match_count_group(
    count_group: AffixFilterCountModel, item_affixes: list[Affix]
) -> list[tuple[AffixFilterModel, Affix]]:
    candidates = [
        [
            item_index
            for item_index, item_affix in enumerate(item_affixes)
            if aspect_or_affix_matches(expected, item_affix)
        ]
        for expected in count_group.count
    ]
    best_matches: list[tuple[AffixFilterModel, Affix]] = []

    def search(expected_index: int, used_item_indices: set[int], matches: list[tuple[AffixFilterModel, Affix]]) -> None:
        nonlocal best_matches
        if len(matches) > count_group.max_count:
            return
        if len(matches) + len(count_group.count) - expected_index < count_group.min_count:
            return
        if len(matches) > len(best_matches):
            best_matches = matches.copy()
        if expected_index == len(count_group.count):
            return

        expected = count_group.count[expected_index]
        for item_index in candidates[expected_index]:
            if item_index in used_item_indices:
                continue
            search(
                expected_index + 1, used_item_indices | {item_index}, [*matches, (expected, item_affixes[item_index])]
            )
        search(expected_index + 1, used_item_indices, matches)

    search(0, set(), [])
    return best_matches


def match_affixes_count(
    expected_affixes: list[AffixFilterCountModel], item_affixes: list[Affix], min_greater_affix_count: int = 0
) -> list[Affix]:
    result = []
    for count_group in expected_affixes:
        best_matches = _match_count_group(count_group, item_affixes)
        if len(best_matches) < count_group.min_count:
            return []

        want_greater_affixes = [a for a in count_group.count if getattr(a, "want_greater", False)]
        want_greater_count = len(want_greater_affixes)
        if want_greater_count > 0 and min_greater_affix_count > 0:
            if min_greater_affix_count > want_greater_count:  # all flagged affixes must be GAs
                for expected, matched_item_affix in best_matches:
                    if expected.want_greater and matched_item_affix.type != AffixType.greater:
                        return []
            else:
                flagged_ga_count = sum(
                    1
                    for expected, matched in best_matches
                    if expected.want_greater and matched.type == AffixType.greater
                )
                if flagged_ga_count < min_greater_affix_count:  # not enough flagged affixes are GAs
                    return []
        result.extend(matched for _, matched in best_matches)
    return result


def missing_affix_names(expected_affixes: list[AffixFilterCountModel], item_affixes: list[Affix]) -> list[str]:
    missing: list[str] = []
    for count_group in expected_affixes:
        uncapped_group = count_group.model_copy(update={"max_count": sys.maxsize})
        matched_ids = {id(expected) for expected, _ in _match_count_group(uncapped_group, item_affixes)}
        missing.extend(expected.name for expected in count_group.count if id(expected) not in matched_ids)
    return missing


def greater_affix_count_ok(expected_min_count: int, item_affixes: list[Affix]) -> bool:
    return expected_min_count <= len([x for x in item_affixes if x.type == AffixType.greater])


def roll_in_percent_range(expected_percent: int, item_aspect_or_affix: Aspect | Affix) -> bool:
    min_value = item_aspect_or_affix.min_value
    max_value = item_aspect_or_affix.max_value
    value = item_aspect_or_affix.value
    if expected_percent == 0 or max_value is None or min_value is None:
        return True
    if value is None:
        return False
    if max_value == min_value:
        return True
    if not _is_smaller_roll_better(item_aspect_or_affix):
        percent_float = expected_percent / 100.0
        return (value - min_value) / (max_value - min_value) >= percent_float
    percent_float = (100 - expected_percent) / 100.0
    return (value - max_value) / (min_value - max_value) <= percent_float


def _is_smaller_roll_better(item_aspect_or_affix: Aspect | Affix) -> bool:
    return (
        item_aspect_or_affix.max_value is not None
        and item_aspect_or_affix.min_value is not None
        and item_aspect_or_affix.max_value < item_aspect_or_affix.min_value
    )


def _value_threshold_ok(expected_value: float, item_aspect_or_affix: Aspect | Affix) -> bool:
    if item_aspect_or_affix.value is None:
        return False
    if _is_smaller_roll_better(item_aspect_or_affix):
        return item_aspect_or_affix.value <= expected_value
    return item_aspect_or_affix.value >= expected_value


def aspect_or_affix_matches(expected_aspect: AffixAspectFilterModel | None, item_aspect: Aspect | Affix | None) -> bool:
    if expected_aspect is None:
        return True
    if item_aspect is None or expected_aspect.name != item_aspect.name:
        return False
    if expected_aspect.value is not None and not _value_threshold_ok(expected_aspect.value, item_aspect):
        return False
    expected_affix_percent = getattr(expected_aspect, "min_percent_of_affix", 0)
    if expected_affix_percent:
        if isinstance(item_aspect, Affix) and item_aspect.type == AffixType.greater:
            return True
        if not roll_in_percent_range(expected_affix_percent, item_aspect):
            return False
    return True


def item_power_ok(min_power: int, item_power: int | None) -> bool:
    if item_power is None:
        return False
    return min_power <= item_power


def item_type_ok(expected_item_types: list[ItemType], item_type: ItemType | None) -> bool:
    if not expected_item_types:
        return True
    return item_type in expected_item_types


def match_entry(
    name: str, item: Item, spec: ItemFilterModel | SealFilterModel | CharmFilterModel, pools: AffixPools
) -> MatchedFilter | None:
    """Match one filter entry; ``pools`` pairs each affix pool with the item affixes it is matched against.

    The minimum greater affix count is checked against the affixes of the first pool.
    """
    if spec.rarities and item.rarity not in spec.rarities:
        return None
    if not greater_affix_count_ok(spec.min_greater_affix_count, pools[0][1]):
        return None
    if not unique_aspects_match(item, spec.unique_aspect):
        return None
    matched: list[Affix] = []
    for pool, affixes in pools:
        if pool:
            if not (pool_matches := match_affixes_count(pool, affixes, spec.min_greater_affix_count)):
                return None
            matched += pool_matches
    missing = [missing_name for pool, affixes in pools for missing_name in missing_affix_names(pool, affixes)]
    return MatchedFilter(name, matched, aspect_match=bool(spec.unique_aspect), missing_affixes=missing)
