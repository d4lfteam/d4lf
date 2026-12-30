import json
from pathlib import Path
from pkgutil import resolve_name
from types import SimpleNamespace
from typing import TYPE_CHECKING

from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.rules import LoadedRules

if TYPE_CHECKING:
    from src.profiles import ProfileModel


def _decode(value):
    if "__enum__" in value:
        return resolve_name(f"{value['__enum__']}.{value['value']}")
    if "__class__" in value:
        return resolve_name(value["__class__"])(**value["fields"])
    return value


_sections = json.loads(
    (Path(__file__).parent / "data" / "fixtures.json").read_text(encoding="utf-8"), object_hook=_decode
)
fixtures = SimpleNamespace(**{name: SimpleNamespace(**section) for name, section in _sections.items()})
filters = fixtures.filters


def evaluator(profile: ProfileModel) -> FilterEvaluator:
    rules = LoadedRules()
    rules.add_profile(profile, paragon_name=profile.name)
    return FilterEvaluator(rules)
