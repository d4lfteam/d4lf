from PyQt6.QtTest import QSignalSpy

from src.profiles.editor import Container
from src.profiles.editor.container import Header


def test_reopening_does_not_populate_twice(qapp) -> None:
    container = Container("Rules")
    expansions = QSignalSpy(container.first_expansion)
    container.expand()
    container.collapse()
    container.expand()

    assert len(expansions) == 1
    assert not container.content_widget.isHidden()


def test_clicking_the_header_toggles_the_content(qapp) -> None:
    container = Container("Rules")
    container.show()
    header = container.findChild(Header)
    assert header is not None

    for visible in (True, False):
        header.mousePressEvent(None)
        assert container.content_widget.isVisible() is visible
