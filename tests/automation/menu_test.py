from typing import TYPE_CHECKING

from src.automation import menu as _menu
from src.automation.menu import Menu

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


def test_open_skips_hotkey_when_menu_is_already_open(monkeypatch, mocker: MockerFixture) -> None:
    send = mocker.Mock()
    monkeypatch.setattr(_menu, "send", send)
    menu = Menu()
    menu.menu_name = "Menu"
    menu.is_open_search_args = mocker.Mock()

    assert menu.open()
    send.assert_not_called()
