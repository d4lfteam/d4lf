from PyQt6.QtWidgets import QDialog

from src.game_data import GameCatalog, ItemType
from src.profiles import DynamicItemFilterModel, ItemFilterModel, affix
from src.profiles.affix import AffixesTab, AffixGroupEditor, ItemTypePicker
from src.profiles.editor import FilterPicker, NewNameDialog
from src.profiles.pool_controls import filter_tabs


def test_item_types_use_catalog_labels_and_update_the_filter(qapp, monkeypatch, click) -> None:
    catalog = GameCatalog()
    monkeypatch.setattr(catalog, "item_types_dict", {**catalog.item_types_dict, "Helm": "Casque"})
    config = ItemFilterModel(item_type=[ItemType.Sword])
    editor = AffixGroupEditor(DynamicItemFilterModel(root={"sword": config}))

    def exec_dialog(picker: ItemTypePicker) -> int:
        assert picker.get_selected() == [ItemType.Sword]
        assert picker.checkboxes[ItemType.Helm].text() == "Casque"
        assert {ItemType.Shield, ItemType.Ring} < picker.checkboxes.keys()
        assert ItemType.Charm not in picker.checkboxes
        picker.checkboxes[ItemType.Helm].setChecked(True)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(FilterPicker, "exec", exec_dialog)
    click(editor, "...")

    assert set(config.item_type) == {ItemType.Sword, ItemType.Helm}


def test_group_editor_updates_power_and_keeps_pools_separate(qapp) -> None:
    config = ItemFilterModel()
    editor = AffixGroupEditor(DynamicItemFilterModel(root={"sword": config}))

    editor.min_power.setValue(850)
    editor.inherent_pools.add_pool()

    assert config.min_power == 850
    assert (len(config.inherent_pool), len(config.affix_pool)) == (1, 0)


def test_groups_split_open_on_selection_and_stay_aligned_when_closed(qapp) -> None:
    sword, helm = ItemFilterModel(min_power=850), ItemFilterModel(min_power=900)
    affixes = [DynamicItemFilterModel(root={"sword": sword, "helm": helm})]
    tab = AffixesTab(affixes)
    tab.load()

    assert tab.tab_names() == ["sword", "helm"]
    assert len(affixes) == 2
    assert not isinstance(tab.tab_widget.widget(1), AffixGroupEditor)
    tab.tab_widget.setCurrentIndex(1)
    for index, (name, config) in enumerate((("sword", sword), ("helm", helm))):
        editor = tab.tab_widget.widget(index)
        assert isinstance(editor, AffixGroupEditor)
        assert editor.item_name == name
        assert editor.config is config
        assert editor.min_power.value() == config.min_power

    tab.close_tab(0)

    assert tab.tab_names() == ["helm"]
    assert [model.root for model in affixes] == [{"helm": helm}]


def test_duplicate_names_disable_the_editor_and_preserve_models(qapp, warning) -> None:
    first = DynamicItemFilterModel(root={"sword": ItemFilterModel(min_power=850)})
    second = DynamicItemFilterModel(
        root={"helm": ItemFilterModel(min_power=900), "sword": ItemFilterModel(min_power=950)}
    )
    affixes = [first, second]
    before = [model.model_copy(deep=True) for model in affixes]

    tab = AffixesTab(affixes)
    tab.load()

    warning.assert_called_once()
    assert affixes == before
    assert affixes[0] is first
    assert affixes[1] is second
    assert tab.tab_widget.count() == 0
    assert not tab.tab_widget.isEnabled()
    assert not tab.toolbar.isEnabled()
    assert "disabled" in tab.warning_label.text().lower()


def test_bulk_power_includes_unopened_and_skips_removed_groups(qapp, monkeypatch, click) -> None:
    configs = [ItemFilterModel() for _ in range(3)]
    tab = AffixesTab([DynamicItemFilterModel(root={str(i): config}) for i, config in enumerate(configs)])
    tab.load()
    tab.close_tab(1)
    monkeypatch.setattr(affix, "ask_number", lambda *_args, **_kwargs: 800)

    click(tab, "Set all minPower")

    assert [config.min_power for config in configs] == [800, 0, 800]
    assert tab.tab_widget.currentIndex() == 0
    assert tab.tab_names() == ["0", "2"]
    assert not isinstance(tab.tab_widget.widget(1), AffixGroupEditor)
    tab.tab_widget.setCurrentIndex(1)
    editor = tab.tab_widget.currentWidget()
    assert isinstance(editor, AffixGroupEditor)
    assert editor.min_power.value() == 800


def test_created_item_defaults_to_an_amulet_filter(qapp, monkeypatch, click) -> None:
    models: list[DynamicItemFilterModel] = []
    tab = AffixesTab(models)
    tab.load()
    result = QDialog.DialogCode.Rejected

    def exec_dialog(dialog: NewNameDialog) -> int:
        dialog.name_input.setText("amulet")
        return result

    monkeypatch.setattr(NewNameDialog, "exec", exec_dialog)
    click(tab, "Create Item")
    assert models == []
    result = QDialog.DialogCode.Accepted
    click(tab, "Create Item")

    config = models[0].root["amulet"]
    assert config.item_type == [ItemType.Amulet]
    assert config.min_power == 100
    assert config.affix_pool[0].min_count == 2
    assert tab.tab_names() == ["amulet"]


def test_bulk_greater_respects_unopened_auto_sync_without_opening_tabs(qapp, fake_settings, monkeypatch, click):
    configs = [ItemFilterModel() for _ in range(3)]
    tab = AffixesTab([DynamicItemFilterModel(root={str(i): config}) for i, config in enumerate(configs)])
    tab.load()
    fake_settings["auto_sync_ga_affix_1"] = True
    monkeypatch.setattr(filter_tabs, "ask_number", lambda *_args: 2)

    click(tab, "Set All Min GAs (Excludes Auto Synced Items)")

    assert [config.min_greater_affix_count for config in configs] == [2, 0, 2]
    assert len(tab.findChildren(AffixGroupEditor)) == 1
    tab.tab_widget.setCurrentIndex(2)
    editor = tab.tab_widget.currentWidget()
    assert isinstance(editor, AffixGroupEditor)
    assert editor.greater_controls.min_greater.value() == 2
