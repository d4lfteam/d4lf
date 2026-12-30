from PyQt6.QtCore import QObject, pyqtSignal

from src import importing


class ImporterWindowStub(QObject):
    import_completed = pyqtSignal()


class CompletionRecorder(QObject):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def record(self) -> None:
        self.calls += 1


def test_create_importer_window_connects_import_completed_callback(monkeypatch) -> None:
    monkeypatch.setattr(importing, "ImporterWindow", ImporterWindowStub)
    recorder = CompletionRecorder()

    connected = importing.create_importer_window(on_import_completed=recorder.record)
    unconnected = importing.create_importer_window()
    connected.import_completed.emit()
    unconnected.import_completed.emit()

    assert recorder.calls == 1
