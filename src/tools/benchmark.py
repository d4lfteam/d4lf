import argparse
import ctypes
import json
import sys
from functools import partial
from pathlib import Path
from time import process_time_ns, sleep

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
from src.item import Affix, Aspect, Item
from src.loot.highlighting.worker import _LastTooltip
from src.perception import (
    capture,
    closest_match,
    compare_histograms,
    confirmation_crop,
    find_descr_with_diagnostics,
    game_window_ready,
    locate_affix_markers,
    run_until_condition,
    tooltip_region,
)
from src.settings import BASE_DIR, get_settings, get_ui_coordinates
from src.tools.replay.common import Timings, game_resolution, reject
from src.tools.replay.features import replay_features
from src.tools.replay.overlays import replay_overlays

DATA = BASE_DIR / "tests/assets/benchmark"
UI_ASSETS = BASE_DIR / "tests/assets/ui"
MIN_CORRELATION = 0.99


class Case(BaseModel):
    name: str
    anchor: tuple[int, int]
    corner: tuple[int, int]
    crop: tuple[int, int, int, int]
    separator: tuple[int, int]
    bullets: list[tuple[int, int]]
    inherent: int = 0
    aspect: tuple[int, int] | None = None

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


def replay(case: Case, frame: np.ndarray, times: Timings) -> None:
    bounds = tooltip_region(case.anchor)
    left, _, width, _ = bounds
    strip = frame[:, left : left + width]
    detection = times.measure("detect", find_descr_with_diagnostics, strip, case.anchor, left)
    tooltip = detection.cropped_descr
    separator = detection.separator_match
    if (
        tooltip is None
        or detection.crop_roi is None
        or not np.allclose(detection.crop_roi, [case.crop[0] - left, *case.crop[1:]], atol=4, rtol=0)
        or separator is None
        or separator.center[1] != case.separator[1] + case.crop[1]
    ):
        reject(f"{case.name} changed detection {detection.crop_roi}, separator {separator}")
    cached = _LastTooltip(strip, case.anchor, bounds, detection)
    repeated = strip.copy()
    if not times.measure("tooltip_unchanged", cached.matches, repeated, case.anchor, bounds):
        reject(f"{case.name} no longer matches its unchanged tooltip")
    second = times.measure("confirm", confirmation_crop, strip, repeated, case.anchor, detection, left)
    if second is None or times.measure("histogram", compare_histograms, tooltip, second) < MIN_CORRELATION:
        reject(f"{case.name} failed stable frame confirmation")
    affixes = [Affix(name=str(i)) for i in range(len(case.bullets))]
    aspect = Aspect(name="aspect") if case.aspect else None
    result = times.measure(
        "markers",
        locate_affix_markers,
        tooltip_image=tooltip,
        item=Item(inherent=affixes[: case.inherent], affixes=affixes[case.inherent :], aspect=aspect),
        aspect_matched=aspect is not None,
        matched_affixes=affixes,
    )
    # Compare screen positions independently of where the crop starts within the frame trim.
    x, y = detection.crop_roi[:2]
    centers = [(m.center[0] + x + left - case.crop[0], m.center[1] + y - case.crop[1]) for m in result.markers]
    expected = [*case.bullets, case.aspect] if case.aspect else case.bullets
    if len(centers) != len(expected) or not np.allclose(centers, expected, atol=2, rtol=0):
        reject(f"{case.name} changed markers {centers}")


def read_bgra(name: str, scale: int = 1) -> np.ndarray:
    image = read(UI_ASSETS / name)
    return cv2.cvtColor(cv2.resize(image, None, fx=scale, fy=scale), cv2.COLOR_BGR2BGRA)


