import argparse
import ctypes
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns, sleep
from typing import TYPE_CHECKING

import cv2
import numpy as np
from pydantic import BaseModel, TypeAdapter

from src.automation import (
    CharInventory,
    Stash,
    TransferGrid,
    WindowSpec,
    is_window_foreground,
    selected_tab,
    start_detecting_window,
)
from src.game_data import GameCatalog
from src.item import Affix, Item
from src.loot.highlighting.worker import _LastTooltip
from src.perception import (
    capture,
    closest_match,
    compare_histograms,
    confirmation_crop,
    find_descr_with_diagnostics,
    game_window_ready,
    get_separator_match_in_crop,
    locate_affix_markers,
    run_until_condition,
    tooltip_region,
)
from src.settings import BASE_DIR, get_settings, get_ui_coordinates
from src.tools.replay.common import game_resolution
from src.tools.replay.features import replay_features
from src.tools.replay.overlays import replay_overlays

if TYPE_CHECKING:
    from collections.abc import Callable


DATA = BASE_DIR / "tests/assets/benchmark"


MIN_CORRELATION = 0.99


class Case(BaseModel):
    name: str
    anchor: tuple[int, int]
    corner: tuple[int, int]
    crop: tuple[int, int, int, int]
    separator: tuple[int, int]
    bullets: list[tuple[int, int]]
    inherent: int = 0

    def frame(self) -> np.ndarray:
        width, height = get_ui_coordinates().resolution
        frame = np.zeros((height, width, 4), np.uint8)
        image = read(DATA / f"{self.name}.webp")
        x, y = self.corner
        frame[y : y + image.shape[0], x : x + image.shape[1], :3] = image
        return frame


def read(path: Path) -> np.ndarray:
    image = cv2.imread(str(path))
    if image is None:
        raise FileNotFoundError(path)
    return image


def cases() -> list[Case]:
    return TypeAdapter(list[Case]).validate_json((DATA / "cases.json").read_bytes())


@dataclass
class Timings:
    samples: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))

    def measure[T](self, name: str, fn: Callable[[], T]) -> T:
        start = perf_counter_ns()
        result = fn()
        self.samples[name].append((perf_counter_ns() - start) / 1e6)
        return result

    def report(self) -> dict[str, float]:
        return {name: round(median(values), 4) for name, values in self.samples.items()}


def replay(case: Case, frame: np.ndarray, times: Timings) -> None:
    bounds = tooltip_region(case.anchor)
    left, _, width, _ = bounds
    strip = frame[:, left : left + width]
    detection = times.measure("detect", lambda: find_descr_with_diagnostics(strip, case.anchor, left))
    tooltip = detection.cropped_descr
    separator = get_separator_match_in_crop(detection)
    if (
        tooltip is None
        or detection.crop_roi != [case.crop[0] - left, *case.crop[1:]]
        or separator is None
        or separator.center != case.separator
    ):
        msg = f"{case.name} changed detection {detection.crop_roi}, separator {separator}"
        raise ValueError(msg)
    cached = _LastTooltip(strip, case.anchor, bounds, detection)
    repeated = strip.copy()
    if not times.measure("tooltip_unchanged", lambda: cached.matches(repeated, case.anchor, bounds)):
        raise ValueError(case.name)
    second = times.measure("confirm", lambda: confirmation_crop(strip, repeated, case.anchor, detection, left))
    if second is None or times.measure("histogram", lambda: compare_histograms(tooltip, second)) < MIN_CORRELATION:
        msg = f"{case.name} failed stable frame confirmation"
        raise ValueError(msg)
    affixes = [Affix(name=str(i)) for i in range(len(case.bullets))]
    item = Item(inherent=affixes[: case.inherent], affixes=affixes[case.inherent :])
    result = times.measure(
        "markers",
        lambda: locate_affix_markers(
            tooltip_image=tooltip, item=item, matched_affixes=affixes, short_separator_match=separator
        ),
    )
    centers = [m.center for m in result.markers]
    if centers != case.bullets:
        msg = f"{case.name} changed markers {centers}"
        raise ValueError(msg)


def replay_stash(rounds: int, times: Timings) -> None:
    with game_resolution("3840x2160"):
        stash = Stash()
        # Exercise the parallel path at 4K without storing another copy of the same stash.
        grid = read(BASE_DIR / "tests/assets/ui/stash_grid_1080p.webp")
        tabs = read(BASE_DIR / "tests/assets/ui/stash_tabs_1080p.webp")
        grid = cv2.cvtColor(cv2.resize(grid, None, fx=2, fy=2), cv2.COLOR_BGR2BGRA)
        strips = np.split(cv2.cvtColor(cv2.resize(tabs, None, fx=2, fy=2), cv2.COLOR_BGR2BGRA), 7)
        for iteration in range(rounds + 1):
            sample = times if iteration else Timings()
            index = iteration % len(strips)
            tab = sample.measure("stash_tab_2160p", lambda strip=strips[index]: selected_tab(strip, len(strips)))
            occupied, _ = sample.measure("stash_grid_2160p", lambda: stash.classify(grid))
            if (
                tab != index
                or [slot.center for slot in occupied] != stash.grid.centers()[:28]
                or any(slot.is_fav or slot.is_junk for slot in occupied)
            ):
                msg = "4K stash tab, slots or item markings changed"
                raise ValueError(msg)

    with game_resolution("1920x1080"):
        stash = Stash()
        partial, full, empty = (
            cv2.cvtColor(read(BASE_DIR / f"tests/assets/ui/stash_{name}_1080p.webp"), cv2.COLOR_BGR2BGRA)
            for name in ("grid", "full", "empty")
        )
        centers = stash.grid.centers()
        for iteration in range(rounds + 1):
            sample = times if iteration else Timings()
            source = TransferGrid(stash, capacity_only=False)
            destination = TransferGrid(stash, capacity_only=True)
            for label, scanner, frame, count in (
                ("stash_partial", source, partial, 28),
                ("stash_unchanged", source, partial, 28),
                ("stash_emptied", source, empty, 0),
                ("stash_capacity", destination, full, 50),
            ):
                items = sample.measure(label, lambda scanner=scanner, frame=frame: scanner.scan(frame))
                if [item.center for item in items] != centers[:count]:
                    msg = f"{label} changed occupied slots"
                    raise ValueError(msg)


