from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.perception.matching.models import ImageMatch

if TYPE_CHECKING:
    from collections.abc import Sequence

    from src.settings import Template


def get_cv_result(
    template: Template,
    inp_img: np.ndarray,
    roi: Sequence[int | float] | np.ndarray | None = None,
    use_grayscale: bool = False,
) -> tuple[np.ndarray | None, np.ndarray, list[int]]:
    # Keep capture and debug writes at the call site so matching can run on a supplied frame.
    template_img = template.img_gray if use_grayscale else template.img_bgr
    if template_img is None:
        msg = f"Template {template.name} has no image"
        raise ValueError(msg)

    resolved_roi = [0, 0, inp_img.shape[1], inp_img.shape[0]] if roi is None else [max(0, int(value)) for value in roi]
    rx, ry, rw, rh = resolved_roi
    img = inp_img[ry : ry + rh, rx : rx + rw]
    if img.shape[0] <= template_img.shape[0] or img.shape[1] <= template_img.shape[1]:
        return None, template_img, resolved_roi
    if use_grayscale and img.ndim != template_img.ndim:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    elif not use_grayscale:
        img = img[:, :, :3]
    result = cv2.matchTemplate(img, template_img, cv2.TM_CCOEFF_NORMED, mask=template.alpha_mask)
    if template.alpha_mask is not None:
        result[~np.isfinite(result)] = 0
    return result, template_img, resolved_roi


def find_image_matches(
    template: Template,
    inp_img: np.ndarray,
    roi: Sequence[int | float] | np.ndarray | None,
    use_grayscale: bool,
    threshold: float,
    *,
    first_only: bool = False,
) -> list[ImageMatch]:
    res, template_img, resolved_roi = get_cv_result(template, inp_img, roi, use_grayscale)
    matches: list[ImageMatch] = []
    while res is not None:
        _, max_value, _, max_position = cv2.minMaxLoc(res)
        if max_value < threshold:
            break
        region = (
            int(max_position[0] + resolved_roi[0]),
            int(max_position[1] + resolved_roi[1]),
            int(template_img.shape[1]),
            int(template_img.shape[0]),
        )
        matches.append(ImageMatch(region=region, score=float(max_value)))
        if first_only:
            break
        cv2.rectangle(
            res,
            (max_position[0] - template_img.shape[1] // 2, max_position[1] - template_img.shape[0] // 2),
            (max_position[0] + template_img.shape[1], max_position[1] + template_img.shape[0]),
            (0, 0, 0),
            -1,
        )
    return matches
