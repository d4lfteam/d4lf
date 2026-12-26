from PyQt6.QtTest import QSignalSpy

from src.profiles.editor import Container


def test_reopening_does_not_populate_twice(qapp) -> None:
    container = Container("Rules")
    expansions = QSignalSpy(container.first_expansion)
    container.expand()
    container.collapse()
    container.expand()

    assert len(expansions) == 1
    assert not container.content_widget.isHidden()
