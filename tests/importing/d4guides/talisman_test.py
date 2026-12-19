from src.game_data import GameCatalog, ItemRarity
from src.importing import ImportOptions
from src.importing.d4guides.talisman import CATALOG_URL, TalismanCatalog, add_talismans, load_talisman_catalog
from src.importing.pipeline import Variant

URL = "https://d4guides.gg/en/build/necromancer-golem"


def test_load_talisman_catalog_fetches_from_build_page(mocker) -> None:
    driver = mocker.Mock()
    mocker.patch("src.importing.d4guides.talisman.setup_undetected_webdriver", return_value=driver)
    fetch = mocker.patch(
        "src.importing.d4guides.talisman.get_json_in_browser",
        return_value={
            "data": {
                "seals": [{"id": 8, "name": "Seal of the Diamond Mind", "rarity": "mythic_unique"}],
                "charms": [{"id": 66, "name": "Phoba of the Black Shroud", "rarity": "set", "set_id": 14}],
                "sets": [{"id": 14, "name": "Peace of the Black Shroud"}, {"id": 99, "name": "Unknown Set"}],
            }
        },
    )

    catalog = load_talisman_catalog(URL)

    driver.execute.assert_called_once_with("get", {"url": URL})
    fetch.assert_called_once_with(driver, CATALOG_URL)
    driver.quit.assert_called_once_with()
    assert list(catalog.seals) == [8]
    assert list(catalog.charms) == [66]
    assert catalog.sets == {14: "peace_of_the_black_shroud"}


def test_add_talismans_maps_seal_and_charms(mock_ini_loader, talisman_catalog: TalismanCatalog) -> None:
    GameCatalog()
    result = Variant()

    add_talismans(
        result,
        {
            "seal_id": 8,
            "charms": [261, 66, None, 999, 67],
            "charm_affixes": {"1": [{"name": "Ranks to Minion Skills"}, {"name": "Cold Resistance"}]},
        },
        talisman_catalog,
        ImportOptions(),
    )

    seal = result.seal_filters[0]
    unique_charm, set_charm = result.charm_filters
    assert seal.unique_aspect[0].name == "seal_of_the_diamond_mind"
    assert seal.rarities == [ItemRarity.Mythic]
    assert unique_charm.unique_aspect[0].name == "bloodless_scream"
    assert unique_charm.affix_pool == []
    assert set_charm.set == ["peace_of_the_black_shroud"]
    assert set_charm.rarities == [ItemRarity.Set]
    assert [affix.name for affix in set_charm.affix_pool[0].count] == ["to_minion_skills", "cold_resistance"]


def test_add_talismans_keeps_rarity_only_seal_and_skips_unknown_unique(
    mock_ini_loader, talisman_catalog: TalismanCatalog
) -> None:
    legendary, unknown_unique = Variant(), Variant()

    add_talismans(legendary, {"seal_id": 1, "charms": [], "charm_affixes": []}, talisman_catalog, ImportOptions())
    add_talismans(unknown_unique, {"seal_id": 5, "charms": [], "charm_affixes": []}, talisman_catalog, ImportOptions())

    assert legendary.seal_filters[0].rarities == [ItemRarity.Legendary]
    assert legendary.seal_filters[0].unique_aspect == []
    assert unknown_unique.seal_filters == []


def test_add_talismans_respects_disabled_options(mock_ini_loader, talisman_catalog: TalismanCatalog) -> None:
    result = Variant()

    add_talismans(
        result,
        {"seal_id": 8, "charms": [261], "charm_affixes": []},
        talisman_catalog,
        ImportOptions(import_charms=False, import_seals=False),
    )

    assert result.seal_filters == []
    assert result.charm_filters == []
