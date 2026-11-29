import os
import shutil
import subprocess
from pathlib import Path

from src import __version__

EXE_NAME = "d4lf.exe"


def build(release_dir: Path) -> None:
    pyinstaller = shutil.which("pyinstaller")
    if pyinstaller is None:
        msg = "pyinstaller not found on PATH"
        raise FileNotFoundError(msg)
    subprocess.run(
        [
            pyinstaller,
            "--clean",
            "--onedir",
            "--noconfirm",
            "--name",
            release_dir.name,
            "--icon=assets/logo.ico",
            "--distpath",
            str(release_dir.parent),
            "--paths",
            "src",
            "--exclude-module=colorama",  # pytest can pull it into the Windows build environment.
            r"src\main.py",
        ],
        check=True,
    )
    prune_unused_runtime_binaries(release_dir)


def prune_unused_runtime_binaries(release_dir: Path) -> None:
    bundled = release_dir / "_internal"
    # OpenCV loads this plugin for video input/output. D4LF processes still images.
    for plugin in (bundled / "cv2").glob("opencv_videoio_ffmpeg*.dll"):
        plugin.unlink()

    # The Selenium hook collects all platform binaries and their shared notices.
    manager_dir = bundled / "selenium" / "webdriver" / "common"
    for platform in ("linux-arm64", "linux-x86_64", "macos"):
        (manager_dir / platform / "selenium-manager").unlink(missing_ok=True)


def clean_up() -> None:
    if (build_dir := Path("build")).exists():
        shutil.rmtree(build_dir)
    for p in Path.cwd().glob("*.spec"):
        p.unlink()


def copy_additional_resources(release_dir: Path) -> None:
    (release_dir / "tts").mkdir()
    shutil.copy("README.md", release_dir)
    shutil.copy("tts/saapi64.dll", release_dir)
    shutil.copytree("assets", release_dir / "assets")
    shutil.copy("tts/install_dll.cmd", release_dir)


def create_batch_for_consoleonly(release_dir: Path, exe_name: str) -> None:
    batch_file_path = release_dir / "d4lf-consoleonly.bat"
    with Path(batch_file_path).open("w", encoding="utf-8") as f:
        f.write("@echo off\n")
        f.write('cd /d "%~dp0"\n')
        f.write(f'start "" {exe_name} --consoleonly\n')


def create_batch_for_autoupdater(release_dir: Path, exe_name: str) -> None:
    batch_file_path = release_dir / "autoupdater.bat"
    Path(batch_file_path).write_text(
        f"""@echo off
cd /d "%~dp0"
echo Starting D4LF auto update preprocessing
start /WAIT {exe_name} --autoupdate
if %errorlevel% == 1 (
    echo Process did not complete successfully, check logs for more information.
) else if %errorlevel% == 2 (
    echo D4Lf is already up to date!
) else (
    echo Killing all existing d4lf processes to perform update
    taskkill /f /im d4lf.exe
    timeout /t 1 /nobreak
    echo Updating files
    robocopy "./temp_update/d4lf" "." /MIR /XF "autoupdater.bat" /XD "temp_update" "logs"
    echo Running postprocessing to verify update and clean up files
    start /WAIT {exe_name} --autoupdatepost
)""",
        encoding="utf-8",
    )


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    print(f"Building version: {__version__}")
    release_dir = Path("d4lf")
    if release_dir.exists():
        shutil.rmtree(release_dir.absolute())
    clean_up()
    build(release_dir=release_dir)
    copy_additional_resources(release_dir)
    create_batch_for_consoleonly(release_dir=release_dir, exe_name=EXE_NAME)
    create_batch_for_autoupdater(release_dir=release_dir, exe_name=EXE_NAME)
    clean_up()
