import json
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

from pydantic_core import to_jsonable_python

from src.automation.loot_mover import State
from src.importing import ImportOptions, ImportRequest
from src.importing.d2core import D2CoreImportSource
from src.importing.d2core.browser import BrowserSnapshot
from src.importing.d4builds import extraction
from src.importing.d4guides.paragon import paragon_steps
from src.importing.infinitybuilds import InfinityBuildsParagonCatalog, extract_infinitybuilds_paragon_steps
from src.importing.maxroll.paragon import extract_maxroll_paragon_steps
from src.importing.mobalytics.paragon import extract_mobalytics_paragon_steps
from src.item.filter.evaluator import FilterEvaluator
from src.item.filter.rules import LoadedRules
from src.loot.colors import get_filter_colors, is_ignored_item
from src.loot.fast import FastDecisions, FeedbackStyle, fast_feedback
from src.overlay import statistics
from src.overlay.settings import InfoSettings
from src.paragon.transform import NODES_LEN, nodes_to_grid
from src.perception import parse_item_text
from src.perception.listener import find_item_start, fix_data
from src.profiles import ProfileDocumentStore
from src.settings import BASE_DIR, MoveItemsType
lazy from src.type_aliases import JsonValue

if TYPE_CHECKING:
    from src.item import FilterResult, Item
    from src.profiles import ProfileModel
    from src.tools.benchmark import Timings


def evaluator(profile: ProfileModel) -> FilterEvaluator:
    name = profile.name
    return FilterEvaluator(
        LoadedRules(
            affix_filters={name: profile.affixes},
            aspect_upgrade_filters={name: profile.aspect_upgrades},
            global_unique_filters={name: profile.global_uniques},
            seal_filters={name: profile.seals},
            charm_filters={name: profile.charms},
            sigil_filters={name: profile.sigils},
            tribute_filters={name: profile.tributes} if profile.tributes else {},
            paragon_filters={},
        )
    )


def clean_item(lines: list[str]) -> list[str]:
    cleaned = [fix_data(line) for line in lines]
    if find_item_start(cleaned) != 0:
        msg = "TTS item boundary changed"
        raise ValueError(msg)
    return cleaned


def expected_feedback(category: str, index: int) -> list[tuple[str, str]] | None:
    colors = get_filter_colors()
    matched = colors.matched
    match category, index:
        case "equipment", 1 | 2 | 18:
            return [("Mythics always kept", matched)]
        case "equipment", 3 | 9 | 10 | 12 | 16 | 19 | 24:
            return [("profile.Armor", matched), ("  - maximum_life", matched)]
        case "equipment", 15:
            return [("profile.Armor", matched), ("  - movement_speed", matched)]
        case "equipment", 13 | 22:
            return [("AspectUpgrades", colors.codex_upgrade), ("  - Aspect", colors.codex_upgrade)]
        case "seals", 0 | 1 | 3:
            return [("profile.Seals.Utility", matched), ("  - charm_slot", matched)]
        case "tributes", 0 | 1 | 2:
            return [("profile", matched)]
        case "tributes", 3:
            return [("Mythic Tribute", matched)]
        case _:
            return None


def replay_features(rounds: int, times: Timings) -> None:
    inputs = [
        (path.stem.removeprefix("parser_"), index, case["input"], case["expected"])
        for path in sorted((BASE_DIR / "tests/perception/data").glob("parser_*.json"))
        for index, case in enumerate(json.loads(path.read_bytes()))
    ]
    nodes = [i % 11 == 0 for i in range(NODES_LEN)]
    with TemporaryDirectory() as directory:
        store = ProfileDocumentStore(Path(directory), full_dump=False)
        path = Path(directory) / "profile.yaml"
        path.write_bytes((BASE_DIR / "tests/assets/benchmark/profile.yaml").read_bytes())
        original = store.load(path).profile
        for iteration in range(rounds + 1):
            sample = times if iteration else type(times)()
            replay_import(store, sample)
            replay_planners(sample)
            replay_stats(sample)
            replay_transfer(sample)
            loaded = sample.measure("profile_load", lambda: store.load(path))
            if loaded.profile != original:
                msg = "Profile changed during YAML round trip"
                raise ValueError(msg)
            sample.measure(
                "profile_save", partial(store.save_existing, loaded=loaded, profile=loaded.profile, source="benchmark")
            )
            engine = evaluator(loaded.profile)
            style = FeedbackStyle.current()
            messages = []
            decisions = []
            outputs = []
            for category, index, lines, expected in inputs:
                cleaned = sample.measure("tts_cleanup", partial(clean_item, lines))
                item = sample.measure(f"parse_{category}", partial(parse_item_text, cleaned))
                if item is None or to_jsonable_python(item) != expected:
                    msg = f"Unexpected parsed item for {category}[{index}]: {item}"
                    raise ValueError(msg)
                result = sample.measure(f"filter_{category}", partial(engine.should_keep, item))
                feedback = sample.measure("fast_feedback", partial(fast_feedback, item, result, style))
                messages.append(cleaned)
                decisions.append((item, result))
                outputs.append(feedback)
                expected_lines = expected_feedback(category, index)
                if result.skipped or result.keep != (expected_lines is not None) or feedback != expected_lines:
                    msg = f"Unexpected filter result for {category}[{index}]: {result}, feedback={feedback}"
                    raise ValueError(msg)
            replay_decisions(engine, messages, decisions, outputs, sample)
            grid = sample.measure("paragon", lambda: nodes_to_grid(nodes, 1))
            if grid != [list(row) for row in zip(*nodes_to_grid(nodes), strict=True)][::-1]:
                msg = "Incorrect board rotation"
                raise ValueError(msg)


