from src.importing.profiles import add_to_profiles


def test_add_to_profiles_saves_new_profile_once(mock_ini_loader, mocker) -> None:
    mocker.patch.object(mock_ini_loader.general, "profiles", ["existing"])
    save = mocker.patch.object(mock_ini_loader, "save_value")

    add_to_profiles("new")
    add_to_profiles("new")

    save.assert_called_once_with("general", "profiles", "existing, new")
    assert mock_ini_loader.general.profiles == ["existing", "new"]
