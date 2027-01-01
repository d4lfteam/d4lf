import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

from pydantic_core import to_jsonable_python

from src.automation.loot_mover import State
from src.importing import ImportOptions, ImportRequest
from src.importing.d2core import D2CoreImportSource
from src.importing.d2core.browser import BrowserSnapshot
from src.importing.d2core.planner import PlannerBuild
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
from src.tools.replay.common import reject
lazy from src.type_aliases import JsonValue

if TYPE_CHECKING:
    from src.item import FilterResult, Item
    from src.profiles import ProfileModel
    from src.tools.replay.common import Timings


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
        reject("TTS item boundary changed")
    return cleaned


def expected_feedback(category: str, title: str) -> list[tuple[str, str]] | None:
    colors = get_filter_colors()
    matched = colors.matched
    match category, title:
        case "equipment", "TIBAULTS WILL":
            return [("profile.tibaults_will", matched), ("  - Aspect", matched)]
        case "equipment", "MELTED HEART OF SELIG" | "THE GRANDFATHER" | "HARLEQUIN CREST" | "RING OF STARLESS SKIES":
            return [("Mythics always kept", matched)]
        case (
            "equipment",
            "AGONY WEDGE"
            | "ELDER MACE OF CHANNELING"
            | "EMBATTLED BONEWEAVE ARMOR"
            | "FOE SCAR"
            | "RIP NEXUS"
            | "VICTORY SPINE",
        ):
            return [("profile.Armor", matched), ("  - maximum_life", matched)]
        case "equipment", "MARCH INCEPTION":
            return [("profile.Armor", matched), ("  - movement_speed", matched)]
        case "equipment", "FEROCIOUS XIPHOS":
            return [("AspectUpgrades", colors.codex_upgrade), ("  - Aspect", colors.codex_upgrade)]
        case (
            "seals",
            "FOCUSED HORADRIC SEAL OF DETERMINATION"
            | "KEEN HORADRIC SEAL OF GLORY"
            | "RESISTANT HORADRIC SEAL OF GLORY",
        ):
            return [("profile.Seals.Utility", matched), ("  - charm_slot", matched)]
        case "tributes", name if name.startswith("GREATER TRIBUTE"):
            return [("profile", matched)]
        case "tributes", "MYTHIC TRIBUTE OF ARMAMENTS":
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
        for sample in times.rounds(rounds):
            replay_import(store, sample)
            replay_planners(sample)
            replay_stats(sample)
            replay_transfer(sample)
            loaded = sample.measure("profile_load", store.load, path)
            if loaded.profile != original:
                reject("Profile changed during YAML round trip")
            sample.measure(
                "profile_save", store.save_existing, loaded=loaded, profile=loaded.profile, source="benchmark"
            )
            engine = evaluator(loaded.profile)
            style = FeedbackStyle.current()
            messages = []
            decisions = []
            outputs = []
            for category, index, lines, expected in inputs:
                cleaned = sample.measure("tts_cleanup", clean_item, lines)
                item = sample.measure(f"parse_{category}", parse_item_text, cleaned)
                if item is None or to_jsonable_python(item) != expected:
                    reject(f"Unexpected parsed item for {category}[{index}]: {item}")
                result = sample.measure(f"filter_{category}", engine.should_keep, item)
                feedback = sample.measure("fast_feedback", fast_feedback, item, result, style)
                messages.append(cleaned)
                decisions.append((item, result))
                outputs.append(feedback)
                expected_lines = expected_feedback(category, lines[0])
                if result.skipped or result.keep != (expected_lines is not None) or feedback != expected_lines:
                    reject(f"Unexpected filter result for {category}[{index}]: {result}, feedback={feedback}")
            replay_decisions(engine, messages, decisions, outputs, sample)
            grid = sample.measure("paragon", nodes_to_grid, nodes, 1)
            if grid != [list(row) for row in zip(*nodes_to_grid(nodes), strict=True)][::-1]:
                reject("Incorrect board rotation")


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
        reject("Repeated TTS decisions or batch feedback changed")


