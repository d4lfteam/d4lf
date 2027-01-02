import logging
from threading import Thread

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QTextEdit

from src.desktop.activity import ANSIConsoleWidget, QtLogHandler


def test_ansi_console_escapes_text_and_renders_colors(qapp: QApplication) -> None:
    widget = ANSIConsoleWidget()

    widget.append_ansi_text("\x1b[31mred <item>\x1b[0m")

    document = widget.document()
    assert document is not None
    assert "red &lt;item&gt;" in document.toHtml()
    assert "#aa0000" in document.toHtml()
    widget.close()


def test_ansi_console_uses_qt_monospace_style_hint(qapp: QApplication) -> None:
    widget = ANSIConsoleWidget()

    stylesheet = widget.styleSheet()
    assert "font-family" not in stylesheet
    assert "Consolas" not in stylesheet
    assert "Monospace" not in stylesheet
    assert widget.font().styleHint() == QFont.StyleHint.Monospace
    widget.close()


def test_qt_log_handler_emits_formatted_records(qapp: QApplication) -> None:
    handler = QtLogHandler()
    messages: list[str] = []
    handler.log_signal.connect(messages.append)
    handler.setFormatter(logging.Formatter("%(levelname)s:%(message)s"))

    handler.emit(logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None))

    assert messages == ["INFO:hello"]
    handler.close()


def test_qt_log_handler_can_append_to_a_plain_text_edit(qapp: QApplication) -> None:
    text_widget = QTextEdit()
    handler = QtLogHandler(text_widget)

    handler.emit(logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None))

    assert "hello" in text_widget.toPlainText()
    handler.close()
    text_widget.close()


def test_worker_bursts_render_once_in_order_without_interpreting_markup(qapp: QApplication) -> None:
    handler = QtLogHandler()
    widget = ANSIConsoleWidget()
    handler.log_signal.connect(widget.append_ansi_text)
    batches: list[str] = []
    handler.log_signal.connect(batches.append)

    def publish() -> None:
        for text in ("\x1b[1;31m<red>\x1b[0m", "  plain  &  text\nnext", "\x1b[32mgreen\x1b[0m"):
            handler.handle(logging.LogRecord("test", logging.INFO, __file__, 1, text, (), None))

    for count in (1, 2):
        worker = Thread(target=publish)
        worker.start()
        worker.join()
        qapp.processEvents()
        assert len(batches) == count
        assert widget.toPlainText() == "\n".join(["<red>\n  plain  &  text\nnext\ngreen"] * count)
        assert widget.textCursor().atEnd()
    handler.close()
    widget.close()
