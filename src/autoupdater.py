"""D4LF auto-updater; almost entirely provided by iAmPilcrow."""

import logging
import shutil
import sys
import time
import zipfile
from json import JSONDecodeError
from pathlib import Path
from typing import TypedDict, cast

import httpx2

import src.logger
from src import __version__

LOGGER = logging.getLogger(__name__)

_REPO_API_URL = "https://api.github.com/repos/d4lfteam/d4lf"
_LATEST_RELEASE_URL = f"{_REPO_API_URL}/releases/latest"
_RELEASES_URL = f"{_REPO_API_URL}/releases?per_page=100"
_SEPARATOR = "=" * 50
_CHECK_COOLDOWN_SECONDS = 4 * 3600


class ReleaseAsset(TypedDict):
    name: str
    browser_download_url: str


class ReleaseData(TypedDict, total=False):
    tag_name: str
    assets: list[ReleaseAsset]


def normalize_version(version: str) -> str:
    """Ensure version has 'v' prefix."""
    if version and not version.startswith("v"):
        return f"v{version.strip()}"
    return version


def _current_version() -> str:
    return normalize_version(__version__)


def _temp_dir() -> Path:
    return Path.cwd() / "temp_update"


def get_latest_release() -> ReleaseData | None:
    """Fetch latest release info from GitHub API; alpha and beta builds also consider pre-releases."""
    include_prereleases = any(marker in _current_version().lower() for marker in ("-alpha", "-beta"))
    try:
        response = httpx2.get(
            _RELEASES_URL if include_prereleases else _LATEST_RELEASE_URL, timeout=10, follow_redirects=True
        )
        response.raise_for_status()
        release_data = response.json()
    except (httpx2.HTTPError, JSONDecodeError) as e:
        LOGGER.error(f"Error fetching release info: {e}")
        return None
    return cast("ReleaseData | None", next(iter(release_data), None) if include_prereleases else release_data)


def _print_changes_between_releases(current_version: str, latest_version: str) -> None:
    try:
        response = httpx2.get(
            f"{_REPO_API_URL}/compare/{current_version}...{latest_version}", timeout=10, follow_redirects=True
        )
        response.raise_for_status()

        LOGGER.info("Changes since last update:")
        for commit in response.json()["commits"]:
            LOGGER.info(f"- {commit['commit']['message']}")
    except (httpx2.HTTPError, JSONDecodeError) as e:
        LOGGER.error(f"Error fetching changes since last update: {e}")


def download_file(url: str, filename: Path) -> bool:
    """Download file with progress indication."""
    LOGGER.info(f"Downloading {filename}...")
    try:
        with httpx2.stream("GET", url, timeout=30, follow_redirects=True) as response:
            response.raise_for_status()
            total_size = int(response.headers.get("content-length", 0))
            downloaded = 0
            with filename.open("wb") as f:
                for chunk in response.iter_bytes(chunk_size=8192):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        print(f"\rProgress: {downloaded / total_size * 100:.1f}%", end="")
            print("\n")
    except httpx2.HTTPError as e:
        LOGGER.error(f"\nError downloading file: {e}")
        return False
    LOGGER.info("Download complete!")
    return True


def extract_release(zip_path: Path, target_dir: Path, latest_version: str) -> bool:
    """Extract zip so batch process can copy files, and record the version for the post process."""
    LOGGER.info("Extracting files...")
    try:
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(target_dir)
        (target_dir / "version").write_text(latest_version, encoding="utf-8")
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as e:
        LOGGER.error(f"Error during extraction: {e}")
        return False
    LOGGER.info("Files extracted successfully!")
    return True


def _major_version(version: str) -> int:
    return int(version.replace("v", "").split(".")[0])


def _print_header() -> None:
    LOGGER.info(_SEPARATOR)
    LOGGER.info("D4LF Auto-Updater")
    LOGGER.info(_SEPARATOR)
    LOGGER.info("")