def replay_import(store: ProfileDocumentStore, sample: Timings) -> None:
    data = BASE_DIR / "tests/importing/d2core/data"
    snapshot = BrowserSnapshot(
        build=PlannerBuild.model_validate_json((data / "planner_2268.json").read_bytes()), catalog_version="fixture"
    )
    catalogs = cast("dict[str, JsonValue]", json.loads((data / "catalogs.json").read_bytes()))

    def fetch(url: str) -> JsonValue:
        return catalogs[url.rsplit("/", 1)[-1].split("_", 1)[0]]

    source = D2CoreImportSource(snapshot=snapshot, catalog_fetcher=fetch)
    request = ImportRequest("https://d2core.com/d4/planner?bd=2268", options=ImportOptions(custom_file_name="fixture"))
    with patch.object(ProfileDocumentStore, "default", lambda: store):
        result = sample.measure("d2core_import", source.import_build, request)
    if not result.profile.affixes:
        reject("Missing imported equipment")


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
            sample.measure("gold", stats.on_info_stat, "1,500 Gold")
        sample.measure("experience", stats.on_info_stat, "Experience: 60 / 500")
        if (stats.total_gold, stats.total_exp) != (500, 50):
            reject("Unexpected session totals")


def replay_transfer(sample: Timings) -> None:
    source = {(i, 0): MoveItemsType.unmarked for i in range(28)}
    targets = list(source)[:8]
    empty = {(i, 1) for i in range(10)}
    before = State(source, empty)
    after = State({p: m for p, m in source.items() if p not in targets}, {(8, 1), (9, 1)})
    if sample.measure("transfer_verify", before.moved, after, targets) != set(targets):
        reject("Incorrect transfer result")


def replay_planners(sample: Timings) -> None:
    infinity_board = "paragon-board::paragon-barb-10"
    boards = {
        "maxroll_board": lambda: extract_maxroll_paragon_steps(
            {
                "paragon": {
                    "steps": [
                        {"data": {"boards": [{"id": "Paragon_Barb_00", "glyph": "", "rotation": 0, "nodes": {"5": 1}}]}}
                    ]
                }
            },
            {},
        ),
        "d4guides_board": lambda: paragon_steps(
            [{"boardName": "Cult Leader", "rotation": 90, "glyphName": "Exploit", "allocatedNodes": ["0,5"]}],
            "Necromancer",
        ),
        "mobalytics_board": lambda: extract_mobalytics_paragon_steps(
            {
                "boards": [
                    {"board": {"slug": "rogue-starter-board"}, "glyph": {"slug": "rogue-versatility"}, "rotation": 0}
                ],
                "nodes": [{"slug": "rogue-starter-board-x11-y14"}],
            }
        ),
        "infinitybuilds_board": lambda: extract_infinitybuilds_paragon_steps(
            {
                "slots": [{"boardId": infinity_board, "rotation": 1}],
                "glyphs": {},
                "activeNodes": [f"{infinity_board}::5"],
            },
            InfinityBuildsParagonCatalog(board_labels={infinity_board: "Force of Nature"}, glyph_labels={}),
            "barbarian",
        ),
    }
    for name, extract in boards.items():
        steps = sample.measure(name, extract)
        if not steps or len(steps[0]) != 1 or not any(cast("list[bool]", steps[0][0]["Nodes"])):
            reject(f"Expected a board with allocated nodes from {name}")
    html = '<div class="seal__tooltip"><h2 class="seal__tooltip__name">Seal</h2><ul class="seal__tooltip__values"><li class="seal__tooltip__value"><span class="seal__tooltip__value__text">Attack Speed</span></li></ul></div>'
    seal = sample.measure(
        "d4builds_seal", extraction._create_seal_filter_from_tooltip_html, tooltip_html=html, require_gas=False
    )
    if seal is None:
        reject("Expected a seal filter")
