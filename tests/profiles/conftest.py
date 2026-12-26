from typing import TYPE_CHECKING, ClassVar

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

import src.profiles.editor.profile.tab as profile_tab_module

if TYPE_CHECKING:
    from src.profiles import LoadedProfile, ProfileModel


class FakeSettings:
    store: ClassVar[dict[str, bool]] = {}

    def __init__(self, *_args: str) -> None:
        pass

    def value(self, key: str, **kwargs: bool | type[bool]) -> bool:
        return self.store.get(key, kwargs["defaultValue"] is True)

    def setValue(self, key: str, value: bool) -> None:  # noqa: N802 - mirrors the QSettings API
        self.store[key] = value


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch: pytest.MonkeyPatch) -> dict[str, bool]:
    FakeSettings.store = {}
    monkeypatch.setattr("src.profiles.pool_controls.greater.QSettings", FakeSettings)
    return FakeSettings.store


class FakeEditor(QWidget):
    def __init__(self, loaded_profile: LoadedProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model: ProfileModel = loaded_profile.profile
        self.saved_marks = 0

    def get_current_model(self) -> ProfileModel:
        return self._model

    def mark_saved(self) -> None:
        self.saved_marks += 1


@pytest.fixture
def fake_tab_editor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(profile_tab_module, "ProfileEditor", FakeEditor)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])
