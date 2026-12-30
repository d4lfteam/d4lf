from src.profiles import AspectUniqueFilterModel, CharmFilterModel, ItemFilterModel, SealFilterModel
from src.profiles.pool_controls import UniqueAspectSection, UniqueAspectWidget


def test_existing_aspects_load_on_first_expansion_and_rename_the_title(qapp) -> None:
    config = ItemFilterModel(unique_aspect=[AspectUniqueFilterModel(name="ancients_oath")])
    section = UniqueAspectSection(config, "affix")

    assert section.title == "Unique Aspects - ancients_oath"
    assert section.aspect_list.count() == 0
    section.expand()
    widget = section.aspect_list.itemWidget(section.aspect_list.item(0))
    assert isinstance(widget, UniqueAspectWidget)

    widget.name_combo.setCurrentText("fractured_winterglass")
    widget.name_combo.setCurrentText("unknown")

    assert config.unique_aspect[0].name == "fractured_winterglass"
    assert section.title == "Unique Aspects - fractured_winterglass"


def test_add_uses_prefix_and_remove_updates_config(qapp, click) -> None:
    config = SealFilterModel()
    section = UniqueAspectSection(config, "seal")

    click(section, "Add Unique Aspect")
    (aspect,) = config.unique_aspect
    assert aspect.name.startswith("seal_of")
    assert section.title == f"Unique Aspects - {aspect.name}"

    section.aspect_list.setCurrentRow(0)
    click(section, "Remove Unique Aspect")
    assert config.unique_aspect == []
    assert section.title == "Unique Aspects - None"


def test_add_is_blocked_for_charms_with_sets(qapp, warning) -> None:
    config = CharmFilterModel(set=["sescherons_fury"])

    UniqueAspectSection(config, "charm").add_aspect()

    assert warning.called
    assert config.unique_aspect == []
