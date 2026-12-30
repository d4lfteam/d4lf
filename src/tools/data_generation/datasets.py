from time import perf_counter
from typing import TYPE_CHECKING, cast

from src.tools.data_generation.affixes import generate_affixes
from src.tools.data_generation.common import (
    STRING_LISTS,
    clean_item_name,
    is_placeholder_or_test_name,
    item_name,
    load_json_file,
    masculine_singular_name,
    remove_apostrophes,
    remove_content_in_braces,
    string_list_map,
    write_catalog,
)
from src.tools.data_generation.constants import GEAR_TYPES, SIGIL_RARITY_COLOR_TAGS

if TYPE_CHECKING:
    from pathlib import Path

    from src.type_aliases import JsonValue

MAGIC_TYPE_MYTHIC = 4
IGNORED_UNIQUES = {"halo", "pact_amulet", "wilted_potential", "mythic_unique_horadric_seal"}
TALISMAN_TYPES = {"HoradricSeal", "Charm", "Seal"}


def main(d4data_dir: Path) -> None:
    for name, generate in (
        ("aspects", generate_aspects),
        ("uniques", generate_uniques),
        ("sets", generate_sets),
        ("sigils", generate_sigils),
        ("tributes", generate_tributes),
        ("item_types", generate_item_types),
        ("affixes", generate_affixes),
    ):
        print(f"START {name}")
        started = perf_counter()
        count = generate(d4data_dir)
        print(f"FINISH {name}: {count} files, elapsed={perf_counter() - started:.3f}s")


def _files(d4data_dir: Path, pattern: str) -> list[Path]:
    return sorted(d4data_dir.glob(pattern, case_sensitive=False))


def generate_tributes(d4data_dir: Path) -> int:
    tributes = {}
    json_files = _files(d4data_dir, f"{STRING_LISTS}/Item_*_TributeKeySigil_*.stl.json")
    for json_file in json_files:
        name = remove_apostrophes(string_list_map(json_file)["Name"].lower().strip())
        tributes[name.replace(" ", "_").replace("(", "").replace(")", "")] = name
    write_catalog("tributes", tributes)
    return len(json_files)


def generate_item_types(d4data_dir: Path) -> int:
    item_types = {"Material": "custom type material", "Sigil": "custom type sigil", "Incense": "custom type incense"}
    json_files = _files(d4data_dir, f"{STRING_LISTS}/ItemType_*.stl.json")
    for json_file in json_files:
        item_type = json_file.name.split(".")[0].split("_")[1]
        if item_type in {*GEAR_TYPES, "Elixir", "TemperManual", "Tome"}:
            name = masculine_singular_name(string_list_map(json_file)["Name"]).lower().strip()
            item_types[item_type] = {"Axe": "axe", "Sword": "sword"}.get(item_type, name)
    write_catalog("item_types", item_types)
    return len(json_files)


def generate_aspects(d4data_dir: Path) -> int:
    aspects = []
    aspect_files = _files(d4data_dir, "json/base/meta/Aspect/*.json")
    for aspect_file in aspect_files:
        if aspect_file.name.endswith("Axe Bad Data.asp.json"):
            continue
        affix_name = cast("dict[str, dict[str, str]]", load_json_file(aspect_file))["snoAffix"]["name"]
        name = item_name(d4data_dir, f"Affix_{affix_name}")
        if name is not None and not is_placeholder_or_test_name(name):
            aspects.append(name)
    write_catalog("aspects", aspects)
    return len(aspect_files)


