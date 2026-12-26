import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Protocol, runtime_checkable

from src.profiles import ParagonPayloadModel, ProfileModel, normalize_profile_file_name


class ImportSourceError(Exception):
    pass


class FilenamePart(StrEnum):
    SOURCE = "source"
    SEASON = "season"
    CLASS = "class"
    BUILD_TITLE = "build_title"
    VARIANT = "variant"


DEFAULT_FILENAME_PARTS = tuple(FilenamePart)


@dataclass(frozen=True, slots=True)
class ImportOptions:
    import_aspect_upgrades: bool = True
    import_charms: bool = True
    import_seals: bool = True
    add_to_profiles: bool = False
    import_greater_affixes: bool = False
    require_greater_affixes: bool = False
    export_paragon: bool = False
    multi_build: bool = False
    custom_file_name: str | None = None
    filename_parts: tuple[FilenamePart, ...] = DEFAULT_FILENAME_PARTS

    def __post_init__(self) -> None:
        if self.custom_file_name is not None:
            object.__setattr__(self, "custom_file_name", self.custom_file_name.split(".", 1)[0].strip() or None)


@dataclass(frozen=True, slots=True)
class VariantSelection:
    ids: tuple[str, ...]

    def __contains__(self, value: str) -> bool:
        return value in self.ids

    def __bool__(self) -> bool:
        return bool(self.ids)


@dataclass(frozen=True, slots=True)
class ImportRequest:
    url: str
    options: ImportOptions = field(default_factory=ImportOptions)
    variant_selection: VariantSelection | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "url", self.url.strip().replace("\n", ""))

    def with_variant_selection(self, ids: tuple[str, ...]) -> ImportRequest:
        return replace(self, variant_selection=VariantSelection(ids))


@dataclass(frozen=True, slots=True)
class ImportResult:
    source_name: str
    selected_variant: str
    profile: ProfileModel
    saved_file_names: tuple[str, ...] = ()

    @property
    def saved_file_name(self) -> str | None:
        return self.saved_file_names[0] if self.saved_file_names else None

    @property
    def paragon(self) -> ParagonPayloadModel | None:
        return self.profile.paragon


@dataclass(frozen=True, slots=True)
class VariantMetadata:
    id: str
    name: str


class ImportSource(Protocol):
    @property
    def name(self) -> str: ...

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]: ...

    def import_build(self, request: ImportRequest) -> ImportResult: ...


@runtime_checkable
class ClosableImportSource(Protocol):
    def close(self) -> None: ...


class ImportSession:
    # Reuse one adapter across variant discovery and import so they share the same source state.

    __slots__ = ("_closed", "_source")

    def __init__(self, source: ImportSource) -> None:
        self._source = source
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    def fetch_variants(self, request: ImportRequest) -> list[VariantMetadata]:
        return self._source.fetch_variants(request)

    def import_build(self, request: ImportRequest) -> ImportResult:
        return self._source.import_build(request)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if isinstance(self._source, ClosableImportSource):
            self._source.close()


def assemble_profile_file_name(
    *,
    source_name: str,
    class_name: str = "",
    season_number: str = "",
    build_header: str = "",
    variant_name: str = "",
    filename_parts: tuple[FilenamePart, ...] = DEFAULT_FILENAME_PARTS,
) -> str:
    source = _normalize_name_part(source_name) or "imported"
    season = re.search(r"\d+", season_number)
    parts = {
        FilenamePart.SOURCE: source,
        FilenamePart.SEASON: f"s{season[0]}" if season else "",
        FilenamePart.CLASS: _normalize_name_part(class_name) or "unknown",
        FilenamePart.BUILD_TITLE: _clean_build_header(source, build_header, season_number),
        FilenamePart.VARIANT: _normalize_name_part(variant_name),
    }
    name = "_".join(value for part, value in parts.items() if value and part in filename_parts)
    return normalize_profile_file_name(name) or "imported"


_SOURCE_TITLE_SUFFIXES = {
    "d4builds": ("D4Builds", "D4 Builds"),
    "d4guides": ("D4Guides", "D4 Guides"),
    "infinitybuilds": ("InfinityBuilds", "Infinity Builds"),
    "maxroll": ("Maxroll",),
    "mobalytics": ("Mobalytics",),
}


def _clean_build_header(source_name: str, build_header: str, season_number: str) -> str:
    clean = _normalize_name_part(build_header)
    if not clean:
        return ""
    for label in _SOURCE_TITLE_SUFFIXES.get(source_name, (source_name.title(),)):
        for separator in (" - ", " | ", " · "):
            if clean.endswith(f"{separator}{label.casefold()}"):
                clean = clean.removesuffix(f"{separator}{label.casefold()}")
                break
    if re.search(r"\d+", season_number):
        clean = re.sub(r"^\s*(?:S\d+|Season\s+\d+)\b", "", clean, count=1, flags=re.IGNORECASE)
        clean = re.sub(r"\(\s*(?:S\d+|Season\s+\d+)\s*\)", "", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\b(?:S\d+|Season\s+\d+)\b", "", clean, flags=re.IGNORECASE)
    return _normalize_name_part(clean)


def _normalize_name_part(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()
