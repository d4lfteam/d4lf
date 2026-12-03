from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from src.profiles import LoadedProfile, ProfileModel, TributeFilterModel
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


def test_removing_added_tributes_restores_missing_tributes(qapp) -> None:
    editor = _editor(ProfileModel(name="alpha"))
    editor.tributes_tab.tributes.name.append("tribute_of_test")
    editor.get_current_model()

    editor.tributes_tab.tributes.name.clear()

    assert editor.get_current_model().tributes is None


def test_explicit_empty_tributes_are_kept(qapp) -> None:
    editor = _editor(ProfileModel(name="alpha", tributes=TributeFilterModel()))

    assert editor.get_current_model().tributes == TributeFilterModel()


def test_removing_saved_tributes_keeps_empty_filter(qapp) -> None:
    editor = _editor(ProfileModel(name="alpha"))
    editor.tributes_tab.tributes.name.append("tribute_of_test")
    editor.get_current_model()
    editor.mark_saved()

    editor.tributes_tab.tributes.name.clear()

    assert editor.get_current_model().tributes == TributeFilterModel()
