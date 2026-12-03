import logging
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Literal

from src.game_data.catalog import GameCatalog
from src.game_data.rarity import ItemRarity

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.item import Item
    from src.profiles import SigilConditionModel

LOGGER = logging.getLogger(__name__)

SigilRuleTargetType = Literal["dungeon", "affix"]
SIGIL_RULE_TARGET_TYPES: tuple[SigilRuleTargetType, ...] = ("dungeon", "affix")


@dataclass(frozen=True, slots=True)
class SigilRuleTarget:
    name: str
    display: str
    target_type: SigilRuleTargetType
    known: bool = True


@dataclass(frozen=True, slots=True)
class SigilItem:
    name: str | None
    rarity: ItemRarity | None
    affix_names: frozenset[str]

    def matches(self, rule: SigilConditionModel) -> bool:
        if self.name != rule.name and rule.name not in self.affix_names:
            return False
        return not rule.condition or any(condition in self.affix_names for condition in rule.condition)


class SigilRules:
    def __init__(self) -> None:
        sigil_data = GameCatalog().affix_sigil_dict_all
        self._targets_by_type: dict[SigilRuleTargetType, tuple[SigilRuleTarget, ...]] = {
            "dungeon": self._build_targets(sigil_data["dungeons"], "dungeon"),
            "affix": self._build_targets(
                {**sigil_data["minor"], **sigil_data["major"], **sigil_data["positive"]}, "affix"
            ),
        }
        self._rarity_map: dict[str, str] = sigil_data["rarities"]
        self._canonical_to_target = {
            (target.target_type, target.name): target
            for targets in self._targets_by_type.values()
            for target in targets
        }
        self._display_to_target = {
            (target.target_type, target.display): target
            for targets in self._targets_by_type.values()
            for target in targets
        }

    @classmethod
    def default(cls) -> SigilRules:
        return _default_sigil_rules()

    def targets(self, target_type: SigilRuleTargetType) -> tuple[SigilRuleTarget, ...]:
        return self._targets_by_type[target_type]

    def target(
        self, value: str, *, target_type: SigilRuleTargetType | None = None, display: bool = False
    ) -> SigilRuleTarget:
        lookup = self._display_to_target if display else self._canonical_to_target
        candidate_types: tuple[SigilRuleTargetType, ...] = (target_type,) if target_type else SIGIL_RULE_TARGET_TYPES
        for candidate_type in candidate_types:
            if target := lookup.get((candidate_type, value)):
                return target
        return SigilRuleTarget(name=value, display=value, target_type=target_type or "affix", known=False)

    def for_item(self, item: Item) -> SigilItem:
        affix_names = [affix.name for affix in [*item.affixes, *item.inherent]]
        derived_rarity = self._derive_rarity(affix_names)
        if derived_rarity is None:
            LOGGER.debug(f"Could not resolve sigil rarity from affixes: {affix_names}")
        return SigilItem(name=item.name, rarity=derived_rarity, affix_names=frozenset(affix_names))

    @staticmethod
    def _build_targets(targets: dict[str, str], target_type: SigilRuleTargetType) -> tuple[SigilRuleTarget, ...]:
        return tuple(
            sorted(
                (
                    SigilRuleTarget(name=name, display=display, target_type=target_type)
                    for name, display in targets.items()
                ),
                key=lambda target: target.display.casefold(),
            )
        )

    def _derive_rarity(self, affix_names: Sequence[str]) -> ItemRarity | None:
        for affix_name in affix_names:
            if affix_name in self._rarity_map:
                return ItemRarity(self._rarity_map[affix_name].lower())
        return None


@cache
def _default_sigil_rules() -> SigilRules:
    return SigilRules()
