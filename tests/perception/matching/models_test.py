from dataclasses import replace

from src.perception.matching.models import TemplateMatch


def test_template_matches_group_by_center_and_score() -> None:
    first = TemplateMatch(center=(1, 2), name="slot", region=[0, 0, 2, 2], score=0.9)
    alternate = replace(first, name="slot_medium", region=[0, 0, 3, 3])
    assert len({first, alternate}) == 1
    assert first != replace(first, score=0.8)
    assert first != replace(first, center=(2, 2))
