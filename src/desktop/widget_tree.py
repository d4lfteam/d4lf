from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import tkinter as tk


def is_descendant(child: tk.Misc | None, parent: tk.Misc) -> bool:
    while child is not None:
        if child is parent:
            return True
        child = child.master
    return False
