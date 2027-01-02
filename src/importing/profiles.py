import logging

from src.settings import get_settings

LOGGER = logging.getLogger(__name__)


def add_to_profiles(build_names: list[str]) -> None:
    settings = get_settings()
    profiles = settings.general.profiles
    active = set(profiles)
    added = []
    for name in build_names:
        if name in active:
            LOGGER.info(f"Profile {name} was already an active profile.")
        else:
            active.add(name)
            added.append(name)
    if added:
        settings.save_value("general", "profiles", [*profiles, *added])
        for name in added:
            LOGGER.info(f"Added {name} to active profiles configuration")
