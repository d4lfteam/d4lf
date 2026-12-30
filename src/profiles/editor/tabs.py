from abc import abstractmethod

from PyQt6.QtWidgets import QLabel, QPushButton, QTabWidget, QToolBar, QVBoxLayout, QWidget

from src.profiles.editor.pickers import select_to_delete


class TabGroupWidget[ModelT](QWidget):
    def __init__(self, models: list[ModelT], kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.models = models
        self.kind = kind
        self.loaded = False

    def load(self) -> None:
        if not self.loaded:
            self.setup_ui()
            self.loaded = True

    def setup_ui(self) -> None:
        lock_message = self.prepare_models()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 20, 0, 20)

        self.tab_widget = QTabWidget(self)
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.tabCloseRequested.connect(self.close_tab)

        self.toolbar = QToolBar(self)
        self.toolbar.setMinimumHeight(50)
        self.toolbar.setContentsMargins(10, 10, 10, 10)
        self.toolbar.setMovable(False)
        for button in self.toolbar_buttons():
            self.toolbar.addWidget(button)

        if lock_message is None:
            for index, model in enumerate(self.models):
                self.tab_widget.addTab(self.create_editor(model), self.tab_label(model, index))
        else:
            self.warning_label = QLabel(lock_message)
            self.warning_label.setWordWrap(True)
            main_layout.addWidget(self.warning_label)
            self.tab_widget.setEnabled(False)
            self.toolbar.setEnabled(False)

        main_layout.addWidget(self.toolbar)
        main_layout.addWidget(self.tab_widget)

    def prepare_models(self) -> str | None:
        return None

    @abstractmethod
    def create_editor(self, model: ModelT) -> QWidget: ...

    @abstractmethod
    def tab_label(self, model: ModelT, index: int) -> str: ...

    @abstractmethod
    def create_model(self) -> ModelT | None: ...

    def tab_names(self) -> list[str]:
        return [self.tab_widget.tabText(i) for i in range(self.tab_widget.count())]

    def toolbar_buttons(self) -> list[QPushButton]:
        add_button = QPushButton(f"Create {self.kind}")
        add_button.clicked.connect(self.add_item)
        remove_button = QPushButton(f"Remove {self.kind}")
        remove_button.clicked.connect(self.remove_item)
        return [add_button, remove_button]

    def add_item(self) -> None:
        model = self.create_model()
        if model is None:
            return
        self.models.append(model)
        self.tab_widget.addTab(self.create_editor(model), self.tab_label(model, self.tab_widget.count()))

    def close_tab(self, index: int) -> None:
        self.tab_widget.removeTab(index)
        self.models.pop(index)

    def remove_item(self) -> None:
        entries = [(name, i) for i, name in enumerate(self.tab_names())]
        for index in reversed(select_to_delete(self, "Delete Items", "Items", "Select items to delete:", entries)):
            self.close_tab(index)
