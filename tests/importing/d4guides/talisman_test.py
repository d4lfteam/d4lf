from src.game_data import GameCatalog, ItemRarity
from src.importing import ImportOptions, ImportRequest
from src.importing.d4guides.browser import BrowserTalismanItem, BrowserTalismanSnapshot
from src.importing.d4guides.talisman import add_talisman
from src.importing.pipeline import Variant


def test_add_talisman_prefers_rendered_known_items(mock_ini_loader, mocker) -> None:
    GameCatalog()
    catalogs = mocker.Mock()
    request = ImportRequest(
        "https://d4guides.gg/en/build/example", options=ImportOptions(import_charms=True, import_seals=True)
    )
    result = Variant(name="Endgame")
    browser = BrowserTalismanSnapshot(
        seals={"9": BrowserTalismanItem(name="Doombringer", rarity=ItemRarity.Unique)},
        charms={
            "156": BrowserTalismanItem(
                name="Practiced Technique Charm", rarity=ItemRarity.Set, set_name="practiced_technique"
            )
        },
    )

    add_talisman(
        result,
        {"talisman_setup": {"seal_id": 9, "charms": [156, None], "charm_affixes": []}},
        catalogs,
        request,
        browser,
    )

    assert result.seal_filters[0].unique_aspect[0].name == "doombringer"
    assert result.charm_filters[0].set == ["practiced_technique"]
    catalogs.resource.assert_not_called()