def replay_stash(rounds: int, times: Timings) -> None:
    with game_resolution("3840x2160"):
        stash = Stash()
        # Exercise the parallel path at 4K without storing another copy of the same stash.
        grid = read_bgra("stash_grid_1080p.webp", scale=2)
        strips = np.split(read_bgra("stash_tabs_1080p.webp", scale=2), 7)
        for iteration, sample in enumerate(times.rounds(rounds)):
            index = iteration % len(strips)
            tab = sample.measure("stash_tab_2160p", selected_tab, strips[index], len(strips))
            occupied, _ = sample.measure("stash_grid_2160p", stash.classify, grid)
            if (
                tab != index
                or [slot.center for slot in occupied] != stash.grid.centers()[:28]
                or any(slot.is_fav or slot.is_junk for slot in occupied)
            ):
                reject("4K stash tab, slots or item markings changed")

    with game_resolution("1920x1080"):
        stash = Stash()
        partial, full, empty = (read_bgra(f"stash_{name}_1080p.webp") for name in ("grid", "full", "empty"))
        centers = stash.grid.centers()
        for sample in times.rounds(rounds):
            source = TransferGrid(stash, capacity_only=False)
            destination = TransferGrid(stash, capacity_only=True)
            for label, scanner, frame, count in (
                ("stash_partial", source, partial, 28),
                ("stash_unchanged", source, partial, 28),
                ("stash_emptied", source, empty, 0),
                ("stash_capacity", destination, full, 50),
            ):
                items = sample.measure(label, scanner.scan, frame)
                if [item.center for item in items] != centers[:count]:
                    reject(f"{label} changed occupied slots")


def replay_inventory(rounds: int, times: Timings) -> None:
    screen = read(UI_ASSETS / "inventory_2036p.webp")
    for width, height in ((1280, 720), (1920, 1080), (2560, 1440), (3440, 1440), (5120, 1440), (3840, 2160)):
        resolution = f"{width}x{height}"
        with game_resolution(resolution):
            inventory = CharInventory()
            frame = inventory_frame(screen, width, height)
            for sample in times.rounds(rounds):
                if not sample.measure(f"inventory_open_{resolution}", inventory.is_open, frame.copy()):
                    reject(f"Inventory not found at {resolution}")
    with game_resolution("3840x2036"):
        inventory = CharInventory()
        keys = read(UI_ASSETS / "inventory_keys_2036p.webp")
        for frame, expected in ((screen, (3, 0, 3)), (keys, (22, 3, 0))):
            for sample in times.rounds(rounds):
                slots, _ = sample.measure("inventory_markings", inventory.get_item_slots, frame)
                if (len(slots), sum(s.is_junk for s in slots), sum(s.is_fav for s in slots)) != expected:
                    reject(f"Incorrect inventory markings for {expected}")


def inventory_frame(screen: np.ndarray, width: int, height: int) -> np.ndarray:
    # The inventory stays against the right edge of the playable area, inside any black bars.
    scale = height / screen.shape[0]
    panel = cv2.resize(screen[:, screen.shape[1] // 2 :], None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    right = width - max(0, width - 3 * height) // 2
    return cv2.copyMakeBorder(panel, 0, 0, right - panel.shape[1], width - right, cv2.BORDER_CONSTANT)


def run(rounds: int) -> Timings:
    get_ui_coordinates().set_resolution((3840, 2160))
    times = Timings()
    for case in cases():
        frame = case.frame()
        for sample in times.rounds(rounds):
            replay(case, frame, sample)
    inventory = CharInventory()
    screen = inventory_frame(read_bgra("inventory_2036p.webp"), 3840, 2160)
    catalog = GameCatalog().affix_dict
    labels = [label if i % 4 else label + "x" for i, label in enumerate(list(catalog.values())[::10])]
    for sample in times.rounds(rounds):
        sample.measure("inventory", inventory.get_item_slots, screen)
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
    capture(force_new=True)
    sleep(0.35)
    for name, region in (
        ("full", None),
        ("strip", strip),
        ("grid", grid.bounds()),
        ("icon", get_ui_coordinates().regions["sort_icon"]),
    ):
        capture(force_new=True, region=region)
        cpu = process_time_ns()
        for i in range(rounds):
            # Vary the interval to avoid sampling one phase of the refresh cycle.
            sleep((12 + i * 7 % 17) / 1000)
            if not times.measure("foreground", foreground):
                msg = "Keep Diablo IV in the foreground throughout the live benchmark"
                raise RuntimeError(msg)
            times.measure(name, capture, force_new=True, region=region)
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
