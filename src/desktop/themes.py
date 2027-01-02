_COLORS = {
    "window": ("#1a1a1a", "#ededed"),
    "text": ("#e0e0e0", "#1f1f1f"),
    "button": ("#1f1f1f", "#e0e0e0"),
    "hover": ("#2c2c2c", "#d3d3d3"),
    "border": ("#3c3c3c", "#c3c3c3"),
    "hover_border": ("#5c5c5c", "#a3a3a3"),
    "editor": ("#1e1e1e", "#e1e1e1"),
    "selected": ("#3c3c3c", "#c3c3c3"),
    "checkbox_checked": ("@accent@", "#000000"),
    "checkbox_bg": ("#1a1a1a", "#ffffff"),
    "checkbox_checked_bg": ("#2c2c2c", "#a0a0a0"),
    "checkbox_border": ("#5c5c5c", "#c3c3c3"),
    "checkbox_hover_border": ("#7c7c7c", "#a3a3a3"),
    "switch_border": ("#5c5c5c", "#c3c3c3"),
    "switch_unchecked": ("#444", "#d3d3d3"),
    "scroll_handle": ("#3c3c3c", "#c3c3c3"),
    "combo": ("#1f1f1f", "#e0e0e0"),
    "list_bg": ("#1e1e1e", "#e1e1e1"),
    "nav_bg": ("#1a1a1a", "#ededed"),
    "tooltip": ("#1f1f1f", "#e0e0e0"),
    "auto_sync": ("#3c3c3c", "#d3d3d3"),
    "auto_sync_text": ("#888888", "#555555"),
    "label": ("#e0e0e0", "#1f1f1f"),
    "badge_bg": ("#333333", "#e0e0e0"),
    "badge_text": ("#ffffff", "#1f1f1f"),
    "badge_border": ("#555555", "#a3a3a3"),
    "log_bg": ("#121212", "#ffffff"),
    "log_border": ("#333", "#c3c3c3"),
    "segment_container": ("#121212", "#dcdcdc"),
    "segment_button": ("#1f1f1f", "#ededed"),
    "segment_border": ("#3c3c3c", "#a3a3a3"),
    "segment_selected": ("#2c2c2c", "#a0a0a0"),
    "segment_selected_text": ("@accent@", "#000000"),
    "row_bg": ("#1c1c1c", "#f0f0f0"),
    "row_alt": ("#242424", "#e5e5e5"),
    "row_border": ("#252525", "#dcdcdc"),
    "description": ("#999", "#666"),
    "action_bg": ("#161616", "#e0e0e0"),
    "action_button": ("#2c2c2c", "#f5f5f0"),
    "action_border": ("#444444", "#b0b0b0"),
    "action_text": ("#ffffff", "#1f1f1f"),
    "delete_text": ("#ff4d4d", "#cc0000"),
    "profile_help": ("#888", "#666"),
}

