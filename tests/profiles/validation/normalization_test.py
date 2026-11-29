import json

from src.profiles import GlobalUniqueModel, ItemFilterModel


class TestEdgeCases:
    def test_empty_string_fields(self) -> None:
        model = GlobalUniqueModel(profile_alias="")
        assert not model.profile_alias

        exported_snake = json.loads(model.model_dump_json(by_alias=False))
        assert not exported_snake["profile_alias"]

        exported_camel = json.loads(model.model_dump_json(by_alias=True))
        assert not exported_camel["profileAlias"]

    def test_zero_values(self) -> None:
        model = GlobalUniqueModel(min_greater_affix_count=0, min_percent_of_aspect=0, min_power=0)
        assert model.min_greater_affix_count == 0
        assert model.min_percent_of_aspect == 0
        assert model.min_power == 0

    def test_boundary_values(self) -> None:
        model = GlobalUniqueModel(min_greater_affix_count=4, min_percent_of_aspect=100, min_power=1)
        assert model.min_greater_affix_count == 4
        assert model.min_percent_of_aspect == 100
        assert model.min_power == 1

    def test_validate_by_name_and_alias_enable_both(self) -> None:
        model1 = ItemFilterModel(min_power=800)
        assert model1.min_power == 800

        model2 = ItemFilterModel(minPower=850)
        assert model2.min_power == 850

    def test_field_order_independence(self) -> None:
        model1 = GlobalUniqueModel(min_power=800, minGreaterAffixCount=2)
        model2 = GlobalUniqueModel(minGreaterAffixCount=2, min_power=800)
        assert model1.min_power == model2.min_power
        assert model1.min_greater_affix_count == model2.min_greater_affix_count
