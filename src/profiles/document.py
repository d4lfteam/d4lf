import logging
import pathlib
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import count
from typing import TYPE_CHECKING, TextIO, cast, override

import yaml
from pydantic import ValidationError
from yaml import MappingNode, MarkedYAMLError

from src import __version__
from src.profiles.profile import ProfileModel
from src.settings import get_settings

if TYPE_CHECKING:
    from collections.abc import Mapping

    from src.type_aliases import YamlScalar, YamlValue

LOGGER = logging.getLogger(__name__)
NEW_PROFILE_EXCLUDE = {"name", "Sigils"}

if TYPE_CHECKING or not yaml.__with_libyaml__:
    from yaml import SafeDumper, SafeLoader
else:
    from yaml import CSafeDumper as SafeDumper
    from yaml import CSafeLoader as SafeLoader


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
            if key.value == "aspect_upgrades":
                value.flow_style = False
        return node


class UniqueKeyLoader(SafeLoader):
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


class ProfileValidationError(ProfileDocumentError):
    pass


@dataclass(frozen=True)
class LoadedProfile:
    path: pathlib.Path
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
        with profile_path.open(encoding="utf-8") as file:
            return LoadedProfile(path=profile_path, profile=self._parse(profile_path, file))

    def validate_new(self, *, file_name: str, profile: ProfileModel) -> None:
        save_path = self._new_profile_path(file_name)
        self._parse(save_path, to_yaml_str(profile, exclude_defaults=not self.full_dump, exclude=NEW_PROFILE_EXCLUDE))

    def _new_profile_path(self, file_name: str) -> pathlib.Path:
        return self.profiles_dir / f"{normalize_profile_file_name(file_name)}.yaml"

    @staticmethod
    def _parse(profile_path: pathlib.Path, source: TextIO | str) -> ProfileModel:
        try:
            loader = UniqueKeyLoader(source)
            try:
                config = loader.get_single_data()
            finally:
                loader.dispose()
        except yaml.YAMLError as exc:
            msg = f"Error in the YAML file {profile_path}: {exc}"
            raise ProfileYamlError(msg) from exc

        if config is None:
            msg = f"Empty YAML file {profile_path}, please remove it"
            raise ProfileYamlError(msg)
        if not isinstance(config, dict):
            msg = f"Profile document must be a YAML mapping: {profile_path}"
            raise ProfileValidationError(msg)

        try:
            return ProfileModel(name=profile_path.stem.replace("_", " "), **config)
        except ValidationError as exc:
            raise _profile_validation_error(profile_path, exc) from exc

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
        return self._write_profile(
            save_path=self._new_profile_path(file_name),
            profile=profile,
            source=source,
            exclude=NEW_PROFILE_EXCLUDE,
            overwrite=overwrite,
        )

    def _write_profile(
        self, *, save_path: pathlib.Path, profile: ProfileModel, source: str, exclude: set[str], overwrite: bool = True
    ) -> SavedProfile:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        contents = to_yaml_str(profile, exclude_defaults=not self.full_dump, exclude=exclude)
        candidate = save_path
        suffixes = count(2)
        while not overwrite:
            try:
                candidate.touch(exist_ok=False)
                break
            except FileExistsError:
                candidate = save_path.with_stem(f"{save_path.stem}_{next(suffixes)}")
        with candidate.open("w", encoding="utf-8") as file:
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
    for error in exc.errors():
        if (
            error["type"] == "extra_forbidden"
            and error["loc"][-1:] == ("minGreaterAffixCount",)
            and any(part in {"affixPool", "inherentPool", "affix_pool", "inherent_pool"} for part in error["loc"])
        ):
            return ProfileValidationError(
                f"Validation error in {profile_path}\n"
                "Move minGreaterAffixCount out of the affix pool and onto the item filter."
            )
    return ProfileValidationError(f"Validation error in {profile_path}:\n\n{exc}")
