import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent

from src.profiles.editor import searchable_combo
from src.profiles.editor.helpers import IgnoreScrollWheelSpinBox


def test_contains_search_matches_inside_names(qapp) -> None:
    combo = searchable_combo(["Cold Damage", "Armor"], match_contains=True)
    completer = combo.completer()
    assert completer is not None
    completer.setCompletionPrefix("Damage")
    assert completer.completionCount() == 1
    assert completer.currentCompletion() == "Cold Damage"


@pytest.mark.parametrize(("focused", "value"), [(False, 5), (True, 6)])
def test_wheel_only_changes_a_focused_spin_box(qapp, monkeypatch, focused, value) -> None:
    spin = IgnoreScrollWheelSpinBox(10, 5)
    monkeypatch.setattr(spin, "hasFocus", lambda: focused)
    event = QWheelEvent(
        QPointF(),
        QPointF(),
        QPoint(),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    spin.wheelEvent(event)

    assert spin.value() == value
    assert event.isAccepted() is focused
