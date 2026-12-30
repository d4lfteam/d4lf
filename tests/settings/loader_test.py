from pathlib import Path

import pytest

from src.settings.loader import PARAMS_INI, IniConfigLoaderType, SettingsLoadError

OVERRIDES = ["filter_equipment", "filter_sigils", "filter_tributes", "filter_seals", "filter_charms"]
VISION_OFF = "[general]\nrun_vision_mode_on_startup = false\n"


@pytest.fixture
def loader(isolated_ini_loader: IniConfigLoaderType) -> IniConfigLoaderType:
    return isolated_ini_loader


@pytest.fixture
def params(loader: IniConfigLoaderType) -> Path:
    return loader.user_dir / PARAMS_INI


@pytest.fixture
def changes(loader: IniConfigLoaderType) -> list[frozenset[str]]:
    notified: list[frozenset[str]] = []
    loader.register_change_listener(notified.append)
    return notified


def test_loot_filter_overrides_persist_false_values_across_reload(loader, params) -> None:
    for key in OVERRIDES:
        loader.save_value("general", key, False)

    config_text = params.read_text(encoding="utf-8")
    assert all(f"{key} = False" in config_text for key in OVERRIDES)
    loader.load()
    assert all(getattr(loader.general, key) is False for key in OVERRIDES)


def test_old_settings_file_defaults_missing_loot_filter_overrides_to_true(loader, params) -> None:
    params.write_text(VISION_OFF, encoding="utf-8")
    loader.load()

    assert loader.general.run_vision_mode_on_startup is False
    assert all(getattr(loader.general, key) is True for key in OVERRIDES)


def test_invalid_reload_keeps_last_good_values_reports_once_and_recovers(loader, params, changes, monkeypatch) -> None:
    errors: list[SettingsLoadError] = []
    monkeypatch.setattr(loader, "_load_error_listeners", [])
    loader.register_load_error_listener(errors.append)
    params.write_text("[general\ninvalid", encoding="utf-8")

    assert loader.reload_if_changed() is True
    assert loader.reload_if_changed() is False
    assert loader.general.run_vision_mode_on_startup is True
    assert changes == []
    assert len(errors) == 1

    params.write_text(VISION_OFF, encoding="utf-8")
    assert loader.reload_if_changed() is True
    assert loader.general.run_vision_mode_on_startup is False
    assert len(errors) == 1


def test_invalid_settings_raise_with_paths(loader, params) -> None:
    params.write_text("[general\ninvalid", encoding="utf-8")

    with pytest.raises(SettingsLoadError, match=PARAMS_INI) as raised:
        loader.load()

    assert raised.value.config_path == params
    assert raised.value.log_path.name == "logs"


def test_settings_open_error_is_reported(loader, params, monkeypatch) -> None:
    original_open = Path.open

    def fail_open(path, *args, **kwargs):
        if path == params:
            msg = "settings unreadable"
            raise PermissionError(msg)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_open)
    with pytest.raises(SettingsLoadError) as raised:
        loader.load()

    assert isinstance(raised.value.original, PermissionError)


def test_unknown_keys_are_ignored_and_left_in_the_file(loader, params) -> None:
    params.write_text(f"{VISION_OFF}removed_setting = true\n\n[removed_section]\nkey = 1\n", encoding="utf-8")
    loader.load()
    loader.save_value("general", "profiles", "alpha")

    assert loader.general.run_vision_mode_on_startup is False
    config_text = params.read_text(encoding="utf-8")
    assert "removed_setting = true" in config_text
    assert "[removed_section]\nkey = 1" in config_text


def test_unknown_key_with_a_percent_sign_survives_load_reload_and_save(loader, params) -> None:
    params.write_text(f"{VISION_OFF}removed_setting = 95%\n", encoding="utf-8")
    loader.load()
    assert loader.general.run_vision_mode_on_startup is False

    params.write_text("[general]\nremoved_setting = 95%\nprofiles = alpha\n", encoding="utf-8")
    assert loader.general.profiles == ["alpha"]
    loader.save_value("general", "profiles", "beta")

    assert "removed_setting = 95%" in params.read_text(encoding="utf-8")
    loader.load()
    assert loader.general.profiles == ["beta"]


def test_recognized_keys_are_still_validated_beside_unknown_ones(loader, params) -> None:
    params.write_text("[general]\nremoved_setting = 95%\nmax_stash_tabs = 5\n", encoding="utf-8")

    with pytest.raises(SettingsLoadError, match="max_stash_tabs"):
        loader.load()


def test_property_access_reloads_external_changes_and_notifies(loader, params, changes) -> None:
    params.write_text(VISION_OFF, encoding="utf-8")

    assert loader.general.run_vision_mode_on_startup is False
    assert loader.reload_if_changed() is False
    assert changes == [frozenset({"general.run_vision_mode_on_startup"})]


def test_deleted_file_restores_defaults_and_reformatting_does_not_notify(loader, params, changes) -> None:
    params.write_text(VISION_OFF, encoding="utf-8")
    loader.reload_if_changed()
    params.write_text(f"{VISION_OFF}\n", encoding="utf-8")
    assert loader.reload_if_changed() is True
    assert len(changes) == 1

    params.unlink()

    assert loader.general.run_vision_mode_on_startup is True
    assert len(changes) == 2


def test_save_value_updates_the_model_and_notifies(loader, changes) -> None:
    loader.save_value("general", "profiles", "alpha, beta")
    loader.save_value("general", "profiles", "alpha, beta")

    assert loader.general.profiles == ["alpha", "beta"]
    assert changes == [frozenset({"general.profiles"})]


def test_reset_persists_list_defaults_in_ini_format(loader, params) -> None:
    loader.save_value("general", "check_chest_tabs", "3")
    loader.save_value("general", "move_to_inv_item_type", "junk")
    loader.reset_field("general", "check_chest_tabs")
    loader.reset_field("general", "move_to_inv_item_type")

    config_text = params.read_text(encoding="utf-8")
    assert "check_chest_tabs = 1,2" in config_text
    assert "move_to_inv_item_type = favorites,junk,unmarked" in config_text
    loader.load(notify=False)
    assert loader.general.check_chest_tabs == [0, 1]
    assert len(loader.general.move_to_inv_item_type) == 3
