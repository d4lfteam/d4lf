import logging
from typing import TYPE_CHECKING

import cv2
import numpy as np

from src.perception.image import alpha_to_mask
from src.settings import Template, get_ui_coordinates

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .models import TemplateReferences

LOGGER = logging.getLogger(__name__)


def process_template_refs(ref: TemplateReferences) -> list[Template]:
    templates: list[Template] = []
    for template_ref in [ref] if isinstance(ref, (str, np.ndarray)) else ref:
        if isinstance(template_ref, np.ndarray):
            templates.append(
                Template(
                    img_bgr=template_ref,
                    img_gray=cv2.cvtColor(template_ref, cv2.COLOR_BGR2GRAY),
                    alpha_mask=alpha_to_mask(template_ref),
                )
            )
        elif (template := get_ui_coordinates().templates.get(template_ref.lower())) is not None:
            templates.append(template)
        else:
            LOGGER.warning(f"Template not defined: {template_ref}")
    return templates


def resolve_roi(roi: Sequence[int | float] | str | None) -> Sequence[int | float] | np.ndarray | None:
    if isinstance(roi, str):
        named_roi: np.ndarray = getattr(get_ui_coordinates().roi, roi)
        return named_roi
    return roi
