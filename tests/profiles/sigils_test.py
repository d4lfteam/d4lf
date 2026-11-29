import pytest
from pydantic import ValidationError

from src.profiles import ProfileModel, SigilConditionModel, SigilFilterModel


class TestSigilConditionModel:
    def test_basic_usage(self) -> None:

        profile = ProfileModel(
            name="test", Sigils={"blacklist": ["monster_cold_resist"], "whitelist": [], "priority": "blacklist"}
        )
        assert len(profile.sigils.blacklist) > 0

    def test_parse_string(self) -> None:
        model = SigilConditionModel.model_validate("monster_cold_resist")
        assert model.name == "monster_cold_resist"

    def test_parse_dict(self) -> None:
        model = SigilConditionModel.model_validate({"name": "monster_cold_resist", "condition": []})
        assert model.name == "monster_cold_resist"
        assert model.condition == []

    def test_parse_list(self) -> None:
        # Conditions must be valid sigil affixes/dungeons
        model = SigilConditionModel.model_validate(["monster_cold_resist", "monster_fire_resist"])
        assert model.name == "monster_cold_resist"
        assert len(model.condition) > 0

    def test_parse_empty_list_fails(self) -> None:
        with pytest.raises(ValidationError, match="list cannot be empty"):
            SigilConditionModel.model_validate([])

    def test_parse_invalid_type_fails(self) -> None:
        with pytest.raises(ValidationError, match="must be str or list"):
            SigilConditionModel.model_validate(123)


class TestSigilFilterModel:
    def test_basic_structure(self) -> None:
        model = SigilFilterModel(blacklist=[], whitelist=[], priority="blacklist")
        assert model.priority == "blacklist"
