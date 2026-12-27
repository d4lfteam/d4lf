from typing import TYPE_CHECKING, override

from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.repository import ProfileLoadListener, ProfileRulesRepository
from src.item.filter.rules import EvaluationSettings
from src.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.item.models import FilterResult, Item
    from src.profiles import ParagonPayloadModel


class FilterEngine(FilterEvaluator):
    def __init__(self) -> None:
        self._repository = ProfileRulesRepository(get_settings)
        super().__init__(self._repository.rules)

    @property
    def files_loaded(self) -> bool:
        return self._repository.files_loaded

    def register_profile_failure_listener(self, listener: ProfileLoadListener) -> None:
        self._repository.register_profile_failure_listener(listener)

    def load_files(self) -> None:
        self._rules = self._repository.load_files()

    def _refresh_rules(self) -> None:
        if self._repository.did_files_change():
            self.load_files()

    def get_paragon_filters(self) -> Mapping[str, ParagonPayloadModel]:
        self._refresh_rules()
        return self.rules.paragon_filters

    def for_scan(self) -> FilterEvaluator:
        self._refresh_rules()
        return FilterEvaluator(self.rules, EvaluationSettings.from_settings(get_settings()))

    @override
    def should_keep(self, item: Item) -> FilterResult:
        self._refresh_rules()
        self.evaluation_settings = EvaluationSettings.from_settings(get_settings())
        return super().should_keep(item)
