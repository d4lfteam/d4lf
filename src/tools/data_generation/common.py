import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.type_aliases import JsonValue

OUTPUT_DIR = Path(__file__).parents[3] / "assets/lang/enUS"
CUSTOM_DATA = Path(__file__).parents[1] / "data/custom_enUS.json"
STRING_LISTS = "json/enUS_Text/meta/StringList"

type Catalog = list[str] | dict[str, Catalog] | str | int

PLACEHOLDER_NAME_PARTS = (
    "(ph)",
    "[ph]",
    "[wip]",
    "(ptr)",
    "(debug)",
    "[_ph_]",
    "[ph_",
    "bucranis_",
    "boost_",
    "_test_",
    "(not_used",
    "(dns)",
    "(crucible)",
    "(redesign)",
)


def remove_apostrophes(text: str) -> str:
    return text.replace("'", "").replace("’", "").replace("â€™", "")  # ruff:ignore[RUF001]


def remove_content_in_braces(text: str) -> str:
    text = re.sub(r"\{.*?\}|\[.*?\]", "", text)
    text = re.sub(r"\([^()]*#%[^()]*\)", "", text)
    text = re.sub(r"#%.*?#%", "", text)
    text = re.sub(r"\|.*?:", "|:", text)
    text = text.replace("|", "").replace(";", "")
    text = re.sub(r"(\d)[, ]+(\d)", r"\1\2", text)
    text = re.sub(r"(\+)?\d+(\.\d+)?%?", "", text)
    text = re.sub(r"[\[\]+\-:%\'\#]", "", text)
    return " ".join(text.split())


def is_placeholder_or_test_name(name: str) -> bool:
    return name.startswith("ph_") or any(part in name for part in PLACEHOLDER_NAME_PARTS)


def masculine_singular_name(text: str) -> str:
    start = text.find("[ms]")
    end = text.find("[fs]")
    if start != -1 and end != -1:
        text = text[start + 4 : end]
    return re.sub(r"^\[(?:ms|ns|fs|p)\]", "", text).replace("{d}", "")


def clean_item_name(name: str) -> str:
    name = remove_apostrophes(name.strip().replace(" ", "_").replace("\xa0", "_").lower())
    return masculine_singular_name(name.replace(",", ""))


def load_json_file(json_file: Path) -> JsonValue:
    return cast("JsonValue", json.loads(json_file.read_text(encoding="utf-8")))


def string_list_map(string_list_file: Path) -> dict[str, str]:
    data = cast("dict[str, list[dict[str, str]]]", load_json_file(string_list_file))
    return {entry["szLabel"]: entry["szText"] for entry in data["arStrings"]}


def item_name(d4data_dir: Path, string_list_id: str) -> str | None:
    string_list_file = d4data_dir / STRING_LISTS / f"{string_list_id}.stl.json"
    if not string_list_file.exists():
        print(f"WARNING: Could not find file named {string_list_file} in d4data.")
        return None
    name = string_list_map(string_list_file).get("Name")
    return None if name is None else clean_item_name(name)


def _merge(data: Catalog, custom: Catalog, name: str) -> None:
    if isinstance(data, list) and isinstance(custom, list):
        for entry in custom:
            if entry in data:
                print(f"{name}: '{entry}' already exists. Can be deleted from custom json")
            else:
                data.append(entry)
    elif isinstance(data, dict) and isinstance(custom, dict):
        for key, value in custom.items():
            if isinstance(value, dict) and key in data:
                _merge(data[key], value, f"{name}.{key}")
                continue
            if key in data:
                same = data[key] == value
                note = ". Can be deleted from custom json" if same else " but with different value"
                print(f"{name}: '{key}' already exists{note}")
            data[key] = value


def write_catalog(name: str, data: list[str] | Mapping[str, JsonValue]) -> None:
    custom = cast("dict[str, Catalog]", load_json_file(CUSTOM_DATA))
    if name in custom:
        _merge(cast("Catalog", data), custom[name], name)
    if isinstance(data, list):
        data.sort()
    with (OUTPUT_DIR / f"{name}.json").open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False, sort_keys=True)
        file.write("\n")
