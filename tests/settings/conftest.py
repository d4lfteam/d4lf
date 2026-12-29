from typing import TYPE_CHECKING

import pytest

from src.settings.loader import IniConfigLoader

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def isolated_ini_loader(tmp_path: Path):
    loader = IniConfigLoader()
    original = {
        "user_dir": loader.user_dir,
        "parser": loader._parser,
        "models": loader._models,
        "signature": loader._last_config_signature,
        "listeners": list(loader._change_listeners),
    }
    loader.user_dir = tmp_path
    loader._change_listeners = []
    loader.load(clear=True)
    try:
        yield loader
    finally:
        loader.user_dir = original["user_dir"]
        loader._parser = original["parser"]
        loader._models = original["models"]
        loader._last_config_signature = original["signature"]
        loader._change_listeners = original["listeners"]
