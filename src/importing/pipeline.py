import dataclasses
import logging
from typing import TYPE_CHECKING

from src.importing import ImportRequest, ImportResult, ImportSourceError, assemble_profile_file_name
from src.importing.filters import named_filters
from src.importing.paragon import build_paragon_profile_payload
from src.importing.profiles import add_to_profiles
from src.profiles import (
    CharmFilterModel,
    ItemFilterModel,
    ProfileDocumentError,
    ProfileDocumentStore,
    ProfileModel,
    SealFilterModel,
)

if TYPE_CHECKING:
    from src.type_aliases import JsonObject

LOGGER = logging.getLogger(__name__)


class InvalidImportError(ImportSourceError):
    pass


@dataclasses.dataclass(slots=True)
class Variant:
    name: str = ""
    affix_filters: list[ItemFilterModel] = dataclasses.field(default_factory=list)
    affix_filter_name_hints: list[str | None] = dataclasses.field(default_factory=list)
    charm_filters: list[CharmFilterModel] = dataclasses.field(default_factory=list)
    seal_filters: list[SealFilterModel] = dataclasses.field(default_factory=list)
    aspect_upgrade_filters: list[str] = dataclasses.field(default_factory=list)
    paragon_steps: list[list[JsonObject]] = dataclasses.field(default_factory=list)
    paragon_build_name: str = ""
    omitted_unknown_unique: bool = False


@dataclasses.dataclass(slots=True)
class ExtractedBuild:
    source_name: str
    class_name: str
    build_header: str
    season_number: str = ""
    variants: list[Variant] = dataclasses.field(default_factory=list)


def save_build(build: ExtractedBuild, request: ImportRequest, source_url: str) -> ImportResult:
    options = request.options
    profiles: dict[str, ProfileModel] = {}
    overwrite = not any(variant.omitted_unknown_unique for variant in build.variants)

    for index, variant in enumerate(build.variants):
        profile = ProfileModel(
            name="imported profile",
            Affixes=named_filters(variant.affix_filters, variant.affix_filter_name_hints),
            Charms=named_filters(variant.charm_filters) if options.import_charms else [],
            Seals=named_filters(variant.seal_filters) if options.import_seals else [],
        )
        if options.import_aspect_upgrades and variant.aspect_upgrade_filters:
            profile.aspect_upgrades = variant.aspect_upgrade_filters

        if options.custom_file_name is not None:
            file_name = options.custom_file_name
            if len(build.variants) > 1:
                file_name = f"{file_name}_{index + 1}"
        else:
            base_file_name = assemble_profile_file_name(
                source_name=build.source_name,
                class_name=build.class_name,
                season_number=build.season_number,
                build_header=build.build_header,
                variant_name=variant.name,
                filename_parts=options.filename_parts,
            )
            file_name = base_file_name
            suffix = 2
            while file_name in profiles:
                file_name = f"{base_file_name}_{suffix}"
                suffix += 1

        if options.export_paragon:
            if variant.paragon_steps:
                profile.paragon = build_paragon_profile_payload(
                    build_name=variant.paragon_build_name or build.build_header or build.class_name,
                    source_url=request.url,
                    paragon_boards_list=variant.paragon_steps,
                )
            else:
                LOGGER.warning(
                    "Paragon export enabled, but no paragon data was found for %s variant %r.",
                    build.source_name,
                    variant.name or build.build_header or build.class_name,
                )

        profiles[file_name] = profile

    store = ProfileDocumentStore.default()
    # Check the whole batch before the first write, so a bad variant leaves existing profiles alone.
    for file_name, profile in profiles.items():
        try:
            store.validate_new(file_name=file_name, profile=profile)
        except ProfileDocumentError as error:
            message = f"Nothing was imported because {file_name} would not load. Please report this build. {error}"
            LOGGER.error(message)
            raise InvalidImportError(message) from error
    saved_file_names = [
        store.save_new(file_name=file_name, profile=profile, source=source_url, overwrite=overwrite).file_name
        for file_name, profile in profiles.items()
    ]

    if options.add_to_profiles:
        for saved_file_name in saved_file_names:
            add_to_profiles(saved_file_name)

    LOGGER.info("Finished")
    return ImportResult(
        source_name=build.source_name,
        selected_variant=build.variants[0].name,
        profile=next(iter(profiles.values())),
        saved_file_names=tuple(saved_file_names),
    )
