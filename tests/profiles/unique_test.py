from src.profiles import GlobalUniqueModel
from src.profiles.unique import UniquesTab, UniqueWidget


def test_unique_widget_updates_all_thresholds(qapp) -> None:
    model = GlobalUniqueModel()
    widget = UniqueWidget(model)

    widget.profile_alias.setText("  build alias  ")
    widget.min_power.setValue(800)
    widget.min_greater.setValue(3)
    widget.min_percent.setValue(75)

    assert model == GlobalUniqueModel(
        profile_alias="build alias", min_power=800, min_greater_affix_count=3, min_percent_of_aspect=75
    )


def test_uniques_tab_adds_and_removes_rules(qapp, click) -> None:
    models = [GlobalUniqueModel(profile_alias="existing")]
    tab = UniquesTab(models)
    tab.load()

    click(tab, "Create Rule")
    assert len(models) == 2
    assert tab.tab_names() == ["Unique Rule 0", "Unique Rule 1"]

    tab.close_tab(0)
    assert models == [GlobalUniqueModel()]
    assert tab.tab_names() == ["Unique Rule 0"]
