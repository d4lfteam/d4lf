from src.importing.profiles import add_to_profiles
from src.settings.loader import _IniConfigLoader


def test_add_to_profiles_publishes_one_ordered_update(tmp_path, monkeypatch, mocker) -> None:
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    settings = _IniConfigLoader()
    mocker.patch("src.importing.profiles.get_settings", return_value=settings)
    settings.save_value("general", "profiles", "existing")
    save = mocker.spy(settings, "save_value")
    changes = []
    settings.register_change_listener(lambda _: changes.append(settings.general.profiles))

    add_to_profiles(["second", "existing", "first", "second"])
    add_to_profiles(["second", "first"])

    save.assert_called_once()
    assert changes == [["existing", "second", "first"]]
    assert _IniConfigLoader().general.profiles == changes[0]
