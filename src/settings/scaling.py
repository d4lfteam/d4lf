import logging

import cv2
import numpy as np

from src.settings.coordinates import POSITIONS, Template, load_templates
from src.settings.models.ui import UiOffsetsModel, UiPosModel, UiRoiModel
from src.singleton import singleton

LOGGER = logging.getLogger("d4lf")


class _ResTransformer:
    def __init__(self, resolution: str) -> None:
        width, height = map(int, resolution.split("x"))
        self.resolution = width, height
        self._scale_y = height / POSITIONS[0][1]
        self._scaled_width = int(self._scale_y * POSITIONS[0][0])
        self._black_bar = max(0, width - 3 * height) // 2
        self._right_offset = width - self._scaled_width - self._black_bar

    def _resize_image(self, src: np.ndarray | None) -> np.ndarray | None:
        if src is None:
            return None
        height, width = src.shape[:2]
        return cv2.resize(src=src, dsize=(int(width * self._scale_y), int(height * self._scale_y)))

    def _transform_array(self, value: np.ndarray, scale_only: bool = False) -> np.ndarray:
        new_value = value * self._scale_y
        if not scale_only:
            if new_value[0] > self._scaled_width / 2:
                new_value[0] += self._right_offset
            else:
                new_value[0] += self._black_bar
        return new_value.astype(int)

    def _transform_templates(self, templates: dict[str, Template]) -> dict[str, Template]:
        result = {}
        for key, value in templates.items():
            if key.endswith("_special"):
                result[key] = value
            else:
                result[key] = Template(
                    name=value.name,
                    img_bgr=self._resize_image(value.img_bgr),
                    img_gray=self._resize_image(value.img_gray),
                    alpha_mask=self._resize_image(value.alpha_mask),
                )
        return result

    def _transform_point(self, value: tuple[int, int]) -> tuple[int, int]:
        values = self._transform_array(value=np.array(value, dtype=int))
        return int(values[0]), int(values[1])

    def from_uhd(self) -> tuple[UiOffsetsModel, UiPosModel, UiRoiModel, dict[str, Template]]:
        _, offsets, pos, roi = POSITIONS
        scaled_offsets = UiOffsetsModel.model_validate({key: int(value * self._scale_y) for key, value in offsets})
        scaled_pos = UiPosModel(
            possible_centers=[self._transform_point(point) for point in pos.possible_centers],
            window_dimensions=self._transform_point(pos.window_dimensions),
        )
        scaled_roi = UiRoiModel.model_validate(
            {key: self._transform_array(value, scale_only=key.startswith("rel_")) for key, value in roi}
        )
        return scaled_offsets, scaled_pos, scaled_roi, self._transform_templates(load_templates())


class _ResManager:
    def __init__(self) -> None:
        self._current_resolution = "3840x2160"
        self.resolution, self.offsets, self.pos, self.roi = POSITIONS
        self.templates = load_templates()

    def set_resolution(self, res: str) -> None:
        if self._current_resolution == res:
            return
        LOGGER.info(f"Setting ui resolution to {res}")
        transform = _ResTransformer(res)
        self.offsets, self.pos, self.roi, self.templates = transform.from_uhd()
        self._current_resolution = res
        self.resolution = transform.resolution


ResManager = singleton(_ResManager)
type ResManagerType = _ResManager
