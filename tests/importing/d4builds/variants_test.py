import pytest
from lxml.html import fromstring

from src.game_data import WEAPON_TYPES, ItemType
from src.importing import ImportOptions, ImportRequest
from src.importing.d4builds import variants
from src.importing.d4builds.metadata import BuildPage, D4BuildsError


def _stat(text: str, *, filled: bool = True, icon: str = "", greater: bool = False) -> str:
    greater_html = '<b class="greater__affix__button--filled"></b>' if greater else ""
    return f"""
        <div>{greater_html}<div><div class="{"filled" if filled else "empty"}"><div>
            <div class="dropdown__button__wrapper"><img src="{icon}"><span></span><span>{text}</span></div>
        </div></div></div></div>
    """


def _item(slot: str, *stats: str) -> str:
    return f'<div><div class="builder__stats__slot"><img class="builder__stats__slot__icon">{slot}</div>{"".join(stats)}</div>'


def _gear(slot: str, name_html: str = "") -> str:
    return f'<div class="builder__gear__item"><p class="builder__gear__slot">{slot}</p>{name_html}</div>'


def _extract(mocker, items: list[str], gear: list[str], class_name: str = "Barbarian"):
    mocker.patch.object(variants, "extract_d4builds_paragon_steps", return_value=[])
    data = fromstring(
        f"""<html><body><div class="builder__stats__list">{"".join(items)}</div>
        <div class="builder__gear__items">{"".join(gear)}</div></body></html>"""
    )
    driver = mocker.Mock()
    driver.find_elements.return_value = []
    options = ImportOptions(import_greater_affixes=True, require_greater_affixes=True)
    page = BuildPage(data, class_name, "Bash", "12", "Pit Push")
    return variants.extract_variant(page, driver, ImportRequest("https://d4builds.gg/builds/x", options))


def test_extract_variant_maps_affixes_and_skips_unusable_stats(mocker, caplog) -> None:
    result = _extract(
        mocker,
        [
            _item(
                "Ring 1",
                _stat("Max Life", greater=True),
                _stat("Attack Speed"),
                _stat("Strength", filled=False),
                _stat("Strength", icon="tempering_02.png"),
                _stat("Strength", icon="sanctified_icon.png"),
                _stat(""),
            ),
            _item("Boots", _stat("Movement Speed")),
            _item("Gloves"),
        ],
        [
            _gear("Ring 1", '<p class="builder__gear__name">Accelerating Aspect</p>'),
            _gear("Gloves", '<p class="builder__gear__name">Unheard Of Aspect</p>'),
        ],
    )

    [ring] = result.affix_filters
    assert result.name == "Pit Push"
    assert ring.item_type == [ItemType.Ring]
    assert ring.min_power == 100
    assert ring.min_greater_affix_count == 1
    assert ring.affix_pool[0].min_count == 2
    assert [(affix.name, affix.want_greater) for affix in ring.affix_pool[0].count] == [
        ("maximum_life", True),
        ("attack_speed", False),
    ]
    assert result.aspect_upgrade_filters == ["accelerating"]
    assert "Slot Ring 1 is missing an affix" in caplog.text
    assert "Empty slots are not supported. Skipping: Boots" in caplog.text
    assert "No stats found for slot='Gloves'" in caplog.text
    assert "Legendary aspect 'unheard_of'" in caplog.text


def test_extract_variant_resolves_weapon_offhand_and_unique(mocker) -> None:
    result = _extract(
        mocker,
        [
            _item("Weapon", _stat("1h Sword"), _stat("Strength")),
            _item("Offhand", _stat("Shield"), _stat("Armor")),
            _item("Dual-Wield Weapon 1", _stat("Strength")),
        ],
        [
            _gear("2H Weapon", '<p class="builder__gear__name--unique">Grief</p>'),
            _gear("Offhand"),
            _gear("Dual-Wield Weapon 1"),
        ],
        class_name="Paladin",
    )

    sword, shield, unresolved = result.affix_filters
    assert sword.item_type == [ItemType.Sword]
    assert [unique.name for unique in sword.unique_aspect] == ["grief"]
    assert sword.affix_pool[0].min_count == 1
    assert shield.item_type == [ItemType.Shield]
    assert [affix.name for affix in shield.affix_pool[0].count] == ["armor"]
    assert unresolved.item_type == WEAPON_TYPES
    assert result.affix_filter_name_hints == [None, None, "Dual-Wield Weapon 1"]


def test_extract_variant_reports_missing_items(mocker) -> None:
    page = BuildPage(fromstring("<html><body></body></html>"), "Barbarian", "Bash", "12", "Pit Push")

    with pytest.raises(D4BuildsError, match="No items found"):
        variants.extract_variant(page, mocker.Mock(), ImportRequest("https://d4builds.gg/builds/example-build"))
