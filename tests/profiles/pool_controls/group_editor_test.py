import pytest
from PyQt6.QtWidgets import QPushButton

from src.profiles import DynamicItemFilterModel, DynamicSealFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.pool_controls import GroupEditor


@pytest.mark.parametrize(
    ("dynamic_filter", "kind", "buttons"),
    [
        (
            DynamicItemFilterModel(root={"sword": ItemFilterModel()}),
            "affix",
            ["Add Affix Pool", "Add Inherent Pool", "Remove Affix Pool", "Remove Inherent Pool"],
        ),
        (DynamicSealFilterModel(root={"seal": SealFilterModel()}), "seal", ["Add Affix Pool", "Remove Affix Pool"]),
    ],
)
def test_only_item_filters_get_inherent_pool_buttons(qapp, dynamic_filter, kind, buttons) -> None:
    editor = GroupEditor(dynamic_filter, kind)
    texts = [button.text() for button in editor.findChildren(QPushButton)]
    assert [text for text in texts if text.endswith(" Pool")] == buttons


def test_marking_a_greater_affix_updates_the_synced_minimum(qapp) -> None:
    config = ItemFilterModel(affix_pool=[{"count": ["movement_speed"]}])
    editor = GroupEditor(DynamicItemFilterModel(root={"sword": config}), "affix")
    editor.greater_controls.auto_sync_checkbox.setChecked(True)
    editor.affix_pools.expand()
    (_, pool_widget) = editor.affix_pools._entries[0]

    next(pool_widget.affix_widgets()).greater_checkbox.setChecked(True)

    assert config.affix_pool[0].count[0].want_greater
    assert config.min_greater_affix_count == 1
    assert editor.greater_controls.count_label.text() == "(1 greater affix marked)"
