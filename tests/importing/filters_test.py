import pytest

from src.game_data import WEAPON_TYPES, GameCatalog, ItemRarity, ItemType
from src.importing.filters import (
    affix_dict_for_item_type,
    aspect_upgrade_name,
    create_item_affix_pool,
    is_unique_like_rarity,
    match_affix_name,
    named_filters,
    update_mingreateraffixcount,
    weapon_slot_name_hint,
)
from src.item import Affix, AffixType
from src.item.filter.matching import match_affixes_count
from src.profiles import CharmFilterModel, ItemFilterModel


def test_affix_dict_for_item_type_uses_context_specific_dict() -> None:
    assert affix_dict_for_item_type(ItemType.Charm) is GameCatalog().charm_affix_dict
    assert affix_dict_for_item_type(ItemType.HoradricSeal) is GameCatalog().seal_affix_dict
    assert affix_dict_for_item_type(ItemType.Ring) is GameCatalog().affix_dict
    assert affix_dict_for_item_type(None) is GameCatalog().affix_dict


@pytest.mark.parametrize(
    ("rarity", "expected"),
    [
        (ItemRarity.Unique, True),
        (ItemRarity.Mythic, True),
        ("unique", True),
        ("mythic", True),
        (ItemRarity.Legendary, False),
        ("legendary", False),
        (None, False),
    ],
)
def test_is_unique_like_rarity_handles_enum_and_string_values(rarity: ItemRarity | str | None, expected: bool) -> None:
    assert is_unique_like_rarity(rarity) is expected


def test_create_item_affix_pool_caps_min_count_at_affix_count_and_sets_greater_flags() -> None:
    affixes = [Affix(name="armor", type=AffixType.greater), Affix(name="maximum_life")]

    unique_like_pool = create_item_affix_pool(affixes=affixes, unique_like=True)
    non_unique_pool = create_item_affix_pool(affixes=affixes, unique_like=False)

    assert unique_like_pool[0].min_count == 1
    assert non_unique_pool[0].min_count == 2
    assert [affix.name for affix in unique_like_pool[0].count] == ["armor", "maximum_life"]
    assert unique_like_pool[0].count[0].want_greater is True
    assert unique_like_pool[0].count[1].want_greater is False


def test_named_filters_counts_duplicates_and_sorts_names() -> None:
    ring = ItemFilterModel(item_type=[ItemType.Ring])
    amulet = ItemFilterModel(item_type=[ItemType.Amulet])

    assert named_filters([ring, amulet, ring.model_copy()]) == [{"Amulet": amulet}, {"Ring(x2)": ring}]


def test_named_filters_keep_quantities_after_suffixes() -> None:
    first = CharmFilterModel(set=["tal_rashas_threefold_way"])
    second = CharmFilterModel(set=["applied_alchemy"])

    assert named_filters([first, second]) == [{"Charm": first}, {"Charm2": second}]
    assert named_filters([first, first, second, second]) == [{"Charm(x2)": first}, {"Charm2(x2)": second}]


@pytest.mark.parametrize(("hints", "expected"), [(["Dual-Wield Weapon 1"], "Dual-Wield Weapon 1"), ([], "Axe")])
def test_named_filters_names_unresolved_weapon_by_slot_hint(hints: list[str], expected: str) -> None:
    weapon = ItemFilterModel(item_type=WEAPON_TYPES)

    assert named_filters([weapon], [weapon_slot_name_hint(weapon, hint) for hint in hints]) == [{expected: weapon}]


@pytest.mark.parametrize(
    ("text", "item_type", "set_name", "expected"),
    [
        ("maximum resolve", ItemType.HoradricSeal, "arms_of_arreat", "arms_of_arreat_maximum_resolve"),
        ("cooldown reduction", ItemType.HoradricSeal, "arms_of_arreat", "cooldown_reduction"),
        ("maximum resolve", ItemType.HoradricSeal, "unknown_set", "maximum_resource"),
        ("cooldown reduction", ItemType.Ring, "arms_of_arreat", "cooldown_reduction"),
    ],
)
def test_match_affix_name_prefers_guessed_set_for_seals(
    text: str, item_type: ItemType, set_name: str, expected: str
) -> None:
    assert match_affix_name(text, item_type, set_name) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Edgemaster's Aspect", "edgemasters"),
        ("Aspect of Channeling", "of_channeling"),
        ("Crushing Aspect", "crushing"),
    ],
)
def test_aspect_upgrade_name_strips_the_word_aspect(name: str, expected: str) -> None:
    assert aspect_upgrade_name(name) == expected


GLOVES = [
    Affix(name=name, type=AffixType.greater)
    for name in ("critical_strike_chance", "strength", "to_whirlwind", "maximum_life", "attack_speed")
]


@pytest.mark.parametrize(("wanted", "required"), [(3, 3), (4, 4), (5, 4)])
def test_required_greater_affixes_stay_within_what_an_item_can_drop_with(wanted: int, required: int) -> None:
    item_filter = ItemFilterModel(affix_pool=create_item_affix_pool(GLOVES[:wanted], unique_like=True))

    update_mingreateraffixcount(item_filter, require_gas=True)

    assert item_filter.min_greater_affix_count == required
    assert sum(affix.want_greater for affix in item_filter.affix_pool[0].count) == wanted
    dropped = [*GLOVES[:required], *(Affix(name=affix.name) for affix in GLOVES[required:])]
    assert match_affixes_count(item_filter.affix_pool, dropped, required)
    weaker = [Affix(name=GLOVES[0].name), *dropped[1:]]
    assert not match_affixes_count(item_filter.affix_pool, weaker, required)
