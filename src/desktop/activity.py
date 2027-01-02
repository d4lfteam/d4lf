import logging
import re
from threading import Lock
from typing import ClassVar, override

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget


class ANSIConsoleWidget(QPlainTextEdit):
    ANSI_PATTERN = re.compile(r"\x1b\[(\d+)(;\d+)*m")
    ANSI_COLORS: ClassVar[dict[str, str]] = {
        "30": "#000000",
        "31": "#AA0000",
        "32": "#00AA00",
        "33": "#AA5500",
        "34": "#0000AA",
        "35": "#AA00AA",
        "36": "#00AAAA",
        "37": "#AAAAAA",
        "90": "#555555",
        "91": "#FF5555",
        "92": "#55FF55",
        "93": "#FFFF55",
        "94": "#5555FF",
        "95": "#FF55FF",
        "96": "#AAFFFF",
        "97": "#FFFFFF",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        font = self.font()
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.setStyleSheet("background-color: black; color: white; font-size: 12px;")

    def append_ansi_text(self, text: str) -> None:
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.beginEditBlock()
        if cursor.position():
            cursor.insertBlock()
        style = QTextCharFormat()
        start = 0
        for match in self.ANSI_PATTERN.finditer(text):
            if match.start() > start:
                cursor.insertText(text[start : match.start()], style)
            for code in match.group()[2:-1].split(";"):
                if code in self.ANSI_COLORS:
                    style.setForeground(QColor(self.ANSI_COLORS[code]))
                elif code == "0":
                    style.clearForeground()
            start = match.end()
        if start < len(text):
            cursor.insertText(text[start:], style)
        cursor.endEditBlock()
        self.setTextCursor(cursor)


class QtLogHandler(logging.Handler, QObject):
    # Keep logging.shutdown from resolving this attribute through QObject after
    # Qt has already torn down the C++ wrapper.
    flushOnClose = True  # ruff:ignore[N815]
    log_signal = pyqtSignal(str)
    _ready = pyqtSignal()

    def __init__(self, text_widget: QTextEdit | None = None) -> None:
        logging.Handler.__init__(self)
        QObject.__init__(self)
        self.setLevel(logging.DEBUG)
        self._pending_lock = Lock()
        self._pending: list[str] = []
        self._ready.connect(self._deliver)
        if text_widget is not None:
            self.log_signal.connect(text_widget.append)
            self.log_signal.connect(text_widget.ensureCursorVisible)

    @override
    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            with self._pending_lock:
                self._pending.append(message)
                first = len(self._pending) == 1
            # Only the first pending record needs to wake the GUI thread.
            if first:
                self._ready.emit()
        except RuntimeError:
            self.handleError(record)

    @pyqtSlot()
    def _deliver(self) -> None:
        with self._pending_lock:
            messages, self._pending = self._pending, []
        self.log_signal.emit("\n".join(messages))
