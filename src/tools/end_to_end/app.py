import os
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Self
lazy from pathlib import Path

import psutil

from src.settings import BASE_DIR, get_settings

if TYPE_CHECKING:
    from collections.abc import Generator
    from types import TracebackType

    from src.settings import VisionModeType

LOG_DIR = BASE_DIR / "logs"
PROFILE = BASE_DIR / "tests/assets/benchmark/profile.yaml"
READY = "Starting Vision Mode"
INTERRUPTED = "or the item under the pointer could not be confirmed"
MIB = 1024**2


@dataclass
class Usage:
    seconds: float = 0
    cpu_ms: float = 0
    peak_rss_mib: float = 0
    peak_private_mib: float = 0


def write_config(home: Path, mode: VisionModeType, tabs: list[int]) -> None:
    profiles = home / ".d4lf/profiles"
    profiles.mkdir(parents=True, exist_ok=True)
    shutil.copy(PROFILE, profiles / "benchmark.yaml")
    user = get_settings()
    (home / ".d4lf/params.ini").write_text(
        f"""[general]
profiles = benchmark
check_chest_tabs = {",".join(map(str, tabs))}
max_stash_tabs = {user.general.max_stash_tabs}
move_to_inv_item_type = junk
move_to_stash_item_type = junk
vision_mode_type = {mode.value}

[advanced_options]
disable_tts_warning = True

[char]
inventory = {user.char.inventory}
""",
        encoding="utf-8",
    )


def parse_log(text: str, message: str) -> list[float]:
    return [
        datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f").astimezone().timestamp()
        for line in text.splitlines()
        if line.endswith(message)
    ]


class App:
    def __init__(self, home: Path) -> None:
        previous = set(LOG_DIR.glob("log_*"))
        self.started = time.time()
        # Path.home() reads USERPROFILE, so the app never touches the real settings.
        self._launcher = subprocess.Popen(
            [sys.executable, "-m", "src.main"],
            cwd=BASE_DIR,
            env=os.environ | {"USERPROFILE": str(home)},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.log = self._find_log(previous)
        self.process = self._find_process()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, _type: type[BaseException] | None, _error: BaseException | None, _traceback: TracebackType | None
    ) -> None:
        # The exit hotkey also kills other D4LF Python processes, including this benchmark.
        self.process.kill()
        self._launcher.wait(timeout=10)

    @staticmethod
    def _find_log(previous: set[Path]) -> Path:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if created := set(LOG_DIR.glob("log_*")) - previous:
                return created.pop()
            time.sleep(0.005)
        msg = "D4LF did not create a log file"
        raise TimeoutError(msg)

    def _find_process(self) -> psutil.Process:
        # A virtual environment's python.exe starts the real interpreter as its child.
        launcher = psutil.Process(self._launcher.pid)
        return next((child for child in launcher.children() if "python" in child.name().lower()), launcher)

    def wait_for_log(self, message: str, since: float, timeout: float) -> float:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            # The log truncates timestamps to milliseconds.
            text = self.log.read_text(encoding="utf-8")
            for found in parse_log(text, message):
                if found >= since - 0.001:
                    return found
            if any(found >= since for found in parse_log(text, INTERRUPTED)):
                msg = "The scan was interrupted. Leave the mouse, keyboard and window focus alone"
                raise RuntimeError(msg)
            time.sleep(0.05)
        msg = f"D4LF did not log {message!r} within {timeout} s"
        raise TimeoutError(msg)

    def usage_since_start(self, ready: float) -> Usage:
        memory = self.process.memory_info()
        return Usage(ready - self.started, self.cpu_ms(), memory.rss / MIB, memory.private / MIB)

    def cpu_ms(self) -> float:
        times = self.process.cpu_times()
        return (times.user + times.system) * 1000

    @contextmanager
    def measure(self) -> Generator[Usage]:
        usage = Usage()
        stop = threading.Event()

        def sample() -> None:
            while True:
                memory = self.process.memory_info()
                usage.peak_rss_mib = max(usage.peak_rss_mib, memory.rss / MIB)
                usage.peak_private_mib = max(usage.peak_private_mib, memory.private / MIB)
                if stop.wait(0.05):
                    return

        sampler = threading.Thread(target=sample)
        start, cpu = time.perf_counter(), self.cpu_ms()
        sampler.start()
        try:
            yield usage
        finally:
            stop.set()
            sampler.join()
            usage.seconds = time.perf_counter() - start
            usage.cpu_ms = self.cpu_ms() - cpu
