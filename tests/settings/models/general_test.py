import pytest
from pydantic import ValidationError

from src.settings.models.core import CATEGORY_KEY, SettingsCategory
from src.settings.models.general import GeneralModel


class TestGeneralModel:
    def test_loot_filter_overrides_default_to_enabled_with_loot_metadata(self) -> None:
        expected = {
            "filter_equipment": "Filter Equipment",
            "filter_sigils": "Filter Sigils",
            "filter_tributes": "Filter Tributes",
            "filter_seals": "Filter Seals",
            "filter_charms": "Filter Charms",
        }

        model = GeneralModel()

        assert {key: getattr(model, key) for key in expected} == dict.fromkeys(expected, True)
        for key, title in expected.items():
            field = GeneralModel.model_fields[key]
            assert field.title == title
            assert isinstance(field.json_schema_extra, dict)
            assert field.json_schema_extra[CATEGORY_KEY] == SettingsCategory.LOOT
            assert field.description is not None
            assert "all" in field.description
            assert "skipped" in field.description
            assert "including Mythic" in field.description
            assert "always kept" in field.description

    def test_profiles_empty_entries_are_removed(self) -> None:
        assert GeneralModel(profiles="alpha, , beta,   ,").profiles == ["alpha", "beta"]

    def test_check_chest_tabs_parses_one_based_text_and_keeps_zero_based_lists(self) -> None:
        assert GeneralModel(check_chest_tabs=[0, 2]).check_chest_tabs == [0, 2]
        assert GeneralModel(check_chest_tabs="3, 1").check_chest_tabs == [0, 2]

    def test_stash_tab_count_is_limited_to_six_or_seven(self) -> None:
        with pytest.raises(ValidationError, match="must be 6 or 7"):
            GeneralModel(max_stash_tabs=8)
