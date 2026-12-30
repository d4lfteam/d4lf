from typing import TYPE_CHECKING

import pytest
from PyQt6.QtCore import QSettings

from src.importing import FilenamePart, ImportRequest, ImportResult, ImportSession, VariantMetadata
from src.importing.filters import create_charm_filter
from src.importing.gui import window as window_module
from src.importing.web import validated_url
from src.item import Affix, AffixType
from src.profiles import ProfileModel

if TYPE_CHECKING:
    from collections.abc import Iterator

    from PyQt6.QtCore import QRunnable

URL = "https://maxroll.gg/d4/build-guides/example"


class RunningThreadPool:
    def start(self, worker: QRunnable) -> None:
        worker.run()


@pytest.fixture
def session(mocker):
    result = ImportResult(source_name="fixture", selected_variant="one", profile=ProfileModel(name="profile"))
    fetch = mocker.Mock(return_value=[VariantMetadata("1", "One"), VariantMetadata("2", "Two")])
    session = ImportSession("fixture", fetch, mocker.Mock(return_value=result), mocker.Mock())
    mocker.patch.object(window_module, "open_session", return_value=session)
    return session


@pytest.fixture
def window(qapp, tmp_path, monkeypatch) -> Iterator[window_module.ImporterWindow]:
    path = str(tmp_path / "importer.ini")
    monkeypatch.setattr(window_module, "QSettings", lambda *_: QSettings(path, QSettings.Format.IniFormat))
    monkeypatch.setattr(window_module, "THREADPOOL", RunningThreadPool())
    window = window_module.ImporterWindow()
    window.input_box.setText(URL)
    yield window
    window.close()


def test_importer_window_shows_invalid_url_hint(window) -> None:
    validated_url(ImportRequest("https://maxroll.gg/d4/tierlists"), "https://maxroll.gg/d4/planner/", hint="a planner")

    assert "Invalid url, please use a planner" in window.log_output.toPlainText()


def test_importer_window_shows_reduced_greater_affixes(window) -> None:
    names = ["strength", "maximum_life", "thorns", "armor", "all_stats"]
    create_charm_filter([Affix(name=name, type=AffixType.greater) for name in names], require_gas=True)

    assert "The build wants 5 greater affixes" in window.log_output.toPlainText()


def test_generate_requires_url_and_filename_parts_or_custom_name(window) -> None:
    for action in window.filename_controls.part_actions.values():
        action.setChecked(False)
    assert not window.generate_button.isEnabled()
    assert window.generate_button.toolTip() == window_module.GENERATE_DISABLED_FILENAME_PARTS_TOOLTIP

    window.filename_controls.input_box.setText("my profile")
    assert window.generate_button.isEnabled()
    assert not window.generate_button.toolTip()

    window.input_box.clear()
    assert not window.generate_button.isEnabled()
    assert window.generate_button.toolTip() == "Enter a URL to generate a profile."


def test_generate_imports_with_selected_options(window, session) -> None:
    completed = []
    window.import_completed.connect(lambda: completed.append(True))
    window.filename_controls.part_actions[FilenamePart.SEASON].setChecked(False)
    window.filename_controls.part_actions[FilenamePart.VARIANT].setChecked(False)
    window.import_charms_checkbox.setChecked(False)
    window.import_seals_checkbox.setChecked(False)

    window.generate_button.click()

    [request] = session.importer.call_args.args
    assert request.url == URL
    assert request.options.filename_parts == (FilenamePart.SOURCE, FilenamePart.CLASS, FilenamePart.BUILD_TITLE)
    assert not request.options.import_charms
    assert not request.options.import_seals
    session.close.assert_called_once_with()
    assert completed == [True]
    assert window.generate_button.text() == "Generate"


def test_import_category_choices_persist(window) -> None:
    window.import_charms_checkbox.setChecked(False)
    window.import_gas_checkbox.setChecked(True)
    window.require_all_gas_checkbox.setChecked(True)

    restored = window_module.ImporterWindow()

    assert not restored.import_charms_checkbox.isChecked()
    assert restored.import_seals_checkbox.isChecked()
    assert restored.require_all_gas_checkbox.isChecked()
    restored.import_gas_checkbox.setChecked(False)
    assert not restored.require_all_gas_checkbox.isChecked()
    assert not restored.require_all_gas_checkbox.isEnabled()
    restored.close()


@pytest.mark.parametrize(("selected", "imported"), [(["2"], [("2",)]), ([], [])])
def test_multi_build_import_uses_selected_variants_and_releases_session(
    window, session, monkeypatch, selected: list[str], imported: list[tuple[str, ...]]
) -> None:
    monkeypatch.setattr(window_module, "select_variants_dialog", lambda *_args: selected)
    window.multi_build_checkbox.setChecked(True)

    window.generate_button.click()

    session.fetch_variants.assert_called_once_with(window._current_request)
    assert [call.args[0].variant_selection for call in session.importer.call_args_list] == imported
    session.close.assert_called_once_with()
    assert window.generate_button.isEnabled()


@pytest.mark.parametrize("failing_step", ["fetch_variants", "importer"])
def test_failed_worker_releases_session(window, session, monkeypatch, failing_step: str) -> None:
    monkeypatch.setattr(window_module, "select_variants_dialog", lambda *_args: ["1"])
    getattr(session, failing_step).side_effect = RuntimeError("failed")
    window.multi_build_checkbox.setChecked(True)

    window.generate_button.click()

    session.close.assert_called_once_with()
    assert window.is_generating is False


@pytest.mark.parametrize(
    ("url", "message"),
    [("https://example.invalid/build", "Import worker failed"), ("https://d2core.com/d4", "D2C-E101")],
)
def test_rejected_url_is_logged_and_unlocks_window(window, url: str, message: str) -> None:
    window.input_box.setText(url)

    window.generate_button.click()

    assert message in window.log_output.toPlainText()
    assert window.is_generating is False


@pytest.mark.parametrize(("accept", "expected"), [(True, ["1"]), (False, [])])
def test_select_variants_dialog_returns_checked_variants(
    window, monkeypatch, accept: bool, expected: list[str]
) -> None:
    def answer(dialog) -> int:
        dialog.findChildren(window_module.CheckmarkCheckBox)[1].setChecked(False)
        return window_module.QDialog.DialogCode.Accepted if accept else window_module.QDialog.DialogCode.Rejected

    monkeypatch.setattr(window_module.QDialog, "exec", answer)
    variants = [VariantMetadata("1", "One"), VariantMetadata("2", "")]

    assert window_module.select_variants_dialog(window, variants, "the build guide") == expected
