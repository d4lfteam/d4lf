import logging
import sys
from typing import TYPE_CHECKING

from src.game_data import ItemRarity
from src.item.models import Affix, AffixType, FilterResult, MatchedFilter

if TYPE_CHECKING:
    from src.item.models import Aspect, Item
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
    group: AffixFilterCountModel, item_affixes: list[Affix], missing: list[str]
) -> list[tuple[AffixFilterModel, Affix]]:
    by_name = {affix.name: affix for affix in item_affixes}
    # With one candidate per name, the first eligible rule always wins ties.
    if len(by_name) == len(item_affixes):
        matches = []
        for expected in group.count:
            candidate = by_name.get(expected.name)
            if candidate is None or not aspect_or_affix_matches(expected, candidate):
                missing.append(expected.name)
            else:
                del by_name[expected.name]
                if len(matches) < group.max_count:
                    matches.append((expected, candidate))
        return matches

    matches = _assign_rows(group, item_affixes, group.max_count)
    if len(matches) < len(group.count):
        # A capped assignment may choose a different row than the full assignment.
        present = matches
        if len(matches) == group.max_count and len(matches) < len(item_affixes):
            present = _assign_rows(group, item_affixes, sys.maxsize)
        matched_ids = {id(rule) for rule, _ in present}
        missing.extend(rule.name for rule in group.count if id(rule) not in matched_ids)
    return matches


def _assign_rows(
    count_group: AffixFilterCountModel, item_affixes: list[Affix], limit: int
) -> list[tuple[AffixFilterModel, Affix]]:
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
    expected_affixes: list[AffixFilterCountModel],
    item_affixes: list[Affix],
    min_greater_affix_count: int = 0,
    *,
    missing: list[str] | None = None,
) -> list[Affix]:
    result = []
    if missing is None:
        missing = []
    for count_group in expected_affixes:
        best_matches = _match_count_group(count_group, item_affixes, missing)
        if len(best_matches) < count_group.min_count:
            return []

        if min_greater_affix_count:
            requested = sum(expected.want_greater for expected in count_group.count)
            if 0 < requested < min_greater_affix_count:
                if any(rule.want_greater and affix.type != AffixType.greater for rule, affix in best_matches):
                    return []
            elif requested:
                flagged = sum(rule.want_greater and affix.type == AffixType.greater for rule, affix in best_matches)
                if flagged < min_greater_affix_count:
                    return []
        for _, matched in best_matches:
            result.append(matched)
    return result


def greater_affix_count_ok(expected_min_count: int, item_affixes: list[Affix]) -> bool:
    return expected_min_count == 0 or expected_min_count <= sum(x.type == AffixType.greater for x in item_affixes)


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
    if max_value > min_value:
        percent_float = expected_percent / 100.0
        return (value - min_value) / (max_value - min_value) >= percent_float
    percent_float = (100 - expected_percent) / 100.0
    return (value - max_value) / (min_value - max_value) <= percent_float


def _value_threshold_ok(expected_value: float, roll: Aspect | Affix) -> bool:
    if roll.value is None:
        return False
    smaller_is_better = roll.max_value is not None and roll.min_value is not None and roll.max_value < roll.min_value
    return roll.value <= expected_value if smaller_is_better else roll.value >= expected_value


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
    return item_power is not None and min_power <= item_power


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
    missing: list[str] = []
    for pool, affixes in pools:
        if pool:
            if not (pool_matches := match_affixes_count(pool, affixes, spec.min_greater_affix_count, missing=missing)):
                return None
            matched += pool_matches
    return MatchedFilter(name, matched, aspect_match=bool(spec.unique_aspect), missing_affixes=missing)
