"""Tk widget-hierarchy queries shared by overlay popups."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import tkinter as tk


def is_descendant(child: tk.Misc | None, parent: tk.Misc) -> bool:
    """Return True when ``child`` is ``parent`` or one of its descendants."""
    while child is not None:
        if child is parent:
            return True
        child = child.master
    return False
