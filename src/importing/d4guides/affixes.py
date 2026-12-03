import logging
import re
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


def to_affix(text: str, names: Mapping[str, str], *, greater: bool = False) -> Affix | None:
    target = _normalized(text)
    name = next((key for key, label in names.items() if target in {_normalized(key), _normalized(label)}), None)
    if name is None:
        LOGGER.info("Skipping unsupported D4Guides affix: %s", text)
        return None
    return Affix(name=name, text=text, type=AffixType.greater if greater else AffixType.normal)
