from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from pydantic import BaseModel, Field, TypeAdapter

from src.importing.conversion import without_nulls
from src.importing.d2core.errors import CATALOG_UNAVAILABLE, D2CoreImportError
from src.importing.web import get_with_retry
from src.item import Affix, AffixType
from src.perception import clean_str, correct_name

if TYPE_CHECKING:
    from src.importing.d2core.planner import PlannerMod
    from src.type_aliases import JsonValue

type Warn = Callable[[str, str, str], None]
type Records = dict[str, CatalogRecord]


class CatalogRecord(BaseModel):
    key: str
    name: str = ""
    description: str = Field(default="", alias="desc")
    quality: str = ""
    set_key: str = Field(default="", alias="set")
    item_type: str = Field(default="", alias="equipTypeName")


class AffixCatalog(BaseModel):
    affix: list[CatalogRecord]


class ItemSet(BaseModel):
    name: str


class TalismanCatalog(BaseModel):
    charm: list[CatalogRecord]
    seal: list[CatalogRecord]
    item_sets: dict[str, ItemSet] = Field(alias="itemSets")
    affixes: dict[str, list[CatalogRecord]]


class CatalogBoard(BaseModel):
    name: str
    data: list[str]


class CatalogGlyph(BaseModel):
    name: str


class ParagonCatalog(BaseModel):
    board: dict[str, CatalogBoard]
    glyph: dict[str, CatalogGlyph]


AFFIX_SCHEMA = TypeAdapter(AffixCatalog)
RECORDS_SCHEMA = TypeAdapter(list[CatalogRecord])
TALISMAN_SCHEMA = TypeAdapter(TalismanCatalog)


def fetch_catalog(url: str) -> JsonValue:
    return cast("JsonValue", get_with_retry(url).json())


def load_catalog[T](fetch: Callable[[str], JsonValue], version: str, kind: str, schema: TypeAdapter[T]) -> T:
    url = f"https://cloudstorage.d2core.com/data/d4/{version}/{kind}_enUS.json?env=prod&v=8"
    try:
        return schema.validate_python(without_nulls(fetch(url)))
    except (OSError, ValueError) as error:
        raise D2CoreImportError(CATALOG_UNAVAILABLE, f"Unable to fetch the d2core {kind} catalog") from error


def by_key(records: list[CatalogRecord]) -> Records:
    return {record.key: record for record in records}


def build_affixes(
    mods: list[PlannerMod],
    records: Records,
    known_affixes: dict[str, str],
    import_greater_affixes: bool,
    warn_missing: Callable[[str], None],
) -> list[Affix]:
    affixes = []
    for mod in mods:
        record = records.get(mod.name)
        name = correct_name(clean_str(record.description)) if record is not None else ""
        if name in known_affixes:
            greater = import_greater_affixes and mod.greater
            affixes.append(Affix(name=name, type=AffixType.greater if greater else AffixType.normal))
        else:
            warn_missing(mod.name or "unknown")
    return affixes
