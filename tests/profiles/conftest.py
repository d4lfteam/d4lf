from typing import TYPE_CHECKING

import pytest
from PyQt6.QtWidgets import QPushButton, QWidget

if TYPE_CHECKING:
    from collections.abc import Callable

    from PyQt6.QtCore import QSize

type SettingValue = bool | str | QSize | None


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch: pytest.MonkeyPatch) -> dict[str, SettingValue]:
    store: dict[str, SettingValue] = {}

    class FakeSettings:
        def __init__(self, *_args: str) -> None:
            pass

        def value(self, key: str, defaultValue: SettingValue = None, **_kwargs: type) -> SettingValue:  # ruff:ignore[N803]
            return store.get(key, defaultValue)

        def setValue(self, key: str, value: SettingValue) -> None:  # ruff:ignore[N802]
            store[key] = value

    for module in ("affix", "pool_controls.greater", "sigil", "ui.profile", "ui.window"):
        monkeypatch.setattr(f"src.profiles.{module}.QSettings", FakeSettings)
    return store


@pytest.fixture
def click() -> Callable[[QWidget, str], None]:
    def click_button(widget: QWidget, text: str) -> None:
        next(button for button in widget.findChildren(QPushButton) if button.text() == text).click()

    return click_button


@pytest.fixture
def warning(mocker):
    return mocker.patch("PyQt6.QtWidgets.QMessageBox.warning")
