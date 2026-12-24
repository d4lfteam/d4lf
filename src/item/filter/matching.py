import logging
import sys
from typing import TYPE_CHECKING

from src.game_data import ItemRarity
from src.item.data.affix import Affix, AffixType
from src.item.data.aspect import Aspect  # ruff:ignore[TC001]
from src.item.models import FilterResult, MatchedFilter

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.item.models import Item
    from src.profiles import (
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
    if not unique_aspects:
        return item.rarity not in [ItemRarity.Unique, ItemRarity.Mythic]
    return any(aspect_or_affix_matches(unique_aspect, item.aspect) for unique_aspect in unique_aspects)


def _match_count_group(
    count_group: AffixFilterCountModel, item_affixes: list[Affix], *, uncapped: bool = False
) -> list[tuple[AffixFilterModel, Affix]]:
    limit = sys.maxsize if uncapped else count_group.max_count
    by_name = {affix.name: affix for affix in item_affixes}
    # With one candidate per name, the first eligible rule always wins ties.
    if len(by_name) == len(item_affixes):
        matches = []
        for expected in count_group.count:
            if len(matches) == limit:
                break
            candidate = by_name.get(expected.name)
            if candidate is not None and aspect_or_affix_matches(expected, candidate):
                matches.append((expected, candidate))
                del by_name[expected.name]
        if not uncapped or len(matches) >= count_group.min_count:
            return matches

    indices_by_name: dict[str, list[int]] = {}
    for item_index, affix in enumerate(item_affixes):
        indices_by_name.setdefault(affix.name, []).append(item_index)

    candidates: list[tuple[AffixFilterModel, list[int]]] = []
    candidate_item_indices: set[int] = set()
    for expected in count_group.count:
        indices = [
            index
            for index in indices_by_name.get(expected.name, [])
            if aspect_or_affix_matches(expected, item_affixes[index])
        ]
        candidates.append((expected, indices))
        candidate_item_indices.update(indices)

    match_limit = min(limit, len(candidate_item_indices))
    best_matches: list[tuple[AffixFilterModel, Affix]] = []

    def search(expected_index: int, used_item_indices: set[int], matches: list[tuple[AffixFilterModel, Affix]]) -> bool:
        nonlocal best_matches
        possible_count = len(matches) + len(candidates) - expected_index
        if possible_count < count_group.min_count:
            return False
        if len(matches) > len(best_matches):
            best_matches = matches.copy()
        if len(matches) == match_limit:
            return True
        if possible_count <= len(best_matches):
            return False

        # Keep the original candidate order so tied matches select the same affixes and GA flags.
        expected, indices = candidates[expected_index]
        for item_index in indices:
            if item_index not in used_item_indices and search(
                expected_index + 1, used_item_indices | {item_index}, [*matches, (expected, item_affixes[item_index])]
            ):
                return True
        return search(expected_index + 1, used_item_indices, matches)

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

        if min_greater_affix_count > 0 and (
            want_greater_count := sum(expected.want_greater for expected in count_group.count)
        ):
            if min_greater_affix_count > want_greater_count:
                for expected, matched_item_affix in best_matches:
                    if expected.want_greater and matched_item_affix.type != AffixType.greater:
                        return []
            else:
                flagged_ga_count = sum(
                    1
                    for expected, matched in best_matches
                    if expected.want_greater and matched.type == AffixType.greater
                )
                if flagged_ga_count < min_greater_affix_count:
                    return []
        result.extend(matched for _, matched in best_matches)
    return result


def missing_affix_names(expected_affixes: list[AffixFilterCountModel], item_affixes: list[Affix]) -> list[str]:
    missing: list[str] = []
    for count_group in expected_affixes:
        matched_ids = {id(expected) for expected, _ in _match_count_group(count_group, item_affixes, uncapped=True)}
        missing.extend(expected.name for expected in count_group.count if id(expected) not in matched_ids)
    return missing


def greater_affix_count_ok(expected_min_count: int, item_affixes: list[Affix]) -> bool:
    return expected_min_count == 0 or expected_min_count <= len(
        [x for x in item_affixes if x.type == AffixType.greater]
    )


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


def aspect_or_affix_matches(
    expected: AffixFilterModel | AspectUniqueFilterModel, item_aspect: Aspect | Affix | None
) -> bool:
    if item_aspect is None or expected.name != item_aspect.name:
        return False
    if expected.value is not None and not _value_threshold_ok(expected.value, item_aspect):
        return False
    return (
        not expected.min_percent
        or (isinstance(item_aspect, Affix) and item_aspect.type == AffixType.greater)
        or roll_in_percent_range(expected.min_percent, item_aspect)
    )


def item_power_ok(min_power: int, item_power: int | None) -> bool:
    if item_power is None:
        return False
    return min_power <= item_power


def match_entry(
    name: str, item: Item, spec: ItemFilterModel | SealFilterModel | CharmFilterModel, pools: AffixPools
) -> MatchedFilter | None:
    # Callers put the explicit affixes first so inherents cannot satisfy the Greater Affix minimum.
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