def replay_decisions(
    engine: FilterEvaluator,
    messages: list[list[str]],
    decisions: list[tuple[Item, FilterResult]],
    outputs: list[list[tuple[str, str]] | None],
    sample: Timings,
) -> None:
    def batch() -> list[list[tuple[str, str]] | None]:
        style = FeedbackStyle.current()
        return [fast_feedback(item, result, style) for item, result in decisions]

    lookup = FastDecisions(engine).lookup
    cold = sample.measure("tts_paired_cold", lambda: [lookup(tuple(row)) for row in messages for _ in range(2)])
    warm = sample.measure("tts_repeat", lambda: [lookup(tuple(row)) for row in messages])
    expected = [(item, None if is_ignored_item(item) else result) for item, result in decisions]
    feedback = sample.measure("fast_feedback_batch", batch)
    if cold[::2] != expected or cold[1::2] != expected or warm != expected or feedback != outputs:
        msg = "Repeated TTS decisions or batch feedback changed"
        raise ValueError(msg)


def replay_import(store: ProfileDocumentStore, sample: Timings) -> None:
    data = BASE_DIR / "tests/importing/d2core/data"
    snapshot = BrowserSnapshot(
        response_body=json.loads((data / "planner_2268.json").read_bytes()),
        catalog_url="https://cloudstorage.d2core.com/data/d4/fixture/affix_enUS.json",
    )
    catalogs = cast("dict[str, JsonValue]", json.loads((data / "catalogs.json").read_bytes()))

    def fetch(url: str) -> JsonValue:
        return catalogs[url.rsplit("/", 1)[-1].split("_", 1)[0]]

    source = D2CoreImportSource(snapshot=snapshot, catalog_fetcher=fetch)
    request = ImportRequest("https://d2core.com/d4/planner?bd=2268", options=ImportOptions(custom_file_name="fixture"))
    with patch.object(ProfileDocumentStore, "default", lambda: store):
        result = sample.measure("d2core_import", partial(source.import_build, request))
    if not result.profile.affixes:
        msg = "Missing imported equipment"
        raise ValueError(msg)


def replay_stats(sample: Timings) -> None:
    config = InfoSettings(capture_gold_stats=True, capture_exp_stats=True)
    with (
        patch.object(statistics, "load_settings", lambda: config),
        patch.object(statistics, "save_settings", lambda *_: None),
    ):
        stats = statistics._SessionStats()
        stats.on_info_stat("1,000 Gold")
        stats.on_info_stat("Experience: 10 / 500")
        for _ in range(statistics.GOLD_VERIFICATIONS_REQUIRED):
            sample.measure("gold", partial(stats.on_info_stat, "1,500 Gold"))
        sample.measure("experience", partial(stats.on_info_stat, "Experience: 60 / 500"))
        if (stats.total_gold, stats.total_exp) != (500, 50):
            msg = "Unexpected session totals"
            raise ValueError(msg)


def replay_transfer(sample: Timings) -> None:
    source = {(i, 0): MoveItemsType.unmarked for i in range(28)}
    targets = list(source)[:8]
    empty = {(i, 1) for i in range(10)}
    before = State(source, empty)
    after = State({p: m for p, m in source.items() if p not in targets}, {(8, 1), (9, 1)})
    if sample.measure("transfer_verify", partial(before.moved, after, targets)) != set(targets):
        msg = "Incorrect transfer result"
        raise ValueError(msg)


def replay_planners(sample: Timings) -> None:
    maxroll = sample.measure(
        "maxroll_board",
        lambda: extract_maxroll_paragon_steps(
            {
                "paragon": {
                    "steps": [
                        {"data": {"boards": [{"id": "Paragon_Barb_00", "glyph": "", "rotation": 0, "nodes": {"5": 1}}]}}
                    ]
                }
            },
            {},
        ),
    )
    guides = sample.measure(
        "d4guides_board",
        lambda: paragon_steps(
            [{"boardName": "Cult Leader", "rotation": 90, "glyphName": "Exploit", "allocatedNodes": ["0,5"]}],
            "Necromancer",
        ),
    )
    mobalytics = sample.measure(
        "mobalytics_board",
        lambda: extract_mobalytics_paragon_steps(
            {
                "boards": [
                    {"board": {"slug": "rogue-starter-board"}, "glyph": {"slug": "rogue-versatility"}, "rotation": 0}
                ],
                "nodes": [{"slug": "rogue-starter-board-x11-y14"}],
            }
        ),
    )
    key = "paragon-board::paragon-barb-10"
    catalog = InfinityBuildsParagonCatalog(board_labels={key: "Force of Nature"}, glyph_labels={})
    infinity = sample.measure(
        "infinitybuilds_board",
        lambda: extract_infinitybuilds_paragon_steps(
            {"slots": [{"boardId": key, "rotation": 1}], "glyphs": {}, "activeNodes": [f"{key}::5"]},
            catalog,
            "barbarian",
        ),
    )
    for steps in (maxroll, guides, mobalytics, infinity):
        if not steps or len(steps[0]) != 1 or not any(cast("list[bool]", steps[0][0]["Nodes"])):
            msg = "Expected a board with allocated nodes"
            raise ValueError(msg)
    html = '<div class="seal__tooltip"><h2 class="seal__tooltip__name">Seal</h2><ul class="seal__tooltip__values"><li class="seal__tooltip__value"><span class="seal__tooltip__value__text">Attack Speed</span></li></ul></div>'
    seal = sample.measure(
        "d4builds_seal", lambda: extraction._create_seal_filter_from_tooltip_html(tooltip_html=html, require_gas=False)
    )
    if seal is None:
        msg = "Expected a seal filter"
        raise ValueError(msg)
