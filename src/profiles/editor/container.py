from typing import override

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QFont, QMouseEvent
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QSpacerItem, QStackedLayout, QVBoxLayout, QWidget


class Header(QWidget):
    first_expansion = pyqtSignal()  # ty: ignore[missing-argument]  # PyQt6 stub bug, see #912

    def __init__(self, name: str, content_widget: QWidget) -> None:
        super().__init__()
        self.content = content_widget
        self.name = name
        self.expand_ico = ">"
        self.collapse_ico = "v"
        self._is_first_expansion = True
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        stacked = QStackedLayout(self)
        stacked.setStackingMode(QStackedLayout.StackingMode.StackAll)
        background = QLabel()
        background.setStyleSheet("QLabel{ background-color: rgb(93, 93, 93); padding-top: -20px; border-radius:2px}")

        widget = QWidget()
        layout = QHBoxLayout(widget)

        self.icon = QLabel()
        self.icon.setText(self.expand_ico)
        self.icon.setStyleSheet("QLabel { font-weight: bold; font-size: 20px; color: #ffffff }")
        layout.addWidget(self.icon)
        layout.setContentsMargins(11, 0, 11, 0)

        font = QFont()
        font.setBold(True)
        self.label = QLabel(name)
        self.label.setStyleSheet("QLabel { margin-top: 5px; }")
        self.label.setFont(font)

        layout.addWidget(self.label)
        layout.addItem(QSpacerItem(0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding))

        stacked.addWidget(widget)
        stacked.addWidget(background)
        background.setMinimumHeight(int(layout.sizeHint().height() * 1.5))
        self.collapse()

    @override
    def mousePressEvent(self, a0: QMouseEvent | None) -> None:
        self.expand() if not self.content.isVisible() else self.collapse()

    def expand(self) -> None:
        if self._is_first_expansion:
            self.first_expansion.emit()
            self._is_first_expansion = False
        self.content.setVisible(True)
        self.icon.setText(self.collapse_ico)

    def collapse(self) -> None:
        self.content.setVisible(False)
        self.icon.setText(self.expand_ico)

    def set_name(self, name: str) -> None:
        self.name = name
        self.label.setText(name)


class Container(QWidget):
    first_expansion = pyqtSignal()  # ty: ignore[missing-argument]  # PyQt6 stub bug, see #912

    def __init__(self, name: str, color_background: bool = False) -> None:
        super().__init__()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._content_widget = QWidget()
        if color_background:
            self._content_widget.setStyleSheet(
                ".QWidget{background-color: rgb(73, 73, 73); "
                "margin-left: 2px; padding-top: 20px; margin-right: 2px}"
                ".QLabel{background-color: rgb(73, 73, 73)}"
            )

        self.header = Header(name, self._content_widget)
        layout.addWidget(self.header)
        layout.addWidget(self._content_widget)
        self.header.first_expansion.connect(self._emit_first_expansion)
        self.collapse = self.header.collapse
        self.expand = self.header.expand

    @property
    def content_widget(self) -> QWidget:
        return self._content_widget

    def _emit_first_expansion(self) -> None:
        self.first_expansion.emit()
