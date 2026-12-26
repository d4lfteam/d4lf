import json
import logging
import pathlib
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, ClassVar, Self, cast

from src.game_data.item_type import ItemType
from src.settings import BASE_DIR, get_settings

if TYPE_CHECKING:
    from src.type_aliases import JsonObject, JsonValue

LOGGER = logging.getLogger(__name__)
GAME_CATALOG_LOCK = threading.RLock()


def keep_letters_and_spaces(text: str) -> str:
    return "".join(char for char in text if char.isalpha() or char.isspace()).strip().replace("  ", " ")


@dataclass(frozen=True, slots=True)
class AffixLookup:
    names: tuple[str, ...]
    labels: frozenset[str]


class AffixLabels(dict[str, str]):
    def __init__(self, labels: dict[str, str]) -> None:
        super().__init__(labels)
        self.first_key: dict[str, str] = {}
        for key, label in labels.items():
            self.first_key.setdefault(label, key)
        self.choices = tuple(self.first_key)


class GameCatalog:
    affix_dict: dict[str, str]
    charm_affix_dict: dict[str, str]
    seal_affix_dict: dict[str, str]
    _affix_lookups: dict[ItemType | None, AffixLookup]
    sigils: dict[str, dict[str, str]]
    aspect_list: list[str]
    aspect_unique_dict: JsonObject
    bad_tts_uniques: dict[str, str]
    filter_after_keyword: list[str]
    filter_words: list[str]
    item_type_aliases: dict[str, ItemType]
    _item_types_dict: dict[str, str]
    _type_names: dict[ItemType, tuple[str, ...]]
    _types_by_name: dict[str, ItemType]
    set_list: list[str]
    tribute_dict: dict[str, str]

    _instance: ClassVar[Self | None] = None

    def __new__(cls) -> Self:
        with GAME_CATALOG_LOCK:
            if cls._instance is None:
                instance = super().__new__(cls)
                instance.load_data()
                cls._instance = instance
            return cls._instance

    def load_data(self) -> None:
        language_dir = pathlib.Path(BASE_DIR / f"assets/lang/{get_settings().general.language}")
        self.affix_dict = AffixLabels(cast("dict[str, str]", self._load_json(language_dir / "affixes.json")))
        self.seal_affix_dict = AffixLabels(cast("dict[str, str]", self._load_json(language_dir / "seals_affixes.json")))
        self.charm_affix_dict = AffixLabels(
            cast("dict[str, str]", self._load_json(language_dir / "charms_affixes.json"))
        )

        self._affix_lookups = self._build_affix_lookups()

        self.aspect_list = cast("list[str]", self._load_json(language_dir / "aspects.json"))
        self.find_aspect = lru_cache(maxsize=512)(self._find_aspect)
        corrections = cast("JsonObject", self._load_json(language_dir / "corrections.json"))
        self.filter_after_keyword = cast("list[str]", corrections["filter_after_keyword"])
        self.filter_words = cast("list[str]", corrections["filter_words"])
        self.bad_tts_uniques = cast("dict[str, str]", corrections["bad_tts_uniques"])
        self.item_type_aliases = {
            alias: ItemType[name] for alias, name in cast("dict[str, str]", corrections["item_type_aliases"]).items()
        }

        self.item_types_dict = cast("dict[str, str]", self._load_json(language_dir / "item_types.json"))
        for item in self.item_types_dict:
            if item not in ItemType.__members__:
                LOGGER.warning("%s type not in item_type.py", item)

        self.sigils = cast("dict[str, dict[str, str]]", self._load_json(language_dir / "sigils.json"))
        self.tribute_dict = cast("dict[str, str]", self._load_json(language_dir / "tributes.json"))
        self.aspect_unique_dict = cast("JsonObject", self._load_json(language_dir / "uniques.json"))
        self.set_list = cast("list[str]", self._load_json(language_dir / "sets.json"))

    def _find_aspect(self, name: str) -> str | None:
        return next((aspect for aspect in self.aspect_list if aspect in name), None)

    def _build_affix_lookups(self) -> dict[ItemType | None, AffixLookup]:
        labels = {
            label: keep_letters_and_spaces(label).casefold()
            for source in (self.affix_dict, self.seal_affix_dict, self.charm_affix_dict)
            for label in source.values()
        }

        def lookup(affixes: dict[str, str]) -> AffixLookup:
            return AffixLookup(tuple(affixes), frozenset(labels[label] for label in affixes.values()))

        return {
            None: lookup(self.affix_dict),
            ItemType.HoradricSeal: lookup(self.affix_dict | self.seal_affix_dict),
            ItemType.Charm: lookup(self.affix_dict | self.charm_affix_dict),
        }

    def affix_lookup(self, item_type: ItemType | None) -> AffixLookup:
        return self._affix_lookups.get(item_type, self._affix_lookups[None])

    @property
    def item_types_dict(self) -> dict[str, str]:
        return self._item_types_dict

    @item_types_dict.setter
    def item_types_dict(self, labels: dict[str, str]) -> None:
        self._item_types_dict = labels
        self._types_by_name = {}
        self._type_names = {}
        # Canonical names take precedence over translated labels and aliases.
        for item_type in ItemType:
            names = (item_type.name.casefold(), item_type.value.casefold())
            for name in names:
                self._types_by_name.setdefault(name, item_type)
            label = self.item_type_label(item_type).strip().casefold()
            self._type_names[item_type] = tuple(dict.fromkeys((*names, label)))
        for item_type in ItemType:
            self._types_by_name.setdefault(self.item_type_label(item_type).strip().casefold(), item_type)

    def item_type_label(self, item_type: ItemType) -> str:
        return self.item_types_dict.get(item_type.name, item_type.value)

    def item_type_names(self, item_type: ItemType) -> tuple[str, ...]:
        return self._type_names[item_type]

    def item_type_from_text(self, value: str) -> ItemType | None:
        normalized = value.strip().casefold()
        if not normalized:
            return None
        return self._types_by_name.get(normalized) or self.item_type_aliases.get(normalized)

    @staticmethod
    def _load_json(path: pathlib.Path) -> JsonValue:
        with path.open(encoding="utf-8") as file:
            return cast("JsonValue", json.load(file))
