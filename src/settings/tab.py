from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from pydantic import ValidationError
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.settings import CATEGORY_KEY, HIDE_FROM_GUI_KEY, IS_HOTKEY_KEY, GeneralModel, SettingsCategory, get_settings
from src.settings.controls import create_control, prompt_restart, reset_control

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.settings.types import SettingValue
    from src.type_aliases import JsonObject

GROUP_TITLES = {SettingsCategory.HOTKEYS: "Key Bindings", SettingsCategory.ADVANCED: "Technical Settings"}
THEME_KEYS = {"theme", "colorblind_mode"}


@dataclass(frozen=True)
class SettingRow:
    section: str
    key: str
    title: str
    description: str
    label: QWidget
    control: QWidget
    group: QGroupBox

    def matches(self, query: str) -> bool:
        return query in self.title.lower() or query in self.description.lower()

    def set_visible(self, visible: bool) -> None:
        self.label.setVisible(visible)
        self.control.setVisible(visible)


class ConfigTab(QWidget):
    settings_changed = pyqtSignal(frozenset)

    def __init__(self, theme_changed_callback: Callable[[], None] | None = None) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.theme_changed_callback = theme_changed_callback
        self._settings = get_settings()
        self._saving = False
        self.rows: dict[tuple[str, str], SettingRow] = {}
        self._group_boxes: dict[str, QGroupBox] = {}
        self._pages: dict[str, QVBoxLayout] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        search_container = QWidget()
        search_hbox = QHBoxLayout(search_container)
        search_hbox.setContentsMargins(10, 0, 10, 0)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Search settings...")
        self.search_input.textChanged.connect(self._filter_settings)
        search_hbox.addWidget(self.search_input)
        layout.addWidget(search_container)
        main_content = QWidget()
        content_hbox = QHBoxLayout(main_content)
        content_hbox.setContentsMargins(0, 0, 0, 0)
        content_hbox.setSpacing(2)
        self.nav_list = QListWidget()
        self.nav_list.setObjectName("nav-list")
        self.nav_list.setSpacing(0)
        self.nav_list.setUniformItemSizes(True)
        self.nav_list.setFixedWidth(160)
        self.stacked_widget = QStackedWidget()
        self.nav_list.currentRowChanged.connect(self.stacked_widget.setCurrentIndex)
        content_hbox.addWidget(self.nav_list)
        content_hbox.addWidget(self.stacked_widget, stretch=1)
        layout.addWidget(main_content, stretch=1)
        self.search_results_page = QScrollArea()
        self.search_results_page.setWidgetResizable(True)
        self.search_results_container = QWidget()
        self.search_results_layout = QVBoxLayout(self.search_results_container)
        self.search_results_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.search_results_page.setWidget(self.search_results_container)
        self._build_sections()
        action_bar = QWidget()
        action_bar.setObjectName("action-bar")
        action_hbox = QHBoxLayout(action_bar)
        action_hbox.setContentsMargins(10, 10, 10, 10)
        reset_button = QPushButton("Reset to defaults")
        reset_button.clicked.connect(self.reset_button_click)
        action_hbox.addWidget(reset_button)
        action_hbox.addStretch()
        layout.addWidget(action_bar)
        # Another thread can reload the settings, so the signal moves the update to the GUI thread.
        listener = self.settings_changed.emit
        self.settings_changed.connect(self._show_changed_settings)
        self._settings.register_change_listener(listener)
        self.destroyed.connect(partial(self._settings.unregister_change_listener, listener))

    def _show_changed_settings(self, changed_keys: frozenset[str]) -> None:
        if self._saving:
            return
        if "general.max_stash_tabs" in changed_keys:
            changed_keys |= {"general.check_chest_tabs"}
        models = self._settings.section_models
        for changed in changed_keys:
            section, key = changed.split(".", 1)
            self._reset_control(section, key, getattr(models[section], key))
        if self.theme_changed_callback and changed_keys & {f"general.{key}" for key in THEME_KEYS}:
            self.theme_changed_callback()

    def _build_sections(self) -> None:
        categories_map = {}
        for section, model in self._settings.section_models.items():
            meta_all = model.model_json_schema()["properties"]
            for key, val in model:
                if key == "profiles":
                    continue
                meta = meta_all[key]
                if meta.get(HIDE_FROM_GUI_KEY):
                    continue
                cat = meta[CATEGORY_KEY]
                categories_map.setdefault(cat, []).append((section, key, val, meta))
        for cat_name in SettingsCategory:
            settings_list = categories_map.get(cat_name)
            if not settings_list:
                continue
            layout = self._create_page(cat_name)
            gb = QGroupBox(GROUP_TITLES.get(cat_name, cat_name.replace("&", "&&")))
            grid = QGridLayout(gb)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(2, 1)
            for section, key, val, meta in settings_list:
                self._add_setting_row(grid, gb, section, key, val, meta)
            layout.addWidget(gb)
            self._group_boxes[cat_name] = gb

    def _create_page(self, name: str) -> QVBoxLayout:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(10, 20, 10, 10)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(container)
        self.nav_list.addItem(name)
        self.stacked_widget.addWidget(scroll)
        self._pages[name] = layout
        return layout

    def _add_setting_row(
        self, grid: QGridLayout, group: QGroupBox, section: str, key: str, val: SettingValue, meta: JsonObject
    ) -> None:
        title = str(meta["title"])
        description = str(meta["description"])
        label_container = QWidget()
        label_vbox = QVBoxLayout(label_container)
        label_vbox.setContentsMargins(0, 0, 10, 0)
        label_vbox.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setObjectName("setting-title")
        title_lbl.setWordWrap(True)
        desc_lbl = QLabel(description)
        desc_lbl.setObjectName("description-label")
        desc_lbl.setWordWrap(True)
        label_vbox.addWidget(title_lbl)
        label_vbox.addWidget(desc_lbl)
        control = create_control(section, key, val, bool(meta.get(IS_HOTKEY_KEY)), self.save)
        if key.startswith("filter_"):
            control.setToolTip(description)
        row = grid.rowCount()
        grid.addWidget(label_container, row, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(control, row, 2, Qt.AlignmentFlag.AlignTop)
        self.rows[section, key] = SettingRow(section, key, title, description, label_container, control, group)

    def save(self, section: str, key: str, value: SettingValue) -> bool:
        model = self._settings.section_models[section]
        previous = getattr(model, key)
        values = model.model_dump(mode="python")
        values[key] = value
        try:
            type(model)(**values)
        except ValidationError as error:
            self._reset_control(section, key, previous)
            QMessageBox.critical(
                self,
                "Error validating value",
                f"There was an error setting {key} to {value}. Your value has been reset to its previous version."
                f"\n\n{error}",
            )
            return False
        self._saving = True
        try:
            self._settings.save_value(section, key, value)
        finally:
            self._saving = False
        if str(previous) == str(value):
            return True
        if key == "max_stash_tabs" and isinstance(model, GeneralModel):
            self._reset_control(section, "check_chest_tabs", model.check_chest_tabs)
        elif key == "vision_mode_type":
            prompt_restart(self)
        elif key in THEME_KEYS and self.theme_changed_callback:
            self.theme_changed_callback()
        return True

    def _reset_control(self, section: str, key: str, value: SettingValue) -> None:
        if row := self.rows.get((section, key)):
            reset_control(row.control, value)

    def _filter_settings(self, text: str) -> None:
        query = text.lower().strip()
        if not query:
            self.nav_list.show()
            self.stacked_widget.setCurrentIndex(self.nav_list.currentRow())
            for name, gb in self._group_boxes.items():
                gb.setVisible(True)
                self._pages[name].addWidget(gb)
            for row in self.rows.values():
                row.set_visible(True)
            return
        if self.stacked_widget.currentWidget() != self.search_results_page:
            self.nav_list.hide()
            self.stacked_widget.addWidget(self.search_results_page)
            self.stacked_widget.setCurrentWidget(self.search_results_page)
            for gb in self._group_boxes.values():
                self.search_results_layout.addWidget(gb)
        for row in self.rows.values():
            row.set_visible(row.matches(query))
        for gb in self._group_boxes.values():
            # isHidden() is the row's own state; isVisible() would also reflect a hidden group box
            gb.setVisible(any(not row.label.isHidden() for row in self.rows.values() if row.group is gb))

    def show_tab(self) -> None:
        for section in self._settings.section_models:
            self._reset_section(section)

    def reset_button_click(self) -> None:
        current_item = self.nav_list.currentItem()
        if not current_item or self.search_input.text():
            self._perform_global_reset()
            return
        tab_name = current_item.text()
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("Reset Settings")
        msg.setText(f"Would you like to reset only the '{tab_name}' settings or all settings to defaults?")
        btn_tab = msg.addButton(f"Reset {tab_name}", QMessageBox.ButtonRole.ActionRole)
        btn_all = msg.addButton("Reset All Tabs", QMessageBox.ButtonRole.ActionRole)
        msg.addButton(QMessageBox.StandardButton.Cancel)
        msg.exec()
        clicked = msg.clickedButton()
        if clicked == btn_all:
            self._perform_global_reset(confirm=True)
        elif clicked == btn_tab:
            self._reset_current_category(tab_name)

    def _perform_global_reset(self, confirm: bool = False) -> None:
        if confirm:
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setText("This will reset ALL custom values in your params.ini. Are you sure?")
            msg.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
            if msg.exec() != QMessageBox.StandardButton.Ok:
                return
        self._settings.load(clear=True)
        self.show_tab()

    def _reset_current_category(self, category_name: str) -> None:
        group = self._group_boxes[category_name]
        sections: set[str] = set()
        for row in self.rows.values():
            if row.group is group:
                self._settings.reset_field(row.section, row.key)
                sections.add(row.section)
        for section in sections:
            self._reset_section(section)

    def _reset_section(self, section: str) -> None:
        for key, value in self._settings.section_models[section]:
            self._reset_control(section, key, value)
