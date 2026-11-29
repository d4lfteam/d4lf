import tkinter as tk
from typing import NoReturn


class OverlayContract(tk.Toplevel):
    def __getattr__(self, name: str) -> NoReturn:
        raise AttributeError(name)
