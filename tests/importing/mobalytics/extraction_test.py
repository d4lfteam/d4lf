import logging

import pytest
from lxml.html import fromstring
from selenium.common.exceptions import NoSuchElementException

from src.game_data import ItemType
from src.importing.mobalytics import extraction
from src.item import AffixType


def test_log_mobalytics_page_diagnostics_reports_loaded_page_shape(mocker, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="src.importing.mobalytics")
    driver = mocker.Mock(current_url="https://mobalytics.gg/blocked", title="Access denied")

    extraction._log_mobalytics_page_diagnostics(
        driver, fromstring("<html><script>self.__next_f.push([])</script>captcha</html>")
    )

    assert "current_url='https://mobalytics.gg/blocked'" in caplog.text
    assert "title='Access denied'" in caplog.text
    assert "script_count=1" in caplog.text
    assert "self.__next_f, captcha" in caplog.text


def test_convert_raw_to_affixes_matches_seal_affixes_against_guessed_set() -> None:
    affixes = extraction._convert_raw_to_affixes(
        [{"id": "maximum-resolve"}], item_type=ItemType.HoradricSeal, guessed_set_name="arms_of_arreat"
    )

    assert [affix.name for affix in affixes] == ["arms_of_arreat_maximum_resolve"]


@pytest.mark.parametrize(("import_greater", "expected"), [(True, AffixType.greater), (False, AffixType.normal)])
def test_convert_raw_to_affixes_imports_greater_affixes_on_request(import_greater: bool, expected: AffixType) -> None:
    [affix] = extraction._convert_raw_to_affixes([{"id": "max-life", "isGreater": True}], import_greater)

    assert affix.name == "maximum_life"
    assert affix.type == expected


@pytest.mark.parametrize(
    ("icon", "expected_set_name"),
    [
        ("might-of-the-den-mother.png", "might_of_the_den_mother"),
        ("bul-kathos-pride.png", "bul-kathos_pride"),
        ("unique-charm.png", None),
        ("", None),
    ],
)
def test_extract_mobalytics_charm_set_name_from_icon_url(icon: str, expected_set_name: str | None) -> None:
    item = {"gameEntity": {"iconUrl": f"https://cdn.mobalytics.gg/assets/diablo-4/images/charms/{icon}"}}

    assert extraction._extract_mobalytics_charm_set_name(item) == expected_set_name


@pytest.mark.parametrize(
    ("tooltip_html", "expected"),
    [
        ("<div><p>Sundered Night</p><p>Mythic Unique 2h Axe</p><p>description</p></div>", ItemType.Axe2H),
        ("<div><p>Aspect of Glynn's Anvil</p><p>Legendary Aspect</p><p>description</p></div>", None),
        ("", None),
    ],
)
def test_get_weapon_type_from_slot_tooltip(mocker, tooltip_html: str, expected: ItemType | None) -> None:
    driver = mocker.Mock()
    hover = mocker.patch.object(extraction, "hover_and_get_tooltip_html", return_value=tooltip_html)

    assert extraction._get_weapon_type_from_slot_tooltip(driver, "dual-wield-weapon-1") == expected
    assert "@title='Dual wield weapon 1'" in driver.find_element.call_args.args[1]
    assert hover.call_args.kwargs["element"] is driver.find_element.return_value


def test_get_weapon_type_from_slot_tooltip_returns_none_when_slot_missing(mocker) -> None:
    driver = mocker.Mock()
    driver.find_element.side_effect = NoSuchElementException
    hover = mocker.patch.object(extraction, "hover_and_get_tooltip_html")

    assert extraction._get_weapon_type_from_slot_tooltip(driver, "weapon") is None
    hover.assert_not_called()
