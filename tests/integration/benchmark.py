import json
from contextlib import suppress
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import sleep
from timeit import repeat
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.automation import CharInventory
from src.game_data import GameCatalog, ItemType, is_armor, is_weapon
from src.item import Item
from src.loot.highlighting import worker
from src.perception import (
    DescrDetection,
    SearchConfig,
    TemplateMatch,
    listener,
    parse_item_text,
    search,
    update_window_position,
)
from src.perception.geometry import _AFFIX_BULLET_TEMPLATE_REFS
from src.perception.listener import Publisher, find_item_start
from src.perception.matching.executor import find_matches_for_templates
from src.perception.parser.details import _get_affix_from_text, _get_item_rarity, _has_type_name
from src.perception.tooltip.core import ITEM_TOP_LEFT_TEMPLATES
from src.perception.tooltip.texture import _LONG_SEPARATOR_TEMPLATE_REFS, find_bullets_for_templates
from src.settings import Template, get_ui_coordinates
from tests.perception.conftest import _item


def bench(name, fn, n):
    fn()
    print(name, round(median(repeat(fn, number=n, repeat=7)) * 1e6 / n, 2), "us", flush=True)


def load(name):
    image = cv2.imread("tests/assets/" + name + ".png")
    assert image is not None
    return cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)[:, :, :3]


def benchmark_text():
    cases = [
        (case["input"], _item(case["expected"]))
        for path in sorted(Path("tests/perception/data").glob("parser_*.json"))
        for case in json.loads(path.read_text(encoding="utf-8"))
    ]

    def parse():
        return [parse_item_text(lines) for lines, _ in cases]

    assert parse() == [item for _, item in cases]
    bench(f"{len(cases)} items", parse, 10)
    catalog = GameCatalog()
    types = [t.value for t in ItemType]
    affixes = [(a.text, item.item_type) for _, item in cases if item for a in item.affixes]
    print(len(affixes), "affixes")
    bench("type", lambda: [catalog.item_type_from_text(t) for t in types], 100)
    bench(
        "suffix", lambda: [_has_type_name(lines[1], ItemType.Material, extra=("summoning",)) for lines, _ in cases], 200
    )
    bench("rarity", lambda: [_get_item_rarity(lines[1].split()[0]) for lines, _ in cases], 200)
    bench("categories", lambda: [(is_weapon(i.item_type), is_armor(i.item_type)) for _, i in cases if i], 500)
    bench("affix", lambda: [_get_affix_from_text(*a) for a in affixes], 30)
    bench("start", lambda: [find_item_start(lines) for lines, _ in cases], 30)

    def menu():
        lines = iter(["SELECT ALL", "Checkbox Disabled", "Item Power Range", "Left mouse button"] * 100)
        with patch.object(listener, "_DATA_QUEUE", SimpleNamespace(get=lines.__next__)), suppress(StopIteration):
            Publisher().find_item()

    bench("100 menus", menu, 1)


def benchmark_vision():
    update_window_position(0, 0, 1920, 1080)

    frame = load("ui/char_inventory_fav_junk_1080p")
    inv = CharInventory()
    assert len(inv.get_item_slots(frame)[0]) == 13
    bench("inventory", lambda: inv.get_item_slots(frame), 20)
    second = load("ui/char_inventory_fav_junk_1080p_2")
    assert len(inv.get_item_slots(second)[0]) == 31
    bench("second inventory", lambda: inv.get_item_slots(second), 20)
    bright = np.full_like(frame, 150)
    bench("bright grid", lambda: inv.get_item_slots(bright), 60)
    bench("open", lambda: inv.is_open(frame), 40)
    slots = load("template_finder/stash_slots")
    empty = load("template_finder/stash_slot_empty")
    tile = np.tile(slots, (5, 5, 1))

    def first():
        return search(empty, tile, SearchConfig(threshold=0.98))

    assert first().matches[0] == search(empty, tile, SearchConfig(threshold=0.98, mode="all")).matches[0]
    bench("first tiled", first, 3)
    templates = [
        Template.from_image(load("template_finder/stash_slot_" + name)) for name in ("slash", "empty", "cross")
    ]
    bench("parallel", lambda: list(find_matches_for_templates(templates, slots, SearchConfig(mode="all"), None)), 60)
    bench(
        "gray separators",
        lambda: search(
            _LONG_SEPARATOR_TEMPLATE_REFS,
            frame,
            SearchConfig(mode="all", use_grayscale=True, use_parallel=False, threshold=0.7, roi=[500, 0, 450, 850]),
        ),
        2,
    )
    ui = get_ui_coordinates()
    marker = ui.templates[_AFFIX_BULLET_TEMPLATE_REFS[0]].img_bgr
    assert marker is not None
    tooltip = np.zeros((700, 400, 4), dtype=np.uint8)[:, :, :3]
    for y in (100, 200, 300, 400):
        tooltip[y : y + marker.shape[0], 5 : 5 + marker.shape[1]] = marker
    sep = TemplateMatch((5, 60), "separator", [0, 55, 10, 10])

    def bullets():
        return find_bullets_for_templates(tooltip, sep, _AFFIX_BULLET_TEMPLATE_REFS, expected_count=4)

    assert len(bullets()) == 4
    bench("4 bullet rows", bullets, 10)
    bench(
        "no bullet rows",
        lambda: find_bullets_for_templates(frame[:700, :400], sep, _AFFIX_BULLET_TEMPLATE_REFS, expected_count=4),
        10,
    )
    bench(
        "12 corner templates",
        lambda: search(
            ITEM_TOP_LEFT_TEMPLATES, frame, SearchConfig(roi=[900, 0, 120, 850], threshold=0.80, mode="all")
        ),
        5,
    )


def benchmark_cancellation():
    frame = load("ui/char_inventory_fav_junk_1080p")
    centers = np.array([[0, 0]])
    ready = Event()
    ready.set()
    overlay = Mock()
    overlay.clear.return_value = ready
    w = worker.HighlightingWorker(overlay, centers, centers)

    def cancel():
        event = Event()
        missed = Event()

        def miss(*args):
            missed.set()
            return DescrDetection(found=False)

        with patch.multiple(
            worker, capture=lambda: frame, pointer_position=lambda: (0, 0), find_descr_with_diagnostics=miss
        ):
            t = Thread(target=w.evaluate_item_and_queue_draw, args=(Item(), event))
            t.start()
            assert missed.wait(1)
            sleep(0.005)
            worker.stop_thread_and_wait(t, event)

    bench("cancel after 5ms", cancel, 1)


if __name__ == "__main__":
    benchmark_text()
    benchmark_vision()
    benchmark_cancellation()
