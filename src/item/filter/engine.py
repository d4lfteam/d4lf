from typing import TYPE_CHECKING, ClassVar, Self, override

from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.repository import (
    ProfileLoadFailure,
    ProfileLoadListener,
    ProfileLoadReport,
    ProfileRulesRepository,
)
from src.item.filter.rules import EvaluationSettings
from src.settings import IniConfigLoaderType, get_settings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.item.models import FilterResult, Item
    from src.profiles import ParagonPayloadModel


class Filter(FilterEvaluator):
    _instance: ClassVar[Self | None] = None
    _initialized = False

    def __new__(cls) -> Self:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._repository = ProfileRulesRepository(self._current_settings)
        super().__init__(rules=self._repository.rules, evaluation_settings=EvaluationSettings())
        self._initialized = True

    @staticmethod
    def _current_settings() -> IniConfigLoaderType:
        # Resolved per call so the settings lookup is not frozen when the singleton is created.
        return get_settings()

    @property
    def files_loaded(self) -> bool:
        return self._repository.files_loaded

    def register_profile_failure_listener(self, listener: ProfileLoadListener) -> None:
        self._repository.register_profile_failure_listener(listener)

    def load_files(self) -> None:
        self._repository.load_files()
        self._rules = self._repository.rules

    def get_paragon_filters(self) -> Mapping[str, ParagonPayloadModel]:
        if not self.files_loaded or self._repository.did_files_change():
            self.load_files()
        return self.rules.paragon_filters

    def for_scan(self) -> FilterEvaluator:
        if not self.files_loaded or self._repository.did_files_change():
            self.load_files()
        return FilterEvaluator(self.rules, EvaluationSettings.from_settings(self._current_settings()))

    @override
    def should_keep(self, item: Item) -> FilterResult:
        if not self.files_loaded or self._repository.did_files_change():
            self.load_files()
        self.evaluation_settings = EvaluationSettings.from_settings(self._current_settings())
        return super().should_keep(item)


__all__ = ["Filter", "ProfileLoadFailure", "ProfileLoadReport"]
