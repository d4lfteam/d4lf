from typing import TYPE_CHECKING, cast

from src.desktop.widget_tree import is_descendant

if TYPE_CHECKING:
    import tkinter as tk


class _Widget:
    def __init__(self, master: _Widget | None = None) -> None:
        self.master = master


def _misc(widget: _Widget) -> tk.Misc:
    return cast("tk.Misc", widget)


def test_is_descendant_walks_master_chain() -> None:
    root = _Widget()
    popup = _Widget(root)
    button = _Widget(popup)

    assert is_descendant(_misc(button), _misc(popup))
    assert is_descendant(_misc(popup), _misc(popup))
    assert not is_descendant(_misc(root), _misc(popup))
    assert not is_descendant(None, _misc(popup))
