from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from src.profiles import LoadedProfile, ProfileModel
from src.profiles.editor.profile.core import ProfileEditor


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _editor(profile: ProfileModel) -> ProfileEditor:
    return ProfileEditor(LoadedProfile(path=Path("alpha.yaml"), name="alpha", profile=profile))


def test_profile_without_tributes_stays_unfiltered(qapp) -> None:
    editor = _editor(ProfileModel(name="alpha"))

    assert editor.get_current_model() == ProfileModel(name="alpha")


def test_tributes_added_to_profile_without_tributes_are_returned(qapp) -> None:
    editor = _editor(ProfileModel(name="alpha"))

    editor.tributes_tab.tributes.name.append("tribute_of_test")

    tributes = editor.get_current_model().tributes
    assert tributes is not None
    assert tributes.name == ["tribute_of_test"]
