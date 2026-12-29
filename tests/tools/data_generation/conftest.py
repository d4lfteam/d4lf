import json
from typing import TYPE_CHECKING, cast

import pytest

from src.tools.data_generation import common

if TYPE_CHECKING:
    from pathlib import Path

    from src.type_aliases import JsonValue


class D4Data:
    def __init__(self, root: Path) -> None:
        self.root = root / "d4data"
        self.output = root / "output"
        self.output.mkdir()

    def write(self, path: str, data: JsonValue) -> None:
        file = self.root / "json" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data), encoding="utf-8")

    def strings(self, name: str, /, **strings: str) -> None:
        entries = [{"szLabel": label, "szText": text} for label, text in strings.items()]
        self.write(f"enUS_Text/meta/StringList/{name}.stl.json", {"arStrings": entries})

    def item(
        self, name: str, title: str, item_type: str, *, magic_type: int = 0, forced: bool = True, inherents: int = 0
    ) -> None:
        affix = {"name": "Indestructible", "__targetFileName__": "base/meta/Affix/Indestructible.aff"}
        self.write(
            f"base/meta/Item/{name}.itm.json",
            {
                "snoItemType": {"name": item_type},
                "eMagicType": magic_type,
                "arForcedAffixes": [{"name": name}] if forced else [],
                "arInherentAffixes": [affix] * inherents,
            },
        )
        self.strings(f"Item_{name}", Name=title)

    def generated(self, name: str) -> JsonValue:
        return cast("JsonValue", json.loads((self.output / f"{name}.json").read_text(encoding="utf-8")))


@pytest.fixture
def d4data(tmp_path, monkeypatch) -> D4Data:
    data = D4Data(tmp_path)
    monkeypatch.setattr(common, "OUTPUT_DIR", data.output)
    return data
