from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING

from src.game_data import ItemType
from src.settings import AspectFilterType, CosmeticFilterType, UnfilteredUniquesType

if TYPE_CHECKING:
    from src.game_data import SigilItem
    from src.profiles import (
        DynamicCharmFilterModel,
        DynamicItemFilterModel,
        DynamicSealFilterModel,
        GlobalUniqueModel,
        ItemFilterModel,
        ParagonPayloadModel,
        SigilConditionModel,
        SigilFilterModel,
        TributeFilterModel,
    )
    from src.settings import IniConfigLoaderType


class SigilConditions:
    def __init__(self, rules: list[SigilConditionModel]) -> None:
        self.names = frozenset(rule.name for rule in rules if not rule.condition)
        self.conditional = [rule for rule in rules if rule.condition]

    def matches(self, item: SigilItem) -> bool:
        if item.name in self.names or not self.names.isdisjoint(item.affix_names):
            return True
        return bool(self.conditional) and any(item.matches(rule) for rule in self.conditional)


@dataclass(frozen=True)
class LoadedRules:
    # Swap the entire snapshot on reload so evaluations cannot see partially loaded rules.

    affix_filters: dict[str, list[DynamicItemFilterModel]] = field(default_factory=dict)
    aspect_upgrade_filters: dict[str, list[str]] = field(default_factory=dict)
    paragon_filters: dict[str, ParagonPayloadModel] = field(default_factory=dict)
    global_unique_filters: dict[str, list[GlobalUniqueModel]] = field(default_factory=dict)
    seal_filters: dict[str, list[DynamicSealFilterModel]] = field(default_factory=dict)
    charm_filters: dict[str, list[DynamicCharmFilterModel]] = field(default_factory=dict)
    sigil_filters: dict[str, SigilFilterModel] = field(default_factory=dict)
    tribute_filters: dict[str, TributeFilterModel] = field(default_factory=dict)

    @cached_property
    def sigil_conditions(self) -> list[tuple[str, SigilFilterModel, SigilConditions, SigilConditions]]:
        return [
            (name, spec, SigilConditions(spec.whitelist), SigilConditions(spec.blacklist))
            for name, spec in self.sigil_filters.items()
        ]

    @cached_property
    def equipment_by_type(self) -> dict[ItemType | None, list[tuple[str, str, ItemFilterModel]]]:
        result: dict[ItemType | None, list[tuple[str, str, ItemFilterModel]]] = {None: []}
        for kind in ItemType:
            result[kind] = []
        for profile, filters in self.affix_filters.items():
            for entry in filters:
                name, spec = next(iter(entry.root.items()))
                for kind in dict.fromkeys(spec.item_type) if spec.item_type else result:
                    result[kind].append((profile, name, spec))
        return result

    @cached_property
    def aspect_profiles(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for profile, names in self.aspect_upgrade_filters.items():
            for name in dict.fromkeys(names):
                result.setdefault(name, []).append(profile)
        return result

    @property
    def has_profile_rules(self) -> bool:
        return any(
            (
                self.affix_filters,
                self.aspect_upgrade_filters,
                self.paragon_filters,
                self.global_unique_filters,
                self.seal_filters,
                self.charm_filters,
                self.sigil_filters,
                self.tribute_filters,
            )
        )


@dataclass(frozen=True)
class EvaluationSettings:
    filter_equipment: bool = True
    filter_sigils: bool = True
    filter_tributes: bool = True
    filter_seals: bool = True
    filter_charms: bool = True
    handle_cosmetics: CosmeticFilterType = CosmeticFilterType.ignore
    keep_aspects: AspectFilterType = AspectFilterType.upgrade
    handle_uniques: UnfilteredUniquesType = UnfilteredUniquesType.favorite

    @classmethod
    def from_settings(cls, settings: IniConfigLoaderType) -> EvaluationSettings:
        general = settings.general
        return cls(
            filter_equipment=general.filter_equipment,
            filter_sigils=general.filter_sigils,
            filter_tributes=general.filter_tributes,
            filter_seals=general.filter_seals,
            filter_charms=general.filter_charms,
            handle_cosmetics=general.handle_cosmetics,
            keep_aspects=general.keep_aspects,
            handle_uniques=general.handle_uniques,
        )
