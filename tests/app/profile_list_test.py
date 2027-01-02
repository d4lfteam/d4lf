import os
from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication, QCheckBox, QLabel, QMessageBox, QPushButton

from src.app import profile_list
from src.app.profile_list import ProfileList, ProfileRow
from src.settings import BASE_DIR, get_settings

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    settings = get_settings()
    saved: list[str] = []

    def save(_section: str, _key: str, value: str) -> None:
        saved.append(value)
        settings.general.profiles = value.split(",")

    (tmp_path / "profiles").mkdir()
    content = (BASE_DIR / "tests/assets/benchmark/profile.yaml").read_bytes()
    for name in ("alpha", "Beta_one", "gamma"):
        path = tmp_path / "profiles" / f"{name}.yaml"
        path.write_bytes(content if name != "Beta_one" else b"affixes: [")
        os.utime(path, (1_000_000_000, 1_000_000_000))
    monkeypatch.setattr(settings, "user_dir", tmp_path)
    monkeypatch.setattr(settings.general, "profiles", ["gamma", "missing"])
    monkeypatch.setattr(settings, "save_value", save)
    return saved


@pytest.fixture
def profiles(qapp: QApplication, saved: list[str]) -> ProfileList:
    profiles = ProfileList(lambda _: None)
    profiles.resize(400, 600)
    profiles.show()
    qapp.processEvents()
    return profiles


def _button(row: ProfileRow, text: str) -> QPushButton:
    return next(button for button in row.findChildren(QPushButton) if button.text() == text)


def _striped(profiles: ProfileList) -> list[str]:
    return [row.name for row in profiles._rows if row.isVisible() and row.property("alt")]


def test_active_profiles_come_first_and_the_rest_is_sorted(profiles: ProfileList) -> None:
    assert [row.name for row in profiles._rows] == ["gamma", "alpha", "Beta_one"]
    assert [row.checkbox.isChecked() for row in profiles._rows] == [True, False, False]
    assert profiles._rows[2].checkbox.text() == "Beta one"
    assert _striped(profiles) == ["gamma", "Beta_one"]
    assert not profiles._empty_label.isVisible()


def test_row_expands_to_a_summary(profiles: ProfileList, tmp_path: Path) -> None:
    row, _, broken = profiles._rows
    (summary,) = [label for label in row.findChildren(QLabel) if label.objectName() == "description-label"]
    assert not summary.isVisible()
    assert not summary.text()
    _button(row, "▶").click()
    assert summary.isVisible()
    assert summary.text().startswith("Last Modified: 2001-09-09 01:46\n")
    assert "\n🔍 Affix Filters: 1\n" in summary.text()
    assert "Paragon" not in summary.text()
    _button(row, "▼").click()
    assert not summary.isVisible()
    (tmp_path / "profiles" / "gamma.yaml").write_text("Affixes: []", encoding="utf-8")
    _button(row, "▶").click()
    assert "Affix Filters" not in summary.text()
    _button(broken, "▶").click()
    assert broken._summary.text() == (
        f"Path: {tmp_path / 'profiles' / 'Beta_one.yaml'}\n(Could not parse profile details)"
    )


def test_toggles_save_the_active_profiles_in_order(profiles: ProfileList, saved: list[str]) -> None:
    profiles._rows[2].checkbox.click()
    assert saved == ["gamma,Beta_one"]
    for text in ("Enable All", "Disable All"):
        next(button for button in profiles.findChildren(QPushButton) if button.text() == text).click()

    assert saved[1:] == ["gamma,alpha,Beta_one", ""]
    assert not any(box.isChecked() for box in profiles.findChildren(QCheckBox))


def test_filter_matches_case_insensitively_and_survives_a_refresh(profiles: ProfileList) -> None:
    profiles._search.setText("BETA")
    profiles.refresh()

    assert [row.name for row in profiles._rows if row.isVisible()] == ["Beta_one"]
    assert _striped(profiles) == ["Beta_one"]


def test_drag_reorders_rows_and_saves_on_drop(
    qapp: QApplication, profiles: ProfileList, saved: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    gamma, alpha, beta = profiles._rows

    def drop_below(target: ProfileRow, offset: int) -> None:
        position = target.mapToGlobal(QPoint(5, target.height() // 2 + offset))
        profiles.drag_over(gamma, position)
        qapp.processEvents()

    def drag(*_):
        drop_below(alpha, 4)
        assert profiles._rows == [alpha, gamma, beta]
        drop_below(beta, 4)
        assert profiles._rows == [alpha, beta, gamma]
        drop_below(beta, -4)
        profiles.drop_row()

    monkeypatch.setattr(QDrag, "exec", drag)
    beta.checkbox.setChecked(True)
    profiles.drag_row(gamma, QPoint(1, 1))

    assert profiles._rows == [alpha, gamma, beta]
    assert sorted(profiles._rows, key=profiles._row_layout.indexOf) == profiles._rows
    assert saved[-1] == "gamma,Beta_one"
    assert _striped(profiles) == ["alpha", "Beta_one"]
    assert gamma.graphicsEffect() is None


@pytest.mark.parametrize("confirmed", [True, False])
def test_delete_asks_first_and_deactivates_the_profile(
    profiles: ProfileList, saved: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, confirmed: bool
) -> None:
    answer = QMessageBox.StandardButton.Yes if confirmed else QMessageBox.StandardButton.No
    monkeypatch.setattr(profile_list.QMessageBox, "exec", lambda _: answer)
    _button(profiles._rows[0], "Delete").click()

    assert (tmp_path / "profiles" / "gamma.yaml").exists() is not confirmed
    assert [row.name for row in profiles._rows] == (
        ["alpha", "Beta_one"] if confirmed else ["gamma", "alpha", "Beta_one"]
    )
    assert saved == (["missing"] if confirmed else [])


def test_failed_delete_keeps_the_profile(
    profiles: ProfileList, saved: list[str], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse(*_, **__):
        raise PermissionError

    monkeypatch.setattr(profile_list.QMessageBox, "exec", lambda _: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr("pathlib.Path.unlink", refuse)
    profiles.delete_profile("gamma")

    assert "Failed to delete profile gamma" in caplog.text
    assert saved == []


def test_edit_opens_the_profile_and_an_empty_folder_shows_a_hint(profiles: ProfileList, tmp_path: Path) -> None:
    edited: list[str] = []
    profiles.edit_profile = edited.append
    _button(profiles._rows[1], "Edit").click()
    assert edited == ["alpha"]
    for path in (tmp_path / "profiles").iterdir():
        path.unlink()
    profiles.refresh()

    assert profiles._empty_label.isVisible()
