import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import _tkinter
import tkinter as tk
import typing

import pytest
lazy from PyQt6.QtWidgets import QApplication

from src.settings import BrowserType, get_settings
from tests.fake_tk import FakeTcl

if typing.TYPE_CHECKING:
    from collections.abc import Iterator

    from pytest_mock import MockerFixture

IN_GITHUB_ACTIONS = os.getenv("GITHUB_ACTIONS") == "true"
SELENIUM_TESTS = {
    "tests/importing/d4builds/adapter_test.py::test_import_d4builds",
    "tests/importing/d4guides/adapter_test.py::test_import_d4guides_live",
    "tests/importing/infinitybuilds/paragon_test.py::test_import_infinitybuilds",
    "tests/importing/mobalytics/adapter_test.py::test_import_mobalytics",
}
D4BUILDS_IMPORT_URLS = (
    "https://d4builds.gg/builds/shred-druid-endgame",
    "https://d4builds.gg/builds/penetrating-shot-rogue-endgame",
)
INFINITYBUILDS_IMPORT_URLS = (
    "https://infinitybuilds.gg/en/builds/barbarian-fL8P6vVSqI",
    "https://infinitybuilds.gg/en/builds/ball-lightning-mekunas-ballkuna-sorcerer-tqojtUdf0y",
)
D4GUIDES_IMPORT_URLS = (
    "https://d4guides.gg/en/build/necromancer-minionmancer-leveling",
    "https://d4guides.gg/en/build/necromancer-golem",
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def widgets[W: tk.Misc](root: tk.Misc, *kinds: type[W]) -> list[W]:
    found = [root] if isinstance(root, kinds) else []
    for child in root.winfo_children():
        found.extend(widgets(child, *kinds))
    return found


def button(root: tk.Misc, text: str) -> tk.Button:
    return next(candidate for candidate in widgets(root, tk.Button) if candidate.cget("text") == text)


def click(root: tk.Misc, *texts: str) -> None:
    for text in texts:
        button(root, text).invoke()
        root.winfo_toplevel().update()


def press_escape(window: tk.Toplevel) -> None:
    window.event_generate("<Escape>")


@pytest.fixture(scope="session", autouse=True)
def fake_tcl() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(_tkinter, "create", lambda *_: FakeTcl())
        yield


@pytest.fixture
def tk_root() -> Iterator[tk.Tk]:
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


def pytest_collection_modifyitems(config, items) -> None:
    skip_external_importer = pytest.mark.skip(reason="Importer tests are skipped if not run from Github Actions")
    for item in items:
        if item.nodeid.partition("[")[0] in SELENIUM_TESTS:
            item.add_marker(pytest.mark.selenium)
        if not IN_GITHUB_ACTIONS and item.get_closest_marker("selenium"):
            item.add_marker(skip_external_importer)


@pytest.fixture
def mock_ini_loader(mocker: MockerFixture):
    settings = get_settings()
    mocker.patch.object(settings.general, "language", "enUS")
    mocker.patch.object(settings.general, "browser", BrowserType.chrome)
    mocker.patch.object(settings.general, "full_dump", False)
    return settings
