import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src.profiles.document import ProfileDocumentStore, ProfileValidationError
from src.profiles.profile import ProfileModel
from src.settings import get_settings

if TYPE_CHECKING:
    from pathlib import Path

    from src.profiles.document import LoadedProfile


@dataclass(frozen=True)
class ProfileCatalog:
    active: list[str]
    inactive: list[str]
    paths: dict[str, Path]


class ProfileSession:
    def __init__(self) -> None:
        self._document_store = ProfileDocumentStore.default()
        self._snapshot: ProfileModel | None = None

    def discover(self) -> ProfileCatalog:
        profiles_dir = self._document_store.profiles_dir
        profiles_dir.mkdir(parents=True, exist_ok=True)
        paths = {
            profile_file.stem: profile_file
            for profile_file in profiles_dir.iterdir()
            if profile_file.is_file() and profile_file.suffix.lower() in {".yaml", ".yml"}
        }
        active = [name for name in dict.fromkeys(get_settings().general.profiles) if name in paths]
        inactive = sorted(paths.keys() - active, key=str.lower)
        return ProfileCatalog(active=active, inactive=inactive, paths=paths)

    def load(self, name: str) -> LoadedProfile:
        profile_path = self.discover().paths.get(name)
        if profile_path is None:
            msg = f"Profile not found: {name}"
            raise ProfileValidationError(msg)
        loaded_profile = self._document_store.load(profile_path)
        self._snapshot = copy.deepcopy(loaded_profile.profile)
        return loaded_profile

    @staticmethod
    def revalidate(profile: ProfileModel) -> ProfileModel:
        return ProfileModel.model_validate(profile.model_dump(mode="python", by_alias=True))

    def save(self, loaded: LoadedProfile, profile: ProfileModel) -> None:
        self._document_store.save_existing(loaded=loaded, profile=profile, source="custom", backup_original=True)
        self._snapshot = copy.deepcopy(profile)

    def is_dirty(self, profile: ProfileModel) -> bool:
        return profile != self._snapshot
