import argparse
import ctypes
import json
import math
import random
import sys
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict
from functools import partial
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, TypedDict

from src.settings import VisionModeType
from src.tools.end_to_end.app import READY, App, write_config
from src.tools.end_to_end.game import Game, highlighted, text_shown, wait_for

if TYPE_CHECKING:
    from collections.abc import Generator

    from src.tools.end_to_end.app import Usage
    from src.tools.end_to_end.game import Marks, Point

IDLE_SECONDS = 20
HIGHLIGHT_PASSES = 2
FILTER_TIMEOUT = 180
TRANSFER_TIMEOUT = 30


class Summary(TypedDict):
    samples: int
    median: float
    p95: float
    min: float
    max: float


class Report(TypedDict):
    items: dict[int, dict[str, int]]
    feedback: dict[str, int]
    times: dict[str, Summary]
    marked: list[int]
    missed: dict[str, list[int]]
    usage: dict[str, list[Usage]]
    samples: dict[str, list[float]]


def pause(seconds: float) -> None:
    # Vary the pause to avoid sampling one phase of the refresh cycle.
    time.sleep(seconds + random.random() / 20)  # noqa: S311


def nearest_rank(values: list[float], percent: int) -> float:
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


class Benchmark:
    def __init__(self, filter_tabs: list[int], tab: int, rounds: int) -> None:
        self.filter_tabs = filter_tabs
        self.tab = tab
        self.rounds = rounds
        self.times: dict[str, list[float]] = defaultdict(list)
        self.usage: dict[str, list[Usage]] = defaultdict(list)
        self.missed: dict[str, list[int]] = defaultdict(list)
        self.feedback: dict[Point, str] = {}
        self.marked: list[int] = []
        self.game = Game()
        self.carried = self.game.marks(self.game.inventory)
        if set(self.carried.values()) - {"favorite"}:
            # The filter would mark other gear, and moving junk back could store gear that was already carried.
            msg = "Carry only favorites in the inventory before benchmarking"
            raise RuntimeError(msg)
        self.original = {number: self.game.open_tab(number) for number in sorted({*filter_tabs, tab})}
        self.items = self.original[tab]

    @contextmanager
    def launch(self, home: Path) -> Generator[App]:
        with App(home) as app:
            print("Launched D4LF", flush=True)
            ready = app.wait_for_log(READY, app.started, 60)
            self.times["launch to Vision Mode ready"].append((ready - app.started) * 1000)
            self.usage["launch"].append(app.usage_since_start(ready))
            time.sleep(1)
            self.game.focus()
            yield app

    def connect(self, app: App) -> None:
        self.game.open_tab(self.tab)
        # The game connects to the TTS pipe the next time it reads something aloud.
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            self.game.move(next(iter(self.items)))
            time.sleep(0.5)
            self.game.park()
            if "TTS client connected" in app.log.read_text(encoding="utf-8"):
                time.sleep(1)
                return
        msg = "The game did not connect to D4LF"
        raise TimeoutError(msg)

    def idle(self, app: App, name: str) -> None:
        print(f"Idle for {IDLE_SECONDS} s", flush=True)
        self.game.park()
        time.sleep(3)
        with app.measure() as usage:
            time.sleep(IDLE_SECONDS)
        self.usage[f"{name} idle"].append(usage)

    def highlight(self, app: App) -> None:
        slots = list(self.items)
        for slot in slots[:3]:
            self.highlight_slot(slot, record=False)
        for number in range(HIGHLIGHT_PASSES):
            print(f"Highlighting pass {number + 1}", flush=True)
            with app.measure() as usage:
                for slot in slots:
                    self.highlight_slot(slot, record=True)
            self.usage["highlighting, one pass over the tab"].append(usage)
            slots = [slot for slot in slots if slot in self.feedback]

    def highlight_slot(self, slot: Point, *, record: bool) -> None:
        read = partial(highlighted, slot)
        pause(0.25)
        shown = wait_for(read, shown=True, start=self.game.move(slot))
        if shown is not None:
            self.feedback[slot] = shown[1] or ""
        pause(0.2)
        cleared = wait_for(read, shown=False, start=self.game.leave())
        if record:
            self.record("hover to visible highlight", slot, shown)
            if shown is not None:
                self.record("pointer exit to highlight cleared", slot, cleared)

    def record(self, name: str, slot: Point, result: tuple[float, str | None] | None) -> None:
        if result is None:
            self.missed[name].append(self.game.stash.grid.centers().index(slot) + 1)
        else:
            self.times[name].append(result[0])

    def fast(self, app: App) -> None:
        matches = [slot for slot, seen in self.feedback.items() if seen in {"match", "codex upgrade"}]
        others = [slot for slot, seen in self.feedback.items() if seen not in {"match", "codex upgrade"}]
        if not matches or not others:
            print("Skipping Fast Vision: the hover tab needs matching and other items", flush=True)
            return
        for sample in range(self.rounds + 1):
            print(f"Fast Vision pass {sample}", flush=True)
            with app.measure() as usage:
                for index, slot in enumerate(matches):
                    other = others[(sample * len(matches) + index) % len(others)]
                    self.fast_slot(slot, other, record=sample > 0)
            if sample:
                self.usage["Fast Vision, matching items and one other item each"].append(usage)

        for slot in matches:
            self.fast_slot(slot, None, record=True)

    def fast_slot(self, slot: Point, other: Point | None, *, record: bool) -> None:
        while text_shown() is not None:
            time.sleep(0.1)
        pause(0.25)
        shown = wait_for(text_shown, shown=True, start=self.game.move(slot))
        pause(0.2)
        if other is None:
            cleared = wait_for(text_shown, shown=False, start=self.game.leave(), timeout=6)
            name = "pointer exit to Fast Vision text cleared"
        else:
            cleared = wait_for(text_shown, shown=False, start=self.game.move(other))
            name = "next item to Fast Vision text cleared"
        if record:
            self.record("hover to visible Fast Vision text", slot, shown)
            if shown is not None:
                self.record(name, other or slot, cleared)

    def filter(self, app: App) -> None:
        name = "filter stash tabs and inventory"
        try:
            for _ in range(self.rounds):
                for tab in self.filter_tabs:
                    self.game.set_marks(tab, dict.fromkeys(self.original[tab], "unmarked"))
                with app.measure() as usage:
                    start = self.game.press("f11")
                    end = app.wait_for_log("Loot filter done", start, FILTER_TIMEOUT)
                print(f"Filtered in {end - start:.1f} s", flush=True)
                self.times[name].append((end - start) * 1000)
                self.usage[name].append(usage)
                marks = [mark for tab in self.filter_tabs for mark in self.game.open_tab(tab).values()]
                self.marked.append(len(marks) - marks.count("unmarked"))
        finally:
            for tab in self.filter_tabs:
                self.game.set_marks(tab, self.original[tab])

    def transfer(self, app: App) -> None:
        self.game.open_tab(self.tab)
        junk = count(self.items).get("junk", 0)
        for _ in range(self.rounds):
            for hotkey, name, stash, carried in (
                ("f7", "move junk to inventory", len(self.items) - junk, len(self.carried) + junk),
                ("f8", "move junk back to stash", len(self.items), len(self.carried)),
            ):
                self.game.park()
                with app.measure() as usage:
                    start = self.game.press(hotkey)
                    end = app.wait_for_log(READY, start, TRANSFER_TIMEOUT)
                self.game.park()
                counts = len(self.game.marks(self.game.stash)), len(self.game.marks(self.game.inventory))
                if counts != (stash, carried):
                    msg = f"{name} left {counts[0]} stash and {counts[1]} inventory items"
                    raise RuntimeError(msg)
                print(f"{name}: {(end - start) * 1000:.0f} ms", flush=True)
                self.times[name].append((end - start) * 1000)
                self.usage[name].append(usage)

    def check_unchanged(self) -> None:
        marks = {tab: self.game.open_tab(tab) for tab in self.original}
        if marks != self.original or self.game.marks(self.game.inventory) != self.carried:
            msg = "The benchmark changed the stash or inventory"
            raise RuntimeError(msg)

    def run(self, launches: int) -> None:
        for mode in (VisionModeType.highlight_matches, VisionModeType.fast):
            with TemporaryDirectory(ignore_cleanup_errors=True) as directory:
                home = Path(directory)
                write_config(home, mode, self.filter_tabs)
                if mode is VisionModeType.highlight_matches:
                    for _ in range(launches - 2):
                        with self.launch(home):
                            pass
                with self.launch(home) as app:
                    self.connect(app)
                    self.idle(app, mode.value)
                    if mode is VisionModeType.fast:
                        self.fast(app)
                    else:
                        self.highlight(app)
                        self.filter(app)
                        # The app reloads its settings when the file changes.
                        write_config(home, mode, [self.tab])
                        self.transfer(app)
        self.check_unchanged()

    def report(self) -> Report:
        return {
            "items": {tab: count(marks) for tab, marks in self.original.items()},
            "feedback": count(self.feedback),
            "times": {
                name: {
                    "samples": len(values),
                    "median": round(median(values), 1),
                    "p95": round(nearest_rank(values, 95), 1),
                    "min": round(min(values), 1),
                    "max": round(max(values), 1),
                }
                for name, values in self.times.items()
            },
            "marked": self.marked,
            "missed": self.missed,
            "usage": self.usage,
            "samples": self.times,
        }


def count(marks: Marks) -> dict[str, int]:
    values = list(marks.values())
    return {value: values.count(value) for value in sorted(set(values))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Drive the running game with the real app and time visible results.")
    parser.add_argument("--filter-tabs", type=int, nargs="+", default=[1, 2], help="Stash tabs to filter")
    parser.add_argument("--tab", type=int, default=2, help="Stash tab for hovers and transfers. Keep it full")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--launches", type=int, default=5, help="App launches including the two measured sessions")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("The end-to-end benchmark requires Windows")
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    benchmark = Benchmark(args.filter_tabs, args.tab, args.rounds)
    try:
        benchmark.run(args.launches)
    finally:
        args.output.write_text(json.dumps(benchmark.report(), indent=2, default=asdict) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
