import logging
import pathlib
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import count
from typing import TYPE_CHECKING, cast, override

import yaml
from pydantic import ValidationError
from yaml import MappingNode, MarkedYAMLError, SafeDumper, ScalarNode, SequenceNode

from src import __version__
from src.profiles.profile import ProfileModel
from src.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Literal

    from src.type_aliases import YamlScalar, YamlValue

LOGGER = logging.getLogger(__name__)


class _ProfileDumper(SafeDumper):
    @override
    def represent_mapping(
        self,
        tag: str,
        mapping: Mapping[YamlScalar, YamlValue] | list[tuple[YamlScalar, YamlValue]],
        flow_style: bool | None = None,
    ) -> MappingNode:
        node = cast("MappingNode", super().represent_mapping(tag, mapping, flow_style))
        for key, value in node.value:
            if isinstance(key, ScalarNode) and key.value == "aspect_upgrades" and isinstance(value, SequenceNode):
                value.flow_style = False
        return node


class UniqueKeyLoader(yaml.SafeLoader):
    @override
    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[YamlScalar, YamlValue]:
        mapping = set()
        for key_node, _ in node.value:
            if ":merge" in key_node.tag:
                continue
            key = cast("YamlScalar", self.construct_object(key_node, deep=deep))
            if key in mapping:
                raise MarkedYAMLError(problem=f"Duplicate {key!r} key found in YAML", problem_mark=key_node.start_mark)
            mapping.add(key)
        return cast("dict[YamlScalar, YamlValue]", super().construct_mapping(node, deep))


class ProfileDocumentError(Exception):
    pass


class ProfileYamlError(ProfileDocumentError):
    pass


class EmptyProfileError(ProfileDocumentError):
    pass


class ProfileValidationError(ProfileDocumentError):
    def __init__(self, message: str, *, guidance: str = "") -> None:
        super().__init__(message)
        self.guidance = guidance


@dataclass(frozen=True)
class LoadedProfile:
    path: pathlib.Path
    name: str
    profile: ProfileModel


@dataclass(frozen=True)
class SavedProfile:
    path: pathlib.Path
    file_name: str


@dataclass(frozen=True)
class ProfileDocumentStore:
    profiles_dir: pathlib.Path
    full_dump: bool

    @classmethod
    def default(cls) -> ProfileDocumentStore:
        config = get_settings()
        return cls(profiles_dir=config.user_dir / "profiles", full_dump=config.general.full_dump)

    def load(self, path: pathlib.Path | str) -> LoadedProfile:
        profile_path = pathlib.Path(path)
        profile_name = profile_path.stem.replace("_", " ")
        try:
            with profile_path.open(encoding="utf-8") as f:
                config = UniqueKeyLoader(f).get_single_data()
        except yaml.YAMLError as exc:
            msg = f"Error in the YAML file {profile_path}: {exc}"
            raise ProfileYamlError(msg) from exc

        if config is None:
            msg = f"Empty YAML file {profile_path}, please remove it"
            raise EmptyProfileError(msg)
        if not isinstance(config, dict):
            msg = f"Profile document must be a YAML mapping: {profile_path}"
            raise ProfileValidationError(msg)

        try:
            profile = ProfileModel(name=profile_name, **config)
        except ValidationError as exc:
            raise _profile_validation_error(profile_path, exc) from exc

        return LoadedProfile(path=profile_path, name=profile_name, profile=profile)

    def save_existing(
        self, *, loaded: LoadedProfile, profile: ProfileModel, source: str, backup_original: bool = False
    ) -> SavedProfile:
        save_path = loaded.path
        if save_path.exists() and backup_original:
            backup_path = self.profiles_dir / "backups" / f"{save_path.stem}_original.yaml"
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            if not backup_path.exists():
                shutil.copyfile(save_path, backup_path)
        return self._write_profile(save_path=save_path, profile=profile, source=source, exclude={"name"})

    def save_new(self, *, file_name: str, profile: ProfileModel, source: str, overwrite: bool = True) -> SavedProfile:
        normalized_file_name = normalize_profile_file_name(file_name)
        save_path = self.profiles_dir / f"{normalized_file_name}.yaml"
        return self._write_profile(
            save_path=save_path, profile=profile, source=source, exclude={"name", "Sigils"}, overwrite=overwrite
        )

    def _write_profile(
        self, *, save_path: pathlib.Path, profile: ProfileModel, source: str, exclude: set[str], overwrite: bool = True
    ) -> SavedProfile:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        contents = to_yaml_str(profile, exclude_defaults=not self.full_dump, exclude=exclude)
        mode: Literal["w", "x"] = "w" if overwrite else "x"
        candidate = save_path
        suffixes = count(2)
        while True:
            try:
                file = candidate.open(mode, encoding="utf-8")
            except FileExistsError:
                if overwrite:
                    raise
                candidate = save_path.with_stem(f"{save_path.stem}_{next(suffixes)}")
            else:
                break
        with file:
            file.write(f"# {source}\n")
            file.write(f"# {datetime.now(tz=UTC).strftime('%Y-%m-%d %H:%M:%S')} (v{__version__})\n")
            file.write(contents)
        LOGGER.info(f"Created profile {candidate}")
        return SavedProfile(path=candidate, file_name=candidate.stem)


def normalize_profile_file_name(file_name: str) -> str:
    file_name = file_name.replace("'", "")
    file_name = re.sub(r"\W", "_", file_name)
    return re.sub(r"_+", "_", file_name).rstrip("_")


def to_yaml_str(profile: ProfileModel, exclude_defaults: bool, exclude: set[str]) -> str:
    data = profile.model_dump(
        mode="json", by_alias=False, exclude_defaults=exclude_defaults, exclude_none=True, exclude=exclude
    )
    if "paragon" in data:
        data["Paragon"] = data.pop("paragon")
    if "aspect_upgrades" in data:
        data["aspect_upgrades"].sort(key=str.casefold)
    return cast(
        "str", yaml.dump(data, Dumper=_ProfileDumper, allow_unicode=True, default_flow_style=None, sort_keys=False)
    )


def _profile_validation_error(profile_path: pathlib.Path, exc: ValidationError) -> ProfileValidationError:
    if "minGreaterAffixCount" in str(exc):
        return ProfileValidationError(
            f"Profile validation failed: {profile_path}",
            guidance=_legacy_min_greater_affix_count_guidance(profile_path),
        )
    return ProfileValidationError(f"Validation error in {profile_path}:\n\n{exc}")


def _legacy_min_greater_affix_count_guidance(profile_path: pathlib.Path) -> str:
    return (
        f"PROFILE VALIDATION FAILED: {profile_path}\n\n"
        "You are using an old, outdated field that must be removed from your profile.\n\n"
        "WRONG (old way - pool level):\n"
        "- Ring:\n"
        "    itemType: [ring]\n"
        "    minPower: 100\n"
        "    affixPool:\n"
        "    - count:\n"
        "      - {name: strength}\n"
        "      minCount: 2\n"
        "      minGreaterAffixCount: 1  <- DELETE THIS LINE\n\n"
        "CORRECT (new way - item level):\n"
        "- Ring:\n"
        "    itemType: [ring]\n"
        "    minPower: 100\n"
        "    minGreaterAffixCount: 1  <- PUT IT HERE INSTEAD\n"
        "    affixPool:\n"
        "    - count:\n"
        "      - {name: strength}\n"
        "      minCount: 2\n"
        "      # NO minGreaterAffixCount here anymore!\n\n"
        f"ACTION REQUIRED: Please make the above adjustments in:\n{profile_path}"
    )
