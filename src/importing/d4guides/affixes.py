import logging
import re
from functools import lru_cache
from typing import TYPE_CHECKING

from src.item import Affix, AffixType

if TYPE_CHECKING:
    from collections.abc import Mapping

LOGGER = logging.getLogger(__name__)


def _normalized(value: str) -> str:
    value = value.casefold().replace("\u2019", "").replace("'", "")
    value = re.sub(r"^[+\-\d.,\[\]\s%x\u00d7]+", "", value)
    value = re.sub(r"^(?:skill\s+)?ranks?\s+to\s+", "to ", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


@lru_cache(maxsize=4)
def _affix_names(entries: tuple[tuple[str, str], ...]) -> dict[str, str]:
    result = {}
    for key, label in entries:
        result.setdefault(_normalized(key), key)
        result.setdefault(_normalized(label), key)
    return result


def to_affix(text: str, names: Mapping[str, str], *, greater: bool = False) -> Affix | None:
    target = _normalized(text)
    name = _affix_names(tuple(names.items())).get(target)
    if name is None:
        LOGGER.info("Skipping unsupported D4Guides affix: %s", text)
        return None
    return Affix(name=name, text=text, type=AffixType.greater if greater else AffixType.normal)
