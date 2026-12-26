from src.game_data import SigilRules
from src.profiles import SigilConditionModel
from src.profiles.sigil.widgets import SigilWidget


def test_replacing_condition_preserves_order(qapp) -> None:
    rules = SigilRules.default()
    dungeon = rules.targets("dungeon")[0]
    first, second, replacement = rules.targets("affix")[:3]
    rule = SigilConditionModel(name=dungeon.name, condition=[first.name, second.name])
    widget = SigilWidget(dungeon.display, rule, whitelist=True)
    widget.on_condition_update(first.display, replacement.display)

    assert rule.condition == [replacement.name, second.name]
