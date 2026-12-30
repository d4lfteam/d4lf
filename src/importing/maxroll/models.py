from typing import TypedDict


class AffixReference(TypedDict, total=False):
    nid: int
    greater: bool


class PlannerItem(TypedDict, total=False):
    id: str
    name: str
    explicits: list[AffixReference]
    aspects: list[AffixReference]


class PlannerBoard(TypedDict, total=False):
    id: str
    glyph: str
    rotation: int
    nodes: dict[str, int]


class ParagonStepData(TypedDict):
    boards: list[PlannerBoard]


class ParagonStep(TypedDict):
    data: ParagonStepData


class PlannerParagon(TypedDict, total=False):
    steps: list[ParagonStep]


class PlannerProfile(TypedDict, total=False):
    name: str
    hidden: bool
    items: dict[str, int]
    paragon: PlannerParagon


class GameAttribute(TypedDict, total=False):
    id: int
    param: int
    formula: str


class GameAffix(TypedDict, total=False):
    id: int
    magicType: int
    attributes: list[GameAttribute]
    desc: str
    prefix: str
    suffix: str


class GameItem(TypedDict, total=False):
    type: str
    name: str
    magicType: int
    set: str


class GameName(TypedDict):
    name: str


class GameSkill(TypedDict):
    id: int
    name: str


class PrimaryResource(TypedDict):
    type: int


class GameClass(TypedDict):
    name: str
    primaryResource: PrimaryResource


class UiStrings(TypedDict, total=False):
    damageType: dict[str, str]
    resourceType: dict[str, str]


class GameData(TypedDict, total=False):
    affixes: dict[str, GameAffix]
    attributes: dict[str, GameName]
    attributeDescriptions: dict[str, str]
    classes: dict[str, GameClass]
    items: dict[str, GameItem]
    itemSets: dict[str, GameName]
    paragonBoards: dict[str, GameName]
    paragonGlyphs: dict[str, GameName]
    skills: dict[str, GameSkill]
    uiStrings: UiStrings
