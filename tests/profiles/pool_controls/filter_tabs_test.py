import pytest
from PyQt6.QtWidgets import QApplication, QDialog

from src.profiles import DynamicSealFilterModel, SealFilterModel
from src.profiles.pool_controls.filter_tabs import FilterTabGroup
from src.profiles.pool_controls.group_editor import GroupEditor


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _seal_editor(model: DynamicSealFilterModel) -> GroupEditor[SealFilterModel]:
    return GroupEditor(model, "seal", "")


def test_duplicate_names_are_dropped_with_a_warning(qapp, mock_ini_loader, mocker) -> None:
    warning = mocker.patch("src.profiles.pool_controls.filter_tabs.QMessageBox.warning")
    first, duplicate = SealFilterModel(), SealFilterModel(min_greater_affix_count=2)
    models = [
        DynamicSealFilterModel(root={"a": first, "b": SealFilterModel()}),
        DynamicSealFilterModel(root={"a": duplicate}),
    ]
    tabs = FilterTabGroup(models, "Seal", _seal_editor)

    tabs.load()

    warning.assert_called_once()
    assert "rename a" in warning.call_args.args[2]
    assert tabs.tab_names() == ["a", "b"]
    assert [model.root for model in models] == [{"a": first}, {"b": models[1].root["b"]}]


def test_set_all_min_greater_affix_updates_every_editor(qapp, mock_ini_loader, mocker) -> None:
    configs = [SealFilterModel(), SealFilterModel()]
    tabs = FilterTabGroup([DynamicSealFilterModel(root={"a": configs[0], "b": configs[1]})], "Seal", _seal_editor)
    tabs.load()
    mocker.patch(
        "src.profiles.pool_controls.filter_tabs.MinGreaterDialog.exec", return_value=QDialog.DialogCode.Accepted
    )
    mocker.patch("src.profiles.pool_controls.filter_tabs.MinGreaterDialog.get_value", return_value=3)

    tabs.set_all_min_greater_affix()

    assert [config.min_greater_affix_count for config in configs] == [3, 3]
