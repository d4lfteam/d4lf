import pytest

from src.profiles import ProfileDocumentStore, ProfileModel, ProfileSession, ProfileValidationError
from src.settings import get_settings

UPGRADES = "AspectUpgrades:\n- accelerating\n"


@pytest.fixture
def session(tmp_path, mocker) -> ProfileSession:
    mocker.patch.object(ProfileDocumentStore, "default", return_value=ProfileDocumentStore(tmp_path, full_dump=False))
    return ProfileSession()


def test_discover_returns_active_and_inactive_profiles(session, tmp_path, mocker) -> None:
    for name in ("alpha.yaml", "beta.yml", "zeta.yaml", "notes.txt"):
        (tmp_path / name).write_text(UPGRADES, encoding="utf-8")
    mocker.patch.object(get_settings().general, "profiles", ["beta", "alpha", "beta", "missing"])

    catalog = session.discover()

    assert catalog.active == ["beta", "alpha"]
    assert catalog.inactive == ["zeta"]
    assert set(catalog.paths) == {"alpha", "beta", "zeta"}


def test_edits_are_dirty_until_saved_with_a_backup(session, tmp_path) -> None:
    path = tmp_path / "storm_claw.yaml"
    path.write_text(UPGRADES, encoding="utf-8")
    loaded = session.load("storm_claw")
    assert not session.is_dirty(loaded.profile)

    loaded.profile.aspect_upgrades.append("snowveiled")
    assert session.is_dirty(loaded.profile)
    session.save(loaded, loaded.profile)

    assert not session.is_dirty(loaded.profile)
    assert session.load("storm_claw").profile.aspect_upgrades == ["accelerating", "snowveiled"]
    assert (tmp_path / "backups" / "storm_claw_original.yaml").read_text(encoding="utf-8") == UPGRADES


def test_loading_a_deleted_profile_is_a_validation_error(session) -> None:
    with pytest.raises(ProfileValidationError, match="Profile not found: gone"):
        session.load("gone")


def test_revalidate_normalizes_edits_and_rejects_invalid_ones(session) -> None:
    profile = ProfileModel(name="build", Affixes=[{"Ring": {"uniqueAspect": ["ancients_oath"]}}])
    aspect = profile.affixes[0].root["Ring"].unique_aspect[0]
    aspect.name = "Ancients Oath"
    assert session.revalidate(profile).affixes[0].root["Ring"].unique_aspect[0].name == "ancients_oath"
    aspect.name = "unknown"
    with pytest.raises(ValueError, match="aspect unknown does not exist"):
        session.revalidate(profile)