def generate_sigils(d4data_dir: Path) -> int:
    dungeons = {}
    world_files = _files(d4data_dir, "json/base/meta/World/DGN_*.wrl.json")
    for json_file in world_files:
        name = item_name(d4data_dir, f"World_{json_file.name.removesuffix('.wrl.json')}")
        if name is not None:
            dungeons[name] = name.replace("_", " ")

    affixes: dict[str, dict[str, str]] = {"minor": {}, "major": {}, "positive": {}}
    rarities = {}
    affix_files = _files(d4data_dir, "json/base/meta/DungeonAffix/*.dax.json")
    for json_file in affix_files:
        affix_id = json_file.name.removesuffix(".dax.json")
        affix_type = affix_id.split("_", maxsplit=1)[0].lower().strip()
        if affix_type not in affixes:
            continue
        string_list_file = d4data_dir / STRING_LISTS / f"DungeonAffix_{affix_id}.stl.json"
        if not string_list_file.exists():
            print(f"WARNING: Could not find file named {string_list_file} in d4data.")
            continue
        strings = string_list_map(string_list_file)
        raw_name = strings.get("AffixName", "")
        name = clean_item_name(remove_content_in_braces(raw_name).replace("(", "").replace(")", ""))
        desc = remove_content_in_braces(remove_apostrophes(strings.get("AffixDesc", "").lower().strip()))
        affixes[affix_type][name] = f"{name.replace('_', ' ')} {desc}"
        for color_tag, rarity in SIGIL_RARITY_COLOR_TAGS.items():
            if f"{{{color_tag}}}" in raw_name:
                rarities[name] = rarity
                break

    write_catalog("sigils", {"dungeons": dungeons, **affixes, "rarities": rarities})
    return len(world_files) + len(affix_files)


def _is_unique(item_file: Path, item_data: dict[str, JsonValue]) -> bool:
    name = item_file.name.casefold()
    return "nique" in name or name.startswith("runeword_") or item_data["eMagicType"] == MAGIC_TYPE_MYTHIC


def generate_uniques(d4data_dir: Path) -> int:
    uniques: dict[str, dict[str, int]] = {}
    unique_count = 0
    for item_file in _files(d4data_dir, "json/base/meta/Item/*.itm.json"):
        item_data = cast("dict[str, JsonValue]", load_json_file(item_file))
        if not _is_unique(item_file, item_data):
            continue
        unique_count += 1
        item_type = cast("dict[str, str]", item_data["snoItemType"])["name"]
        if item_file.name.startswith("S10_") or (
            item_type not in TALISMAN_TYPES and not bool(item_data["arForcedAffixes"])
        ):
            continue
        if item_type.split("_")[0] not in GEAR_TYPES and item_type not in {"FocusBookOffHand", *TALISMAN_TYPES}:
            continue
        name = item_name(d4data_dir, f"Item_{item_file.name.split('.')[0]}")
        if name is None or name in IGNORED_UNIQUES or is_placeholder_or_test_name(name):
            continue
        inherents = 0
        for inherent in cast("list[dict[str, str]]", item_data["arInherentAffixes"]):
            if inherent["name"].startswith("UNIQUE_INHERENT_Evade_MovementSpeed_"):
                inherents += 1
                continue
            affix = load_json_file(d4data_dir / f"json/{inherent['__targetFileName__']}.json")
            inherents += len(cast("dict[str, list[JsonValue]]", affix)["ptItemAffixAttributes"])
        # A charm can share its name with an item that has inherent affixes.
        previous = uniques.get(name, {"num_inherents": 0})
        uniques[name] = {"num_inherents": max(inherents, previous["num_inherents"])}
    write_catalog("uniques", uniques)
    return unique_count


def generate_sets(d4data_dir: Path) -> int:
    sets = set()
    charm_files = _files(d4data_dir, "json/base/meta/Item/Talisman_Charm*.itm.json")
    for charm_file in charm_files:
        charm = cast("dict[str, dict[str, str] | None]", load_json_file(charm_file))
        item_type, bonus = charm["snoItemType"], charm["snoSetItemBonus"]
        if item_type is None or item_type["name"] != "Charm" or bonus is None:
            continue
        name = item_name(d4data_dir, f"SetItemBonus_{bonus['name']}")
        if name is not None and not is_placeholder_or_test_name(name):
            sets.add(name)
    write_catalog("sets", list(sets))
    return len(charm_files)
