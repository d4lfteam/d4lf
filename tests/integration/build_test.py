from typing import TYPE_CHECKING

from build import prune_unused_runtime_binaries

if TYPE_CHECKING:
    from pathlib import Path


def test_prune_unused_runtime_binaries_keeps_windows_manager_and_opencv(tmp_path: Path) -> None:
    bundled = tmp_path / "_internal"
    cv2 = bundled / "cv2"
    selenium = bundled / "selenium" / "webdriver" / "common"
    unused = [
        cv2 / "opencv_videoio_ffmpeg510_64.dll",
        selenium / "linux-arm64" / "selenium-manager",
        selenium / "linux-x86_64" / "selenium-manager",
        selenium / "macos" / "selenium-manager",
    ]
    required = [
        cv2 / "cv2.pyd",
        selenium / "windows" / "selenium-manager.exe",
        selenium / "selenium-manager-THIRD-PARTY-NOTICES.txt",
    ]
    for path in [*unused, *required]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    prune_unused_runtime_binaries(tmp_path)

    assert all(not path.exists() for path in unused)
    assert all(path.is_file() for path in required)
