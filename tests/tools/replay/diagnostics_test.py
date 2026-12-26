from src.perception import TemplateMatch
from src.tools.replay.diagnostics import _trace_label


def test_trace_label_identifies_trace() -> None:
    trace = TemplateMatch(name="x", center=(1, 2), region=[0, 0, 1, 1], score=0.5)
    assert _trace_label(trace) == "x (0.50)"
