from src.settings.models import IS_HOTKEY_KEY, LIVE_RELOAD_GROUP_KEY, SECTION_MODELS


def _setting_keys(metadata_key: str, value: str) -> set[str]:
    return {
        f"{section}.{name}"
        for section, model in SECTION_MODELS.items()
        for name, field in model.model_fields.items()
        if isinstance(field.json_schema_extra, dict) and field.json_schema_extra.get(metadata_key) == value
    }


HOTKEY_SETTING_KEYS = _setting_keys(IS_HOTKEY_KEY, "True") | _setting_keys(LIVE_RELOAD_GROUP_KEY, "hotkeys")
LANGUAGE_SETTING_KEYS = _setting_keys(LIVE_RELOAD_GROUP_KEY, "language")
LOG_LEVEL_SETTING_KEYS = _setting_keys(LIVE_RELOAD_GROUP_KEY, "log_level")
MANUAL_RESTART_SETTING_KEYS = _setting_keys(LIVE_RELOAD_GROUP_KEY, "restart_app")
