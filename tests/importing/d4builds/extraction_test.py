import pytest

from src.game_data import ItemType
from src.importing.d4builds import extraction
from src.importing.d4builds.constants import (
    ACTIVE_CHARM_CSS,
    PAPERDOLL_GEAR_ICON_CSS,
    PAPERDOLL_ITEM_SLOT_CSS,
    PAPERDOLL_WEAPON_ITEM_CSS,
)


def test_create_seal_filter_from_tooltip_html_matches_tooltip_values() -> None:
    tooltip_html = """
        <div class="seal__tooltip">
            <h2 class="seal__tooltip__name">Seal</h2>
            <ul class="seal__tooltip__values">
                <li class="seal__tooltip__value seal__tooltip__value--base">
                    <span class="seal__tooltip__value__text">Critical Strike Damage</span>
                </li>
                <li class="seal__tooltip__value">
                    <span class="seal__tooltip__value__text">Attack Speed</span>
                </li>
                <li class="seal__tooltip__value">
                    <span class="seal__tooltip__value__text">+1 Unique Charm Slot</span>
                </li>
            </ul>
        </div>
    """

    seal_filter = extraction._create_seal_filter_from_tooltip_html(tooltip_html, require_gas=False)

    assert seal_filter is not None
    assert [affix.name for affix in seal_filter.affix_pool[0].count] == [
        "critical_strike_damage",
        "attack_speed",
        "charm_slot",
    ]


@pytest.mark.parametrize(
    ("name_class", "values", "set_html", "affixes", "sets", "uniques"),
    [
        (
            "charm__tooltip__name",
            ["Maximum Resource", "+1 to All Skills", "+1 to Aura Skills"],
            '<div class="charm__tooltip__set__name">Berserker\'s Crucible</div>',
            ["maximum_resource", "to_all_skills", "to_aura_skills"],
            ["berserkers_crucible"],
            [],
        ),
        ("charm__tooltip__name", ["Maximum Resource"], "", ["maximum_resource"], [], []),
        ("charm__tooltip__name charm__tooltip__name--unique", [], "", [], [], ["fractured_winterglass"]),
    ],
)
def test_create_charm_filter_from_tooltip_html(
    name_class: str, values: list[str], set_html: str, affixes: list[str], sets: list[str], uniques: list[str]
) -> None:
    value_html = "".join(f'<li class="charm__tooltip__value">{value}</li>' for value in values)
    charm_filter = extraction._create_charm_filter_from_tooltip_html(
        f"""
        <div class="charm__tooltip">
            <h2 class="{name_class}">Fractured Winterglass</h2>
            <ul class="charm__tooltip__values">{value_html}</ul>
            <div class="charm__tooltip__set">{set_html}</div>
        </div>
        """,
        require_gas=False,
    )

    assert charm_filter is not None
    assert [affix.name for pool in charm_filter.affix_pool for affix in pool.count] == affixes
    assert charm_filter.set == sets
    assert [unique.name for unique in charm_filter.unique_aspect] == uniques


def test_tooltip_that_never_appeared_creates_no_filter() -> None:
    assert extraction._create_seal_filter_from_tooltip_html("", require_gas=False) is None
    assert extraction._create_charm_filter_from_tooltip_html("", require_gas=False) is None


def test_extract_seal_charm_filters_matches_seal_affixes_against_first_charm_set(mocker, caplog) -> None:
    charm_html = '<div><p class="charm__tooltip__set__name">{}</p></div>'
    tooltips = [
        charm_html.format("Arms of Arreat"),
        "",
        charm_html.format("Berserker's Crucible"),
        '<div><p class="seal__tooltip__value__text">Maximum Resolve</p></div>',
        "",
    ]
    mocker.patch.object(extraction, "hover_and_get_tooltip_html", side_effect=tooltips)
    driver = mocker.Mock()
    driver.find_elements.side_effect = lambda _by, css: [mocker.Mock()] * (3 if css == ACTIVE_CHARM_CSS else 2)

    charms, seals = extraction._extract_seal_charm_filters(driver, require_gas=False)

    assert [charm.set for charm in charms] == [["arms_of_arreat"], ["berserkers_crucible"]]
    assert [seal.affix_pool[0].count[0].name for seal in seals] == ["arms_of_arreat_maximum_resolve"]
    assert "Found multiple charm sets in D4Builds build (arms_of_arreat, berserkers_crucible)" in caplog.text


@pytest.mark.parametrize(
    ("tooltip_html", "expected"),
    [
        ('<div class="unique__tooltip__slot unique__tooltip__slot--mythic">Mythic Unique Bow</div>', ItemType.Bow),
        ('<div class="unique__tooltip__slot">Unique 1h Dagger</div>', ItemType.Dagger),
        ('<div class="codex__tooltip__name">Aspect of Imitated Imbuement</div>', None),
        ("", None),
    ],
)
def test_get_weapon_type_from_paperdoll_tooltip(mocker, tooltip_html: str, expected: ItemType | None) -> None:
    html = tooltip_html and f"<div>{tooltip_html}</div>"
    hover = mocker.patch.object(extraction, "hover_and_get_tooltip_html", return_value=html)
    icon = mocker.Mock()

    assert extraction._get_weapon_type_from_paperdoll_tooltip(driver=mocker.Mock(), icon=icon) == expected
    assert hover.call_args.kwargs["element"] is icon


def test_get_weapon_paperdoll_icons_maps_slot_to_icon_without_hovering(mocker) -> None:
    icons = {slot: mocker.Mock() for slot in ("Ranged Weapon", "Dual-Wield Weapon 1", "2H Weapon")}

    def item(slot: str):
        found = {PAPERDOLL_ITEM_SLOT_CSS: [mocker.Mock(text=slot)], PAPERDOLL_GEAR_ICON_CSS: [icons[slot]]}
        return mocker.Mock(find_elements=lambda _by, css: found[css])

    driver = mocker.Mock()
    driver.find_elements.side_effect = lambda _by, css: {PAPERDOLL_WEAPON_ITEM_CSS: [item(slot) for slot in icons]}[css]
    hover = mocker.patch.object(extraction, "hover_and_get_tooltip_html")

    assert extraction._get_weapon_paperdoll_icons(driver) == {
        "Ranged Weapon": icons["Ranged Weapon"],
        "Dual-Wield Weapon 1": icons["Dual-Wield Weapon 1"],
        "Weapon": icons["2H Weapon"],
    }
    hover.assert_not_called()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Max Life", "maximum life"),
        ("Total Armor", "armor"),
        ("+2 Ranks to Bash", "+2 to bash"),
        ("+2 Ranks of Bash", "+2 to bash"),
        ("+2 Ranks Bash", "+2 to bash"),
        ("+1 Unique Charm Slot", "charm slot"),
        ("Strength", "strength"),
    ],
)
def test_corrections_map_site_wording_to_game_wording(text: str, expected: str) -> None:
    assert extraction._corrections(text) == expected
