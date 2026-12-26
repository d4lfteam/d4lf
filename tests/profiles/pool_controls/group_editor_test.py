from PyQt6.QtWidgets import QPushButton, QWidget

from src.profiles import DynamicItemFilterModel, DynamicSealFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.pool_controls.group_editor import GroupEditor


def _pool_button_texts(editor: QWidget) -> list[str]:
    return [button.text() for button in editor.findChildren(QPushButton) if button.text().endswith(" Pool")]


def test_item_filters_get_inherent_pool_buttons(qapp, mock_ini_loader) -> None:
    editor = GroupEditor(DynamicItemFilterModel(root={"sword": ItemFilterModel()}), "affix", "")

    assert _pool_button_texts(editor) == [
        "Add Affix Pool",
        "Add Inherent Pool",
        "Remove Affix Pool",
        "Remove Inherent Pool",
    ]


def test_seal_filters_only_get_affix_pool_buttons(qapp, mock_ini_loader) -> None:
    editor = GroupEditor(DynamicSealFilterModel(root={"seal": SealFilterModel()}), "seal", "")

    assert _pool_button_texts(editor) == ["Add Affix Pool", "Remove Affix Pool"]
    assert not hasattr(editor, "inherent_pools")
