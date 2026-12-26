from PyQt6.QtCore import QSettings

from src.profiles.editor.session_store import QSettingsLastOpenedStore


def test_last_profile_survives_reopening(tmp_path) -> None:
    path = str(tmp_path / "profiles.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    QSettingsLastOpenedStore(settings).set("Druid")
    settings.sync()

    assert QSettingsLastOpenedStore(QSettings(path, QSettings.Format.IniFormat)).get() == "Druid"
