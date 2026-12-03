from selenium.common.exceptions import TimeoutException

from src.game_data import GameCatalog, ItemRarity
from src.importing.d4guides.browser import PAGE_LOAD_TIMEOUT, _load_page, extract_talisman_snapshot, variant_url


def test_variant_url_preserves_query_and_selects_variant() -> None:
    assert variant_url("https://d4guides.gg/en/build/example?utm_source=test", "endgame") == (
        "https://d4guides.gg/en/build/example?utm_source=test&v=endgame"
    )


def test_load_page_stops_loading_after_timeout(mocker, caplog) -> None:
    driver = mocker.Mock()
    driver.get.side_effect = TimeoutException

    with caplog.at_level("WARNING"):
        _load_page(driver, "https://d4guides.gg/en/build/example")

    driver.set_page_load_timeout.assert_called_once_with(PAGE_LOAD_TIMEOUT)
    driver.execute_script.assert_called_once_with("window.stop();")
    assert "continuing with the rendered DOM" in caplog.text


def test_extract_talisman_snapshot_reads_catalog_in_browser(mock_ini_loader, mocker) -> None:
    GameCatalog()
    driver = mocker.Mock()
    tab = mocker.Mock()
    tab.is_displayed.return_value = True
    driver.find_elements.return_value = [tab]
    driver.execute_async_script.return_value = {
        "seals": [{"seal_id": 9, "name": "Ancestral Horadric Seal", "rarity": "legendary"}],
        "charms": [{"charm_id": 156, "name": "Practiced Technique", "rarity": "set", "set_id": 12}],
        "sets": [{"set_id": 12, "name": "Practiced Technique"}],
    }
    wait = mocker.patch("src.importing.d4guides.browser.WebDriverWait").return_value
    wait.until.side_effect = lambda condition: condition(driver)

    snapshot = extract_talisman_snapshot(driver, "https://d4guides.gg/en/build/example", "9", ["156"])

    driver.set_script_timeout.assert_called_once_with(20)
    assert snapshot.seals["9"].name == "Ancestral Horadric Seal"
    assert snapshot.seals["9"].rarity == ItemRarity.Legendary
    assert snapshot.charms["156"].rarity == ItemRarity.Set
    assert snapshot.charms["156"].set_name == "practiced_technique"
    driver.execute_script.assert_not_called()


def test_extract_talisman_snapshot_reads_rendered_tooltips(mock_ini_loader, mocker) -> None:
    GameCatalog()
    driver = mocker.Mock()
    tab = mocker.Mock()
    seal = mocker.Mock()
    charm = mocker.Mock()
    for element in (tab, seal, charm):
        element.is_displayed.return_value = True

    def elements(_by, selector):
        if "data-tab" in selector:
            return [tab]
        if "data-seal-id" in selector:
            return [seal]
        if "data-charm-id" in selector:
            return [charm]
        return []

    driver.find_elements.side_effect = elements
    wait = mocker.patch("src.importing.d4guides.browser.WebDriverWait").return_value
    wait.until.side_effect = lambda condition: condition(driver)
    hover = mocker.patch(
        "src.importing.d4guides.browser.hover_and_get_tooltip_html",
        side_effect=[
            "<div><div>Ancestral Horadric Seal</div><div>Legendary Seal</div><div>Maximum Life</div></div>",
            (
                "<div><div>Phoba of the Black Shroud</div><div>Set Charm</div>"
                "<div>+2 Ranks to Minion Skills</div><div>Peace of the Black Shroud</div></div>"
            ),
        ],
    )

    snapshot = extract_talisman_snapshot(driver, "https://d4guides.gg/en/build/example?v=endgame", "8", ["261"])

    driver.get.assert_called_once_with("https://d4guides.gg/en/build/example?v=endgame")
    driver.set_page_load_timeout.assert_called_once_with(PAGE_LOAD_TIMEOUT)
    driver.execute_script.assert_called_once_with(
        "arguments[0].scrollIntoView({block: 'center'});arguments[0].click();", tab
    )
    assert hover.call_count == 2
    assert snapshot.seals["8"].name == "Ancestral Horadric Seal"
    assert snapshot.seals["8"].rarity == ItemRarity.Legendary
    assert snapshot.charms["261"].rarity == ItemRarity.Set
    assert snapshot.charms["261"].set_name == "peace_of_the_black_shroud"
