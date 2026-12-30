import pytest
from pydantic import ValidationError

from src.game_data import ItemRarity
from src.profiles import GlobalUniqueModel, ItemFilterModel


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("min_greater_affix_count", 5, r"must be in \[0, 4\]"),
        ("min_greater_affix_count", -1, r"must be in \[0, 4\]"),
        ("min_percent_of_aspect", 101, "must be less than or equal to 100"),
        ("min_percent_of_aspect", -1, "must be greater than zero"),
        ("min_power", -1, "must be greater than zero"),
        ("unexpected", 1, "Extra inputs are not permitted"),
    ],
)
def test_out_of_range_and_unknown_values_fail(field, value, message) -> None:
    with pytest.raises(ValidationError, match=message):
        GlobalUniqueModel.model_validate({field: value})


@pytest.mark.parametrize("values", [(0, 0, 0), (4, 100, 1)])
def test_boundary_values_are_accepted(values) -> None:
    fields = ("min_greater_affix_count", "min_percent_of_aspect", "min_power")
    model = GlobalUniqueModel.model_validate(dict(zip(fields, values, strict=True)))
    assert (model.min_greater_affix_count, model.min_percent_of_aspect, model.min_power) == values


def test_rarities_accept_single_mixed_case_and_enum_values() -> None:
    assert ItemFilterModel.model_validate({"rarity": "Rare"}).rarities == [ItemRarity.Rare]
    model = ItemFilterModel(rarities=["LEGENDARY", ItemRarity.Mythic])
    assert model.rarities == [ItemRarity.Legendary, ItemRarity.Mythic]
    with pytest.raises(ValidationError, match="rarities must be strings or item rarity values"):
        ItemFilterModel.model_validate({"rarity": 3})
