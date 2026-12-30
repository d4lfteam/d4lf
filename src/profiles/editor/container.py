from typing import override

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QFont, QMouseEvent
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QSpacerItem, QStackedLayout, QVBoxLayout, QWidget


class Header(QWidget):
    clicked = pyqtSignal()

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        stacked = QStackedLayout(self)
        stacked.setStackingMode(QStackedLayout.StackingMode.StackAll)
        background = QLabel()
        background.setStyleSheet("QLabel{ background-color: rgb(93, 93, 93); padding-top: -20px; border-radius:2px}")

        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(11, 0, 11, 0)

        self.icon = QLabel(">")
        self.icon.setStyleSheet("QLabel { font-weight: bold; font-size: 20px; color: #ffffff }")
        layout.addWidget(self.icon)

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

    @override
    def mousePressEvent(self, a0: QMouseEvent | None) -> None:
        self.clicked.emit()


class Container(QWidget):
    first_expansion = pyqtSignal()

    def __init__(self, name: str, color_background: bool = False) -> None:
        super().__init__()
        self.populated = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        if color_background:
            self.content_widget.setStyleSheet(
                ".QWidget{background-color: rgb(73, 73, 73); "
                "margin-left: 2px; padding-top: 20px; margin-right: 2px}"
                ".QLabel{background-color: rgb(73, 73, 73)}"
            )

        self._header = Header(name)
        self._header.clicked.connect(self._toggle)
        layout.addWidget(self._header)
        layout.addWidget(self.content_widget)
        self.collapse()

    @property
    def title(self) -> str:
        return self._header.label.text()

    @title.setter
    def title(self, title: str) -> None:
        self._header.label.setText(title)

    def _toggle(self) -> None:
        self.collapse() if self.content_widget.isVisible() else self.expand()

    def expand(self) -> None:
        if not self.populated:
            self.first_expansion.emit()
            self.populated = True
        self.content_widget.setVisible(True)
        self._header.icon.setText("v")

    def collapse(self) -> None:
        self.content_widget.setVisible(False)
        self._header.icon.setText(">")
