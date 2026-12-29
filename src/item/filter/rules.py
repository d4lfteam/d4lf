from dataclasses import dataclass, field, fields
from functools import cached_property
from typing import TYPE_CHECKING

from src.game_data import ItemType
from src.item import ASPECT_UPGRADES_LABEL

if TYPE_CHECKING:
    from src.game_data import SigilItem
    from src.profiles import (
        DynamicCharmFilterModel,
        DynamicItemFilterModel,
        DynamicSealFilterModel,
        GlobalUniqueModel,
        ItemFilterModel,
        ParagonPayloadModel,
        ProfileModel,
        SigilConditionModel,
        SigilFilterModel,
        TributeFilterModel,
    )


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
        result: dict[ItemType | None, list[tuple[str, str, ItemFilterModel]]] = {kind: [] for kind in (None, *ItemType)}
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
        return any(getattr(self, section.name) for section in fields(self))

    def add_profile(self, profile: ProfileModel, paragon_name: str) -> list[str]:
        name = profile.name
        sections: list[str] = []
        if profile.affixes:
            self.affix_filters[name] = profile.affixes
            sections.append("Affixes")
        if profile.aspect_upgrades:
            self.aspect_upgrade_filters[name] = profile.aspect_upgrades
            sections.append(ASPECT_UPGRADES_LABEL)
        if profile.seals:
            self.seal_filters[name] = profile.seals
            sections.append("Seals")
        if profile.charms:
            self.charm_filters[name] = profile.charms
            sections.append("Charms")
        if profile.sigils.blacklist or profile.sigils.whitelist or profile.sigils.rarities:
            self.sigil_filters[name] = profile.sigils
            sections.append("Sigils")
        if profile.tributes is not None:
            self.tribute_filters[name] = profile.tributes
            sections.append("Tributes")
        if profile.global_uniques:
            self.global_unique_filters[name] = profile.global_uniques
            sections.append("GlobalUniques")
        if profile.paragon:
            self.paragon_filters[paragon_name] = profile.paragon
            sections.append("Paragon")
        return sections
