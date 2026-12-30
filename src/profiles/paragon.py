import re

from pydantic import Field, field_validator, model_validator

from src.paragon import NODES_LEN
from src.profiles.validation import ProfileSectionModel
from src.type_aliases import YamlValue  # ruff:ignore[TC001]


class _NamedParagonModel(ProfileSectionModel):
    name: str = Field(alias="Name")

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, name: str) -> str:
        if not name.strip():
            msg = "Name must not be empty"
            raise ValueError(msg)
        return name


class ParagonBoardModel(_NamedParagonModel):
    glyph: str = Field(default="", alias="Glyph")
    rotation: str = Field(default="0°", alias="Rotation")
    nodes: list[bool] = Field(alias="Nodes")
    board_id: str | None = Field(default=None, alias="BoardId")
    glyph_id: str | None = Field(default=None, alias="GlyphId")

    @field_validator("rotation", mode="before")
    @classmethod
    def normalize_rotation(cls, rotation: YamlValue) -> str:
        match = re.fullmatch(r"\s*0*(0|90|180|270)\s*°?\s*", str(rotation))
        if match is None:
            msg = "Rotation must be one of 0, 90, 180, or 270 degrees"
            raise ValueError(msg)
        return f"{match[1]}°"

    @field_validator("nodes")
    @classmethod
    def validate_nodes(cls, nodes: list[bool]) -> list[bool]:
        if len(nodes) != NODES_LEN:
            msg = f"Nodes must contain exactly {NODES_LEN} values"
            raise ValueError(msg)
        return nodes


class ParagonPayloadModel(_NamedParagonModel):
    source: str | None = Field(default=None, alias="Source")
    generated_at: str | None = Field(default=None, alias="GeneratedAt")
    generator: str | None = Field(default=None, alias="Generator")
    paragon_boards_list: list[list[ParagonBoardModel]] = Field(default_factory=list, alias="ParagonBoardsList")

    @model_validator(mode="after")
    def paragon_boards_list_must_not_be_empty(self) -> ParagonPayloadModel:
        if not self.paragon_boards_list or any(not step for step in self.paragon_boards_list):
            msg = "ParagonBoardsList must not be empty"
            raise ValueError(msg)
        return self
