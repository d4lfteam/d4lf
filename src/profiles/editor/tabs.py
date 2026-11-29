from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QTabWidget, QToolBar, QVBoxLayout, QWidget

from src.profiles.editor.pickers import SelectToDeleteDialog


class TabGroupWidget[ModelT](QWidget):
    """Shared base for profile editor tabs that show one sub-editor per model in a closable QTabWidget.

    Subclasses must implement create_editor(), tab_label(), and create_model(), and may override the
    other hooks below to customize toolbar buttons, labels, and post-change behavior (e.g. renaming
    tabs).
    """

    def __init__(self, models: list[ModelT], parent: QWidget | None = None) -> None:
        super().__init__(parent)  # ty: ignore[invalid-argument-type]  # PyQt6 stub bug, see #912
        self.models = models
        self.loaded = False
        self.warning_label: QLabel | None = None

    def load(self) -> None:
        if not self.loaded:
            self.setup_ui()
            self.loaded = True

    def setup_ui(self) -> None:
        lock_message = self.prepare_models()

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 20, 0, 20)

        self.tab_widget = QTabWidget(self)
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.tabCloseRequested.connect(self.close_tab)

        if lock_message is not None:
            self.warning_label = QLabel(lock_message)
            self.warning_label.setWordWrap(True)
            self.main_layout.addWidget(self.warning_label)
        else:
            for index, model in enumerate(self.models):
                self.tab_widget.addTab(self.create_editor(model), self.tab_label(model, index))

        corner = self.corner_widget()
        if corner is not None:
            self.tab_widget.setCornerWidget(corner)

        self.toolbar = QToolBar(self.toolbar_name(), self)
        self.toolbar.setMinimumHeight(50)
        self.toolbar.setContentsMargins(10, 10, 10, 10)
        self.toolbar.setMovable(False)
        for button in self.toolbar_buttons():
            self.toolbar.addWidget(button)
        if lock_message is not None:
            self.tab_widget.setEnabled(False)
            self.toolbar.setEnabled(False)

        self.main_layout.addWidget(self.toolbar)
        self.main_layout.addWidget(self.tab_widget)

    # --- Hooks for subclasses ---

    def prepare_models(self) -> str | None:
        """Called once, before tabs are built, to normalize/validate self.models in place.

        Returning a message locks the editor: no tabs are built, the message is shown, and the controls are disabled.
        """
        return None

    def toolbar_name(self) -> str:
        return "TabGroupToolbar"

    def corner_widget(self) -> QWidget | None:
        return None

    def create_editor(self, model: ModelT) -> QWidget:
        msg = "Subclasses must implement create_editor()."
        raise NotImplementedError(msg)

    def tab_label(self, model: ModelT, index: int) -> str:
        msg = "Subclasses must implement tab_label()."
        raise NotImplementedError(msg)

    def create_model(self) -> ModelT | None:
        """Return a new model to add, or None if the user cancelled the creation flow."""
        msg = "Subclasses must implement create_model()."
        raise NotImplementedError(msg)

    def tab_names(self) -> list[str]:
        return [self.tab_widget.tabText(i) for i in range(self.tab_widget.count())]

    def add_button_text(self) -> str:
        return "Add"

    def remove_button_text(self) -> str:
        return "Remove"

    def toolbar_buttons(self) -> list[QPushButton]:
        add_button = QPushButton(self.add_button_text())
        add_button.clicked.connect(self.add_item)
        remove_button = QPushButton(self.remove_button_text())
        remove_button.clicked.connect(self.remove_item)
        return [add_button, remove_button]

    def after_models_changed(self) -> None:
        """Called after a tab/model is added or removed. No-op by default."""

    # --- Shared behavior ---

    def add_item(self) -> None:
        model = self.create_model()
        if model is None:
            return
        self.models.append(model)
        index = self.tab_widget.count()
        self.tab_widget.addTab(self.create_editor(model), self.tab_label(model, index))
        self.after_models_changed()

    def close_tab(self, index: int) -> None:
        self.tab_widget.removeTab(index)
        self.models.pop(index)
        self.after_models_changed()

    def remove_item(self) -> None:
        entries = [(name, i) for i, name in enumerate(self.tab_names())]
        dialog = SelectToDeleteDialog("Delete Items", "Items", "Select items to delete:", entries, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for index in reversed(dialog.get_value()):
                self.tab_widget.removeTab(index)
                self.models.pop(index)
            self.after_models_changed()
