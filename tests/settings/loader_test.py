import logging
from pathlib import Path

import pytest

from src.settings.loader import PARAMS_INI, IniConfigLoader, IniConfigLoaderType, SettingsLoadError, _IniConfigLoader


class TestIniConfigLoader:
    def test_loot_filter_overrides_persist_false_values_across_reload(
        self, isolated_ini_loader: IniConfigLoaderType
    ) -> None:
        loader = isolated_ini_loader
        override_keys = ["filter_equipment", "filter_sigils", "filter_tributes", "filter_seals", "filter_charms"]

        for key in override_keys:
            loader.save_value("general", key, False)

        config_text = (loader.user_dir / PARAMS_INI).read_text(encoding="utf-8")
        assert all(f"{key} = False" in config_text for key in override_keys)

        loader.load()

        assert all(getattr(loader.general, key) is False for key in override_keys)

    def test_old_settings_file_defaults_missing_loot_filter_overrides_to_true(
        self, isolated_ini_loader: IniConfigLoaderType
    ) -> None:
        loader = isolated_ini_loader
        (loader.user_dir / PARAMS_INI).write_text("[general]\nrun_vision_mode_on_startup = false\n", encoding="utf-8")

        loader.load()

        assert loader.general.run_vision_mode_on_startup is False
        assert loader.general.filter_equipment is True
        assert loader.general.filter_sigils is True
        assert loader.general.filter_tributes is True
        assert loader.general.filter_seals is True
        assert loader.general.filter_charms is True

    def test_invalid_reload_keeps_last_good_values_and_does_not_notify(
        self, isolated_ini_loader: IniConfigLoaderType
    ) -> None:
        loader = isolated_ini_loader
        loader.save_value("general", "run_vision_mode_on_startup", True)
        notifications: list[frozenset[str]] = []
        loader.register_change_listener(notifications.append)
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text("[general\ninvalid", encoding="utf-8")

        assert loader.reload_if_changed() is True
        assert loader.general.run_vision_mode_on_startup is True
        assert notifications == []
        assert loader.reload_if_changed() is False

    def test_initial_invalid_settings_raise_with_paths(self, tmp_path, monkeypatch) -> None:
        loader = IniConfigLoader()
        monkeypatch.setattr(loader, "_user_dir", tmp_path)
        (tmp_path / PARAMS_INI).write_text("[general\ninvalid", encoding="utf-8")

        with pytest.raises(SettingsLoadError) as raised:
            loader.load()

        assert raised.value.config_path == tmp_path / PARAMS_INI

    def test_startup_removes_defunct_model_keys(self, tmp_path, monkeypatch) -> None:
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        config_path = tmp_path / ".d4lf" / PARAMS_INI
        config_path.parent.mkdir()
        config_path.write_text(
            "[general]\nrun_vision_mode_on_startup = false\nremoved_setting = true\n", encoding="utf-8"
        )

        loader = _IniConfigLoader()

        assert loader.general.run_vision_mode_on_startup is False
        assert "removed_setting" not in config_path.read_text(encoding="utf-8")

    def test_settings_open_error_is_reported(self, isolated_ini_loader: IniConfigLoaderType, monkeypatch) -> None:
        loader = isolated_ini_loader
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text("[general]\nrun_vision_mode_on_startup = false\n", encoding="utf-8")
        original_open = Path.open

        def fail_open(path, *args, **kwargs):
            if path == config_path:
                msg = "settings unreadable"
                raise PermissionError(msg)
            return original_open(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", fail_open)
        with pytest.raises(SettingsLoadError) as raised:
            loader.load()

        assert isinstance(raised.value.original, PermissionError)

    def test_invalid_reload_reports_once_and_recovers_after_edit(
        self, isolated_ini_loader: IniConfigLoaderType
    ) -> None:
        loader = isolated_ini_loader
        errors = []
        loader.register_load_error_listener(errors.append)
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text("[general\ninvalid", encoding="utf-8")

        loader.reload_if_changed()
        loader.reload_if_changed()
        assert len(errors) == 1

        config_path.write_text("[general]\nrun_vision_mode_on_startup = false\n", encoding="utf-8")
        assert loader.reload_if_changed() is True
        assert loader.general.run_vision_mode_on_startup is False
        assert len(errors) == 1

    def test_reload_if_changed_updates_models(self, isolated_ini_loader: IniConfigLoaderType) -> None:
        loader = isolated_ini_loader
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text("[general]\nrun_vision_mode_on_startup = false\n", encoding="utf-8")

        assert loader.reload_if_changed() is True
        assert loader.general.run_vision_mode_on_startup is False
        assert loader.reload_if_changed() is False

    def test_property_access_auto_reloads_changed_config(self, isolated_ini_loader: IniConfigLoaderType) -> None:
        loader = isolated_ini_loader
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text("[general]\nrun_vision_mode_on_startup = false\n", encoding="utf-8")

        assert loader.general.run_vision_mode_on_startup is False

    def test_save_value_updates_model_without_reloading_from_file(
        self, isolated_ini_loader: IniConfigLoaderType
    ) -> None:
        loader = isolated_ini_loader

        loader.save_value("general", "profiles", "alpha, beta")

        assert loader.general.profiles == ["alpha", "beta"]

    def test_save_value_notifies_change_listeners(self, isolated_ini_loader: IniConfigLoaderType) -> None:
        loader = isolated_ini_loader
        notified_changes: list[frozenset[str]] = []

        loader.register_change_listener(notified_changes.append)
        loader.save_value("advanced_options", "log_lvl", "debug")

        assert notified_changes == [frozenset({"advanced_options.log_lvl"})]

    def test_reload_if_changed_notifies_changed_keys(self, isolated_ini_loader: IniConfigLoaderType) -> None:
        loader = isolated_ini_loader
        notified_changes: list[frozenset[str]] = []
        config_path = loader.user_dir / PARAMS_INI
        loader.register_change_listener(notified_changes.append)

        config_path.write_text("[general]\nvision_mode_type = fast\n", encoding="utf-8")
        loader.reload_if_changed()

        assert notified_changes == [frozenset({"general.vision_mode_type"})]

    def test_reload_if_changed_removes_defunct_model_keys(
        self, isolated_ini_loader: IniConfigLoaderType, caplog: pytest.LogCaptureFixture
    ) -> None:
        loader = isolated_ini_loader
        config_path = loader.user_dir / PARAMS_INI
        config_path.write_text(
            "[general]\nrun_vision_mode_on_startup = false\nremoved_setting = true\n\n"
            "[paragon_overlay]\ncell_size = 12\n",
            encoding="utf-8",
        )

        with caplog.at_level(logging.WARNING, logger="src.settings.loader"):
            assert loader.reload_if_changed() is True

        config_text = config_path.read_text(encoding="utf-8")
        assert loader.general.run_vision_mode_on_startup is False
        assert "removed_setting" not in config_text
        assert "[paragon_overlay]" in config_text
        assert "cell_size = 12" in config_text
        assert "Deprecated key=removed_setting" in caplog.text
        cleanup_records = loader.consume_deferred_cleanup_log_records()
        assert [record.getMessage() for record in cleanup_records] == [
            "Deprecated key=removed_setting found in [general]. Removing it from params.ini."
        ]
        assert loader.consume_deferred_cleanup_log_records() == []


def test_reset_persists_list_defaults_in_ini_format(isolated_ini_loader: IniConfigLoaderType) -> None:
    loader = isolated_ini_loader
    loader.save_value("general", "check_chest_tabs", "3")
    loader.save_value("general", "move_to_inv_item_type", "junk")
    loader.reset_field("general", "check_chest_tabs")
    loader.reset_field("general", "move_to_inv_item_type")

    config_text = (loader.user_dir / PARAMS_INI).read_text(encoding="utf-8")
    assert "check_chest_tabs = 1,2" in config_text
    assert "move_to_inv_item_type = favorites,junk,unmarked" in config_text
    loader.load(notify=False)
    assert loader.general.check_chest_tabs == [0, 1]
    assert len(loader.general.move_to_inv_item_type) == 3
