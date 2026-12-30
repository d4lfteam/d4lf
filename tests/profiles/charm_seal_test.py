import pytest
from PyQt6.QtWidgets import QDialog

from src.game_data import GameCatalog
from src.profiles import AspectUniqueFilterModel, CharmFilterModel, DynamicCharmFilterModel, DynamicSealFilterModel
from src.profiles.charm_seal import CharmGroupEditor, CharmsTab, SealGroupEditor, SealsTab
from src.profiles.editor import FilterPicker, NewNameDialog

KINDS = [
    (CharmsTab, DynamicCharmFilterModel, "charm_affix_dict"),
    (SealsTab, DynamicSealFilterModel, "seal_affix_dict"),
]


@pytest.mark.parametrize(("tab_type", "model_type", "names"), KINDS)
def test_grouped_models_split_and_closing_keeps_them_aligned(qapp, tab_type, model_type, names) -> None:
    models = [
        model_type.model_validate({"First": {}, "Second": {"minGreaterAffixCount": 2}}),
        model_type.model_validate({"Third": {}}),
    ]
    tab = tab_type(models)
    tab.load()
    assert tab.tab_names() == ["First", "Second", "Third"]

    tab.close_tab(1)

    assert tab.tab_names() == ["First", "Third"]
    assert [list(model.root) for model in models] == [["First"], ["Third"]]


@pytest.mark.parametrize(("tab_type", "model_type", "names"), KINDS)
def test_created_filter_uses_matching_affix_catalog(qapp, monkeypatch, click, tab_type, model_type, names) -> None:
    def exec_dialog(dialog: NewNameDialog) -> int:
        dialog.name_input.setText("new")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(NewNameDialog, "exec", exec_dialog)
    tab = tab_type([])
    tab.load()

    click(tab, f"Create {tab.kind}")

    (pool,) = tab.models[0].root["new"].affix_pool
    assert isinstance(tab.models[0], model_type)
    assert pool.count[0].name == next(iter(getattr(GameCatalog(), names)))
    assert (pool.min_count, pool.max_count) == (1, 3)


def test_charm_and_seal_editors_namespace_auto_sync_and_aspects(qapp, fake_settings) -> None:
    charm_editor = CharmGroupEditor(DynamicCharmFilterModel.model_validate({"MyBuild": {}}))
    seal_editor = SealGroupEditor(DynamicSealFilterModel.model_validate({"MyBuild": {}}))

    charm_editor.greater_controls.auto_sync_checkbox.setChecked(True)
    seal_editor.unique_aspects.add_aspect()

    assert fake_settings == {"auto_sync_ga_charm_MyBuild": True}
    assert seal_editor.config.unique_aspect[0].name.startswith("seal_of")


def test_sets_can_only_be_edited_without_unique_aspects(qapp, monkeypatch, warning) -> None:
    config = CharmFilterModel()
    editor = CharmGroupEditor(DynamicCharmFilterModel(root={"MyBuild": config}))
    monkeypatch.setattr(FilterPicker, "exec", lambda _self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(FilterPicker, "get_selected", lambda _self: ["sescherons_fury", "demonbinder"])

    config.unique_aspect.append(AspectUniqueFilterModel(name="seal_of_the_diamond_mind"))
    editor.set_row.edit()
    assert warning.call_args.args[2] == "Cannot select sets when unique aspects are defined."
    assert config.set == []

    config.unique_aspect.clear()
    editor.set_row.edit()
    assert config.set == ["sescherons_fury", "demonbinder"]
    assert editor.set_row.line_edit.text() == "sescherons_fury, demonbinder"
