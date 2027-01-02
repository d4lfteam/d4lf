from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.fixture
def profile_store(mock_ini_loader, mocker: MockerFixture):
    store = mocker.patch("src.profiles.ProfileDocumentStore.default").return_value
    store.prepare_new.side_effect = lambda *, file_name, **_: SimpleNamespace(file_name=file_name)
    store.save_new.side_effect = lambda document, **_: document
    return store