def replay_inventory(rounds: int, times: Timings) -> None:
    ui = BASE_DIR / "tests/assets/ui"
    for path in sorted(ui.glob("char_inv_open_*.png")):
        frame = read(path)
        height, width = frame.shape[:2]
        resolution = f"{width}x{height}"
        with game_resolution(resolution):
            inventory = CharInventory()
            for iteration in range(rounds + 1):
                sample = times if iteration else Timings()
                if not sample.measure(f"inventory_open_{resolution}", partial(inventory.is_open, frame.copy())):
                    msg = f"Inventory not found at {resolution}"
                    raise ValueError(msg)
    with game_resolution("1920x1080"):
        inventory = CharInventory()
        for suffix, expected in (("", (13, 2, 7)), ("_2", (31, 18, 3))):
            frame = read(ui / f"char_inventory_fav_junk_1080p{suffix}.png")
            for iteration in range(rounds + 1):
                sample = times if iteration else Timings()
                slots, _ = sample.measure("inventory_markings", lambda frame=frame: inventory.get_item_slots(frame))
                if (len(slots), sum(s.is_junk for s in slots), sum(s.is_fav for s in slots)) != expected:
                    msg = f"Incorrect inventory markings for {expected}"
                    raise ValueError(msg)


def run(rounds: int) -> Timings:
    get_ui_coordinates().set_resolution("3840x2160")
    times = Timings()
    for case in cases():
        frame = case.frame()
        replay(case, frame, Timings())
        for _ in range(rounds):
            replay(case, frame, times)
    inventory = CharInventory()
    image = read(BASE_DIR / "tests/assets/ui/char_inv_open_2160p.png")
    screen = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    catalog = GameCatalog().affix_dict
    labels = [label if i % 4 else label + "x" for i, label in enumerate(list(catalog.values())[::10])]
    for iteration in range(rounds + 1):
        sample = times if iteration else Timings()
        sample.measure("inventory", lambda: inventory.get_item_slots(screen))
        sample.measure("import", lambda: [closest_match(label, catalog) for label in labels])
    replay_stash(rounds, times)
    replay_inventory(rounds, times)
    replay_features(rounds, times)
    return times


def live(rounds: int) -> Timings:
    spec = WindowSpec(get_settings().advanced_options.process_name)
    start_detecting_window(spec)
    _, ready = run_until_condition(game_window_ready, bool)
    if not ready:
        msg = "No Diablo IV window detected"
        raise RuntimeError(msg)
    foreground = partial(is_window_foreground, spec)
    _, focused = run_until_condition(foreground, bool, timeout=10)
    if not focused:
        msg = "Bring Diablo IV to the foreground before benchmarking"
        raise RuntimeError(msg)
    times = Timings()
    grid = CharInventory().grid
    strip = tooltip_region(grid.centers()[0])
    x, y, w, h = map(int, get_ui_coordinates().roi.sort_icon)
    icon = (x, y, w, h)
    capture(force_new=True)
    sleep(0.35)
    for name, region in (("full", None), ("strip", strip), ("grid", grid.bounds()), ("icon", icon)):
        grab = partial(capture, force_new=True, region=region)
        grab()
        cpu = process_time_ns()
        for i in range(rounds):
            # Vary the interval to avoid sampling one phase of the refresh cycle.
            sleep((12 + i * 7 % 17) / 1000)
            if not times.measure("foreground", foreground):
                msg = "Keep Diablo IV in the foreground throughout the live benchmark"
                raise RuntimeError(msg)
            times.measure(name, grab)
        # Windows CPU accounting is too coarse for individual captures.
        times.samples[f"{name}_cpu_mean"].append((process_time_ns() - cpu) / rounds / 1e6)
    return times


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay D4LF fixtures and print median milliseconds.")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--samples", type=Path, help="Write raw millisecond samples to JSON")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--ui", action="store_true", help="Benchmark offline Tk overlays and the Qt editor without showing windows"
    )
    modes.add_argument(
        "--live",
        action="store_true",
        help="Measure fresh captures and foreground checks on Windows instead of replaying fixtures",
    )
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("Use at least one round")
    if args.ui:
        times = Timings()
        replay_overlays(args.rounds, times)
    elif args.live:
        if sys.platform != "win32":
            parser.error("Live capture requires Windows")
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        try:
            times = live(args.rounds)
        except RuntimeError as exc:
            parser.error(str(exc))
    else:
        times = run(args.rounds)
    if args.samples:
        args.samples.write_text(json.dumps(times.samples, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(times.report(), indent=2))


if __name__ == "__main__":
    main()
