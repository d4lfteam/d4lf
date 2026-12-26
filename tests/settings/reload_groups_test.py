from src.settings.reload_groups import (
    HOTKEY_SETTING_KEYS,
    LANGUAGE_SETTING_KEYS,
    LOG_LEVEL_SETTING_KEYS,
    MANUAL_RESTART_SETTING_KEYS,
)


def test_reload_groups_separate_live_changes_from_restart() -> None:
    assert "advanced_options.log_lvl" in LOG_LEVEL_SETTING_KEYS
    assert {"general.language"} == LANGUAGE_SETTING_KEYS
    assert {"general.vision_mode_type"} == MANUAL_RESTART_SETTING_KEYS


def test_hotkey_setting_keys_cover_hotkeys_from_every_section() -> None:
    assert {"advanced_options.exit_key", "advanced_options.vision_mode_only", "char.inventory"} <= HOTKEY_SETTING_KEYS
