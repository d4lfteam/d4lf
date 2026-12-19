from dataclasses import dataclass
from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.type_aliases import JsonObject

if TYPE_CHECKING:
    from src.settings.models.core import (
        AspectFilterType,
        BrowserType,
        CosmeticFilterType,
        LogLevels,
        MoveItemsType,
        ThemeType,
        UnfilteredUniquesType,
        VisionModeType,
    )


type SettingValue = (
    bool
    | int
    | float
    | str
    | list[int]
    | list[str]
    | list[MoveItemsType]
    | tuple[int, int]
    | AspectFilterType
    | BrowserType
    | CosmeticFilterType
    | LogLevels
    | ThemeType
    | UnfilteredUniquesType
    | VisionModeType
    | None
)
type SettingInput = SettingValue | JsonObject


BGRA_CHANNEL_COUNT = 4


@dataclass
class Template:
    name: str = ""
    img_bgr: np.ndarray | None = None
    img_gray: np.ndarray | None = None
    alpha_mask: np.ndarray | None = None

    @classmethod
    def from_image(cls, image: np.ndarray, name: str = "") -> Template:
        mask = None
        if image.shape[2] == BGRA_CHANNEL_COUNT and np.min(image[:, :, 3]) == 0:
            _, mask = cv2.threshold(image[:, :, 3], 1, 255, cv2.THRESH_BINARY)
        return cls(
            name=name,
            img_bgr=cv2.cvtColor(image, cv2.COLOR_BGRA2BGR),
            img_gray=cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY),
            alpha_mask=mask,
        )
