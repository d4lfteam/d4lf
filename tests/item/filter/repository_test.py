from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from src.item.filter.repository import ProfileRulesRepository
from src.profiles import ProfileDocumentStore, ProfileModel

if TYPE_CHECKING:
    from src.settings import IniConfigLoaderType


def test_repository_publishes_a_complete_rules_snapshot(tmp_path, monkeypatch) -> None:
    settings = SimpleNamespace(user_dir=tmp_path, general=SimpleNamespace(profiles=["profile"]))
    profile = ProfileModel(name="profile", aspect_upgrades=["accelerating"])
    ProfileDocumentStore(profiles_dir=tmp_path / "profiles", full_dump=False).save_new(
        file_name="profile", profile=profile, source="https://example.invalid"
    )

    def reject_default() -> ProfileDocumentStore:
        message = "repository should use the injected settings directory"
        raise AssertionError(message)

    monkeypatch.setattr(ProfileDocumentStore, "default", staticmethod(reject_default))
    repository = ProfileRulesRepository(lambda: cast("IniConfigLoaderType", settings))

    first = repository.load_files()
    second = repository.rules

    assert first is second
    assert second.aspect_upgrade_filters == {"profile": ["accelerating"]}
    assert repository.files_loaded


def test_repository_detects_profile_file_changes(tmp_path) -> None:
    settings = SimpleNamespace(user_dir=tmp_path, general=SimpleNamespace(profiles=["profile"]))
    profile_dir = tmp_path / "profiles"
    profile_dir.mkdir()
    profile_path = profile_dir / "profile.yaml"
    profile_path.write_text("AspectUpgrades: []\n", encoding="utf-8")
    repository = ProfileRulesRepository(lambda: cast("IniConfigLoaderType", settings))

    repository.load_files()
    assert not repository.did_files_change()
    profile_path.write_text("AspectUpgrades:\n- accelerating\n", encoding="utf-8")

    assert repository.did_files_change()


def test_reload_revalidates_only_changed_profiles(tmp_path, mocker) -> None:
    folder = tmp_path / "profiles"
    folder.mkdir()
    names = ["first", "second"]
    for name in names:
        (folder / f"{name}.yaml").write_text("AspectUpgrades: []", encoding="utf-8")
    settings = SimpleNamespace(user_dir=tmp_path, general=SimpleNamespace(profiles=names))
    repository = ProfileRulesRepository(lambda: cast("IniConfigLoaderType", settings))
    load = mocker.spy(ProfileDocumentStore, "load")
    repository.load_files()
    (folder / "first.yaml").write_text("AspectUpgrades: [accelerating]", encoding="utf-8")
    rules = repository.load_files()
    assert load.call_count == 3
    assert rules.aspect_upgrade_filters == {"first": ["accelerating"]}
