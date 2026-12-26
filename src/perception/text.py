import re
from functools import lru_cache
from typing import TYPE_CHECKING

import rapidfuzz
import rapidfuzz.distance.Levenshtein

from src.game_data import AffixLabels, GameCatalog

if TYPE_CHECKING:
    from collections.abc import Mapping


def correct_name(name: str) -> str:
    return (
        name.strip()
        .lower()
        .replace(" (crucible)", "")
        .replace("'", "")
        .replace(" ", "_")
        .replace("\xa0", "_")
        .replace(",", "")
        .replace("(", "")
        .replace(")", "")
    )


@lru_cache(maxsize=512)
def _closest_label(target: str, choices: tuple[str, ...]) -> str | None:
    result = rapidfuzz.process.extractOne(
        target, choices, scorer=rapidfuzz.distance.Levenshtein.distance, score_cutoff=100
    )
    return result[0] if result else None


def closest_match(target: str, candidates: Mapping[str, str]) -> str | None:
    if isinstance(candidates, AffixLabels):
        if target in candidates.first_key:
            return candidates.first_key[target]
        label = _closest_label(target, candidates.choices)
        return candidates.first_key[label] if label is not None else None
    result = rapidfuzz.process.extractOne(
        target, candidates, scorer=rapidfuzz.distance.Levenshtein.distance, score_cutoff=100
    )
    return str(result[2]) if result else None


def find_number(s: str, idx: int = 0) -> float | None:
    s = remove_text_after_first_keyword(s, GameCatalog().filter_after_keyword)
    s = s.replace(",", "")
    matches = re.findall(r"[+-]?(\d+\.\d+|\.\d+|\d+\.?|\d+)\%?", s)
    if "up to a 5%" in s:
        idx = 1
    return float(matches[idx]) if len(matches) > idx else None


def remove_text_after_first_keyword(text: str, keywords: list[str]) -> str:
    positions = [position for keyword in keywords if (position := text.find(keyword)) != -1]
    return text[: min(positions)] if positions else text


def clean_str(s: str) -> str:
    cleaned_str = re.sub(r"(\d)[, ]+(\d)", r"\1\2", s)
    cleaned_str = re.sub(r"(\+)?\d+(\.\d+)?%?", "", cleaned_str)
    cleaned_str = cleaned_str.replace("[x]", "")
    cleaned_str = cleaned_str.replace("durability:", "")
    cleaned_str = re.sub(r"[\[\]+\-:%\'#]", "", cleaned_str)
    cleaned_str = remove_text_after_first_keyword(cleaned_str, GameCatalog().filter_after_keyword)
    for s in GameCatalog().filter_words:
        cleaned_str = cleaned_str.replace(s, "")
    if "(" in cleaned_str:
        cleaned_str = cleaned_str[: cleaned_str.rfind("(")]
    return " ".join(cleaned_str.split()).strip().lower()