def _preprocess() -> bool:
    """Check whether an update is needed, then download and extract it; the batch post process finishes it."""
    _print_header()
    current_version = _current_version()
    LOGGER.info(f"Current installed version: {current_version}")

    LOGGER.info("Checking for latest release...")
    release_data = get_latest_release()
    if release_data is None or not release_data:
        LOGGER.warning("Unable to find latest release on github, can't automatically update.")
        return False

    latest_version = normalize_version(release_data.get("tag_name") or "")
    LOGGER.info(f"Latest release tag: {latest_version}")
    if current_version == latest_version:
        LOGGER.info("✓ You're already on the latest version!")
        input("\nPress Enter to exit...")
        sys.exit(2)

    LOGGER.info(f"→ Update available: {current_version} → {latest_version}")
    _print_changes_between_releases(current_version, latest_version)

    if _major_version(latest_version) > _major_version(current_version):
        LOGGER.warning(
            "You are upgrading a major version. This means your existing profiles might no longer work and will need to be reimported or recreated. Do you want to proceed?"
        )
        proceed = input("Enter yes or y to proceed, all other inputs will cancel: ")
        if proceed.lower() not in ["yes", "y"]:
            LOGGER.info("Cancelling update.")
            return False

    zip_asset = next(
        (a for a in release_data.get("assets", []) if a["name"].startswith("d4lf_") and a["name"].endswith(".zip")),
        None,
    )
    if zip_asset is None:
        LOGGER.error("Could not find d4lf zip file in release assets.")
        return False

    temp_dir = _temp_dir()
    temp_dir.mkdir(exist_ok=True)
    zip_filename = temp_dir / zip_asset["name"]
    LOGGER.info("")
    if not download_file(zip_asset["browser_download_url"], zip_filename):
        return False
    if not extract_release(zip_filename, temp_dir, latest_version):
        return False
    LOGGER.info(_SEPARATOR)
    LOGGER.info("✓ Preprocessing is done, shutting down to allow update to happen. A new window will open shortly.")
    LOGGER.info(_SEPARATOR)
    return True


def _postprocess() -> bool:
    """Verify the version is truly updated and delete the temporary files that were extracted."""
    _print_header()
    temp_dir = _temp_dir()
    updated_to_version = (temp_dir / "version").read_text().strip()
    if not updated_to_version:
        LOGGER.error(
            "Pre-processing update data was missing! Try to update manually by downloading the newest D4LF release."
        )
        return False

    current_version = _current_version()
    if updated_to_version != current_version:
        LOGGER.error(
            f"Current version is {current_version} but we attempted to update to {updated_to_version}. Check logs for errors and update manually."
        )
        return False

    LOGGER.info("Cleaning up temporary files")
    if temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)
    LOGGER.info("Temporary files are removed")
    LOGGER.info(_SEPARATOR)
    LOGGER.info(f"✓ Successfully updated to {updated_to_version}!")
    LOGGER.info(_SEPARATOR)
    return True


def start_auto_update(postprocess: bool = False) -> None:
    try:
        success = _postprocess() if postprocess else _preprocess()
        input("\nPress Enter to exit...")
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        LOGGER.warning("\n\nUpdate cancelled by user.")
        sys.exit(1)
    except Exception:
        LOGGER.exception("\n\nUnexpected error during auto-update")
        input("\nPress Enter to exit...")
        sys.exit(1)


def notify_if_update() -> None:
    if not _should_check_for_update():
        LOGGER.debug("Still within 4 hours of previous update check, skipping automatic update check.")
        return

    release = get_latest_release()
    if release is None or not release:
        LOGGER.warning("Unable to find latest release of d4lf on github, skipping check for updates.")
        return

    current_version = _current_version()
    latest_version = normalize_version(release.get("tag_name") or "")
    if current_version != latest_version:
        LOGGER.info(_SEPARATOR)
        LOGGER.info(
            f"An update has been detected. Run d4lf_autoupdater.exe to automatically update. Version {current_version} → {latest_version}"
        )
        _print_changes_between_releases(current_version, latest_version)
        LOGGER.info(_SEPARATOR)


def _should_check_for_update() -> bool:
    """Check if it's time to check for updates based on a cooldown period, and record this check."""
    check_file = Path.cwd() / "assets" / "last_update"
    current_time = time.time()
    last_check_time = float(check_file.read_text(encoding="utf-8").strip()) if check_file.exists() else 0
    if current_time - last_check_time < _CHECK_COOLDOWN_SECONDS:
        return False
    check_file.write_text(str(current_time), encoding="utf-8")
    return True


if __name__ == "__main__":
    src.logger.setup(log_level="debug")
    start_auto_update()
