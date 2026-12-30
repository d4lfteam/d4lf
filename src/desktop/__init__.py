from src.desktop.assets import DISCORD_ICON, GITHUB_ICON, ICON_PATH
from src.desktop.ui_thread import (
    call_on_ui_thread,
    create_overlay_toplevel,
    get_root,
    join_ui_thread,
    post_to_ui_thread,
)

# The overlay controls load the automation backend, which the Qt windows do not need.
lazy from src.desktop.overlay import (
    BLUE,
    CARD_BG,
    GOLD,
    GREEN,
    MUTED,
    TEXT,
    TRANSPARENT_KEY,
    OverlayWindow,
    create_popup,
    is_descendant,
)

__all__ = [
    "BLUE",
    "CARD_BG",
    "DISCORD_ICON",
    "GITHUB_ICON",
    "GOLD",
    "GREEN",
    "ICON_PATH",
    "MUTED",
    "TEXT",
    "TRANSPARENT_KEY",
    "OverlayWindow",
    "call_on_ui_thread",
    "create_overlay_toplevel",
    "create_popup",
    "get_root",
    "is_descendant",
    "join_ui_thread",
    "post_to_ui_thread",
]
