from typing import override

import pytest
from PyQt6.QtWidgets import QLabel, QWidget

from src.profiles.editor import TabGroupWidget, tabs


class NamedTabs(TabGroupWidget[str]):
    @override
    def create_editor(self, model: str) -> QWidget:
        return QLabel(model)

    @override
    def tab_label(self, model: str, index: int) -> str:
        return model.split("#", maxsplit=1)[0]

    @override
    def create_model(self) -> str:
        return "New"


@pytest.mark.parametrize(
    ("models", "selected", "remaining"),
    [(["Same#a", "Same#b"], [1], "Same#a"), (["First", "Middle", "Last"], [0, 2], "Middle")],
    ids=["duplicate_names", "non_adjacent"],
)
def test_remove_item_removes_only_selected(qapp, monkeypatch, click, models, selected, remaining) -> None:
    widget = NamedTabs(models, "Thing")
    widget.load()
    monkeypatch.setattr(tabs, "select_to_delete", lambda *_args: selected)

    click(widget, "Remove Thing")

    assert widget.models == [remaining]
    assert widget.tab_names() == [widget.tab_label(remaining, 0)]
    editor = widget.tab_widget.widget(0)
    assert isinstance(editor, QLabel)
    assert editor.text() == remaining
