import configparser
from datetime import datetime

from src.settings import VisionModeType
from src.tools.end_to_end.app import parse_log, write_config


def test_log_times_match_only_the_requested_message():
    text = (
        "2026-12-30 12:35:36,345 | Thread-1 | INFO | src.loot.filter:117 | Running loot filter\n"
        "2026-12-30 12:35:38,666 | Thread-1 | INFO | src.loot.filter:149 | Loot filter done\n"
        "continued traceback line\n"
    )
    expected = datetime(2026, 12, 30, 12, 35, 38, 666000).astimezone().timestamp()
    assert parse_log(text, "Loot filter done") == [expected]


def test_config_can_be_rewritten_with_other_tabs(tmp_path):
    for tabs, expected in (([1, 2], "1,2"), ([2], "2")):
        write_config(tmp_path, VisionModeType.fast, tabs)
        parser = configparser.ConfigParser()
        parser.read(tmp_path / ".d4lf/params.ini", encoding="utf-8")
        assert parser["general"]["check_chest_tabs"] == expected
        assert parser["general"]["vision_mode_type"] == "fast"
    assert (tmp_path / ".d4lf/profiles/benchmark.yaml").is_file()