_TEMPLATE = """
QWidget { background-color: @window@; color: @text@; }
QPushButton { background-color: @button@; border: 1px solid @border@; border-radius: 5px; padding: 3px 8px; font-size: 14px; }
QPushButton:hover { background-color: @hover@; border: 1px solid @hover_border@; }
QPushButton#primary { background-color: #721c24; border: 1px solid #f5c6cb; color: #f8d7da; font-weight: bold; }
QPushButton:pressed { background-color: @border@; }
QGroupBox { font-weight: bold; font-size: 15px; border: 1px solid @border@; margin-top: 20px; padding-top: 20px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 10px; }
QTextEdit, QPlainTextEdit { background-color: @editor@; color: @text@; border: 1px solid @border@; border-radius: 5px; padding: 8px; }
QLineEdit { background-color: @editor@; color: @text@; border: 1px solid @border@; border-radius: 5px; padding: 3px; }
QTabBar::tab { background-color: @button@; color: @text@; padding: 5px 15px; margin: 2px; border-top-left-radius: 5px; border-top-right-radius: 5px; min-width: 80px; }
QTabBar::tab:selected { background-color: @selected@; border: 1px solid @hover_border@; border-bottom: none; border-top-left-radius: 5px; border-top-right-radius: 5px; }
QTabBar::tab:hover { background-color: @hover@; border: 1px solid @hover_border@; }
QTabBar::tab:!selected { margin-top: 3px; }
QCheckBox { color: @text@; spacing: 8px; }
QCheckBox:checked { color: @checkbox_checked@; font-weight: bold; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid @checkbox_border@; background-color: @checkbox_bg@; border-radius: 3px; }
QCheckBox::indicator:hover { border: 1px solid @checkbox_hover_border@; }
QCheckBox::indicator:checked { background-color: @checkbox_checked_bg@; border: 1px solid @accent@; }
QCheckBox#switch::indicator { width: 36px; height: 18px; border-radius: 9px; border: 1px solid @switch_border@; background-color: @checkbox_bg@; }
QCheckBox#switch::indicator:checked { background-color: @checkbox_checked_bg@; border: 1px solid @accent@; }
QCheckBox#switch::indicator:unchecked { background-color: @switch_unchecked@; }
QCheckBox:disabled { color: gray; }
QCheckBox::indicator:disabled { background-color: #555; border: 1px solid #444; }
QScrollBar:vertical { background-color: @button@; width: 16px; margin: 16px 0 16px 0; border: 1px solid @border@; }
QScrollBar::handle:vertical { background-color: @scroll_handle@; min-height: 20px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { background-color: @button@; height: 16px; subcontrol-origin: margin; border: 1px solid @border@; }
QScrollBar::add-line:vertical:hover, QScrollBar::sub-line:vertical:hover { background-color: @scroll_handle@; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QComboBox { background-color: @combo@; color: @text@; border: 1px solid @border@; border-radius: 5px; padding: 3px; }
QComboBox QAbstractItemView { background-color: @combo@; color: @text@; border: 1px solid @border@; selection-background-color: @selected@; }
QListWidget { background-color: @list_bg@; color: @text@; border: 1px solid @border@; }
QListWidget::item:selected { background-color: @selected@; }
QListWidget#nav-list { border: none; padding: 0px; background-color: @nav_bg@; border-right: 1px solid @border@; outline: none; }
QListWidget#nav-list::item { height: 48px; padding-left: 15px; border-left: 4px solid transparent; border-bottom: 1px solid @row_border@; }
QListWidget#nav-list::item:selected { background-color: @selected@; color: @checkbox_checked@; border-left: 4px solid @accent@; }
QToolTip { background-color: @tooltip@; color: @text@; border: 1px solid @border@; padding: 3px; border-radius: 5px; }
QLabel[greaterCountLabel="true"] { color: gray; font-style: italic; }
QSpinBox[autoSyncSpin="true"] { background-color: @auto_sync@; color: @auto_sync_text@; }
QLabel[affixHeaderLabel="true"] { color: @label@; }
QCheckBox[greaterCheckbox="true"] { background-color: transparent; }
QPushButton[hotkeyButton="true"] { text-align: left; padding-left: 5px; }
QLabel#key-badge { background-color: @badge_bg@; color: @badge_text@; border: 1px solid @badge_border@; border-radius: 4px; padding: 2px 6px; }
QPlainTextEdit#log-viewer, QTextEdit#log-viewer { background-color: @log_bg@; color: @text@; border: 1px solid @log_border@; }
QWidget#segmented-container { background-color: @segment_container@; border: 1px solid @border@; border-radius: 6px; }
QPushButton#segment-btn { background-color: @segment_button@; border: 1px solid @segment_border@; border-radius: 4px; padding: 4px 12px; font-size: 13px; font-weight: normal; }
QPushButton#segment-btn:checked { background-color: @segment_selected@; border: 1px solid @accent@; color: @segment_selected_text@; font-weight: bold; }
QPushButton#row-action-btn, QPushButton#delete-profile-btn { background-color: transparent; border: none; font-weight: normal; padding: 3px 8px; font-size: 13px; }
QPushButton#row-action-btn:hover, QPushButton#delete-profile-btn:hover { background-color: @hover@; border-radius: 4px; }
QPushButton#delete-profile-btn { color: @delete_text@; }
QWidget#profile-row { background-color: @row_bg@; border-bottom: 1px solid @row_border@; }
QWidget#profile-row[alt="true"] { background-color: @row_alt@; }
QLabel#description-label { color: @description@; font-size: 11px; }
QLabel#setting-title { font-weight: bold; font-size: 13px; }
QWidget#action-bar { background-color: @action_bg@; border-top: 1px solid @border@; }
QWidget#action-bar QPushButton { background-color: @action_button@; border: 1px solid @action_border@; color: @action_text@; }
QWidget#action-bar QPushButton:hover { border: 1px solid @accent@; }
QLabel#profile-help { color: @profile_help@; font-size: 11px; font-style: italic; border-left: 2px solid @accent@; padding-left: 8px; margin-bottom: 5px; }
QFrame#drop-indicator { background-color: @accent@; }
"""


def _render(*, dark: bool) -> str:
    secondary = "QPushButton#secondary { background-color: transparent; border: 1px solid #3c3c3c; }\n"
    stylesheet = (secondary if dark else "") + _TEMPLATE
    for field, (dark_color, light_color) in _COLORS.items():
        stylesheet = stylesheet.replace(f"@{field}@", dark_color if dark else light_color)
    return stylesheet.replace("@accent@", "{accent}")


DARK_THEME_TEMPLATE = _render(dark=True)
LIGHT_THEME_TEMPLATE = _render(dark=False)
