from typing import Self

from pydantic import BaseModel, ConfigDict, Field, Json, JsonValue, ValidationError, model_validator

from src.importing.conversion import without_nulls
from src.importing.d2core.errors import (
    INTERACTIVE_ACCESS,
    MISSING_PLANNER,
    PRIVATE_ACCESS,
    SCHEMA_DRIFT,
    SIGNED_REQUEST,
    D2CoreImportError,
)

_TERMINAL_FAILURES = {
    "CAPTCHA_REQUIRED": (INTERACTIVE_ACCESS, "d2core requires interactive access"),
    "INVALID_APP_SIGN": (SIGNED_REQUEST, "The signed d2core planner request failed"),
    "PRIVATE_BUILD": (PRIVATE_ACCESS, "The d2core planner is private or access denied"),
    "BUILD_NOT_FOUND": (MISSING_PLANNER, "The d2core planner was not found or was deleted"),
}


class _PlannerModel(BaseModel):
    model_config = ConfigDict(coerce_numbers_to_str=True)


class PlannerMod(_PlannerModel):
    name: str = ""
    greater: bool = False


class PlannerItem(_PlannerModel):
    type: str = ""
    # Rare items carry their numeric slot as key.
    key: str = ""
    item_type: str = Field(default="", alias="itemType")
    quality: str = Field(default="", alias="itemQuality")
    transfigured_aspect: str = Field(default="", alias="transfiguredAspect")
    mods: list[PlannerMod] = []

    @property
    def has_base_aspect(self) -> bool:
        return self.type == "legendary" and not self.transfigured_aspect


class PlannerBoard(_PlannerModel):
    index: int = 0
    rotate: int = 0
    deleted: bool = False
    glyph: dict[str, str] = {}
    data: list[str] = []


class PlannerVariant(_PlannerModel):
    position: int = 0
    name: str = ""
    gear: dict[str, PlannerItem] = {}
    charms: list[PlannerItem] = []
    paragon: dict[str, PlannerBoard] = {}


class PlannerBuild(_PlannerModel):
    class_name: str | None = Field(default=None, alias="char")
    title: str = ""
    season: str = ""
    variants: list[PlannerVariant]

    @model_validator(mode="after")
    def number_variants(self) -> Self:
        for position, variant in enumerate(self.variants, start=1):
            variant.position = position
            variant.name = variant.name.strip() or f"Variant {position}"
        return self


class _Response(BaseModel):
    code: JsonValue = None
    data: dict[str, JsonValue] | None = None


class _Payload(BaseModel):
    code: JsonValue = None
    response_data: Json[_Response] | None = None


class _Envelope(BaseModel):
    code: JsonValue = None
    data: _Payload | None = None


# The planner page also sends unrelated requests to the same endpoint, so other payloads return None.
def decode_build(body: str, build_id: str) -> PlannerBuild | None:
    try:
        envelope = _Envelope.model_validate_json(body)
    except ValidationError:
        return None
    payload = envelope.data or _Payload()
    response = payload.response_data or _Response()
    for code in (envelope.code, payload.code, response.code):
        if isinstance(code, str) and code in _TERMINAL_FAILURES:
            raise D2CoreImportError(*_TERMINAL_FAILURES[code])
    build = response.data or {}
    if build.get("deleted") is True:
        raise D2CoreImportError(*_TERMINAL_FAILURES["BUILD_NOT_FOUND"])
    if build.get("is_public") is False:
        raise D2CoreImportError(*_TERMINAL_FAILURES["PRIVATE_BUILD"])
    if build.get("_id") != build_id:
        return None
    try:
        return PlannerBuild.model_validate(without_nulls(build))
    except ValidationError as error:
        location = ".".join(map(str, error.errors()[0]["loc"]))
        raise D2CoreImportError(SCHEMA_DRIFT, f"The d2core build payload was malformed at {location}") from error
