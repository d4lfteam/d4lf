import json
from pathlib import Path
from time import perf_counter_ns

lazy import numpy as np

from src.item import Affix, FilterResult, Item
from src.loot import fast
from src.loot.highlighting.worker import _LastTooltip
from src.paragon.transform import NODES_LEN, nodes_to_grid, transform_flat_index
from src.perception import (
    LocatorResult,
    crop,
    find_descr_with_diagnostics,
    get_separator_match_in_crop,
    locate_affix_markers,
    parse_item_text,
)
from src.profiles import ProfileDocumentStore
from src.tools.benchmark import (
    DATA,
    Case,
    CharInventory,
    Timings,
    cases,
    get_ui_coordinates,
    read,
    replay,
    tooltip_region,
)
from src.tools.replay.features import clean_item, evaluator

from .common import compare, report, save


def items() -> None:
    lines = [
        case["input"]
        for path in sorted(Path("tests/perception/data").glob("parser_*.json"))
        for case in json.loads(path.read_bytes())
    ]
    store = ProfileDocumentStore(DATA, full_dump=False)
    engine = evaluator(store.load(DATA / "profile.yaml").profile)

    def parse(raw: list[str]) -> Item:
        item = parse_item_text(clean_item(raw))
        if item is None:
            raise ValueError
        return item

    decisions = [(item, engine.should_keep(item)) for item in map(parse, lines)]

    def feedback(_: int) -> list[list[tuple[str, str]] | None]:
        return [fast.fast_feedback(item, result) for item, result in decisions]

    def snapshot(_: int) -> list[list[tuple[str, str]] | None]:
        style = fast.FeedbackStyle.current()
        return [fast.fast_feedback(item, result, style) for item, result in decisions]

    compare("feedback", feedback, snapshot)

    lookup = fast.FastDecisions(engine).lookup
    cleaned = [clean_item(row) for row in lines]

    def uncached(row: list[str]) -> tuple[Item | None, FilterResult | None]:
        item = parse_item_text(row)
        return item, None if item is None or fast.is_ignored_item(item) else engine.should_keep(item)

    compare("rehover", lambda _: [uncached(row) for row in cleaned], lambda _: [lookup(tuple(row)) for row in cleaned])

    def mixed(_: int) -> list[tuple[Item | None, FilterResult | None]]:
        lookup.cache_clear()
        return [lookup(tuple(row)) for row in cleaned for _ in range(2)]

    compare("paired cold", lambda _: [uncached(row) for row in cleaned for _ in range(2)], mixed)

    def rotate(i: int) -> list[bool]:
        return [(x + i) % 11 == 0 for x in range(NODES_LEN)]

    boards = [rotate(i) for i in range(32)]
    compare(
        "rotation",
        lambda i: nodes_to_grid([boards[i][transform_flat_index(x, 1)] for x in range(NODES_LEN)]),
        lambda i: nodes_to_grid(boards[i], 1),
    )


def inventory() -> None:
    for path in sorted(Path("tests/assets/ui").glob("char_inv_open_*.png")):
        inventory_case(path)


def inventory_case(path: Path) -> None:
    frame = read(path)
    h, w = frame.shape[:2]
    get_ui_coordinates().set_resolution(f"{w}x{h}")
    inv = CharInventory()
    region = inv.is_open_search_args.detect(frame).matches[0].region
    second = frame.copy()
    compare(f"open {w}x{h}", lambda _: inv.is_open_search_args.detect(second).success, lambda _: inv.is_open(second))
    crop(second, region).fill(0)
    if inv.is_open(second) != inv.is_open_search_args.detect(second).success:
        raise ValueError(path)


def tooltips() -> None:
    get_ui_coordinates().set_resolution("3840x2160")
    pairs = []
    for case in cases():
        tooltip_case(case, pairs)
    report("tooltip unchanged", pairs)


def tooltip_case(case: Case, pairs: list[list[float]]) -> None:
    frame = case.frame()
    left, _, width, _ = tooltip_region(case.anchor)
    strip = frame[:, left : left + width].copy()
    previous = strip.copy()
    replay(case, frame, Timings())
    affixes = [Affix(name=str(i)) for i in range(len(case.bullets))]
    item = Item(inherent=affixes[: case.inherent], affixes=affixes[case.inherent :])

    def analyze(image: np.ndarray) -> tuple[list[int] | None, LocatorResult]:
        found = find_descr_with_diagnostics(image, case.anchor, left)
        if found.cropped_descr is None:
            raise ValueError(case.name)
        result = locate_affix_markers(
            tooltip_image=found.cropped_descr,
            item=item,
            matched_affixes=affixes,
            short_separator_match=get_separator_match_in_crop(found),
        )
        return found.crop_roi, result

    saved = analyze(previous)
    bounds = tooltip_region(case.anchor)
    last = _LastTooltip(previous, case.anchor, bounds, find_descr_with_diagnostics(previous, case.anchor, left))

    def reuse(image: np.ndarray) -> tuple[list[int] | None, LocatorResult]:
        if last.matches(image, case.anchor, bounds):
            return saved
        return analyze(image)

    for i in range(4):
        times = [0.0, 0.0]
        for k in (i % 2, 1 - i % 2):
            fn = (analyze, reuse)[k]
            start = perf_counter_ns()
            result = fn(strip)
            times[k] = (perf_counter_ns() - start) / 1e6
            if result != saved:
                raise ValueError(case.name)
        pairs.append(times)


if __name__ == "__main__":
    items()
    inventory()
    tooltips()
    save("offline")
