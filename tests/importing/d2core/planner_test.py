import json
from typing import TYPE_CHECKING

import pytest

from src.importing.d2core.errors import (
    INTERACTIVE_ACCESS,
    MISSING_PLANNER,
    PRIVATE_ACCESS,
    SCHEMA_DRIFT,
    SIGNED_REQUEST,
    D2CoreImportError,
)
from src.importing.d2core.planner import decode_build

if TYPE_CHECKING:
    from src.type_aliases import JsonValue


def _response(payload: JsonValue) -> str:
    return json.dumps({"data": {"response_data": json.dumps(payload)}})


def _build(**overrides: JsonValue) -> str:
    return _response({"data": {"_id": "offline", "is_public": True, "deleted": False, "variants": []} | overrides})


def test_decode_build_numbers_and_names_variants() -> None:
    build = decode_build(_build(season=14, variants=[{"name": " Default "}, {"name": ""}, {}]), "offline")

    assert build is not None
    assert build.season == "14"
    assert [(variant.position, variant.name) for variant in build.variants] == [
        (1, "Default"),
        (2, "Variant 2"),
        (3, "Variant 3"),
    ]


def test_decode_build_treats_null_like_a_missing_value() -> None:
    gear = {"0": None, "1": {"itemType": "Helm", "transfiguredAspect": None, "mods": [None, {"name": "life"}]}}
    build = decode_build(_build(title=None, variants=[{"name": None, "gear": gear, "charms": [None]}]), "offline")

    assert build is not None
    assert build.title == ""
    [variant] = build.variants
    assert variant.name == "Variant 1"
    assert variant.charms == []
    assert list(variant.gear) == ["1"]
    assert not variant.gear["1"].transfigured_aspect
    assert [mod.name for mod in variant.gear["1"].mods] == ["life"]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (json.dumps({"code": "INVALID_APP_SIGN", "data": None}), SIGNED_REQUEST),
        (json.dumps({"data": {"code": "PRIVATE_BUILD"}}), PRIVATE_ACCESS),
        (_response({"code": "CAPTCHA_REQUIRED"}), INTERACTIVE_ACCESS),
        (_response({"code": "BUILD_NOT_FOUND"}), MISSING_PLANNER),
        (_build(deleted=True), MISSING_PLANNER),
        (_build(is_public=False), PRIVATE_ACCESS),
        (_build(variants=[1]), SCHEMA_DRIFT),
        (_build(variants=[{"gear": []}]), SCHEMA_DRIFT),
    ],
)
def test_decode_build_classifies_failures(body: str, code: str) -> None:
    with pytest.raises(D2CoreImportError) as error:
        decode_build(body, "offline")

    assert error.value.code == code


@pytest.mark.parametrize(
    "body", ["not-json", "[]", _response({"data": None}), _response({"builds": []}), _build(_id="x")]
)
def test_decode_build_ignores_unrelated_responses(body: str) -> None:
    assert decode_build(body, "offline") is None
