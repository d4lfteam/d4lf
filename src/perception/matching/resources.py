import logging
from typing import TYPE_CHECKING

import numpy as np

from src.settings import Template, get_ui_coordinates

if TYPE_CHECKING:
    from .models import TemplateReferences

LOGGER = logging.getLogger(__name__)


def process_template_refs(ref: TemplateReferences) -> list[Template]:
    templates: list[Template] = []
    catalog = None
    for template_ref in [ref] if isinstance(ref, (str, np.ndarray)) else ref:
        if isinstance(template_ref, np.ndarray):
            templates.append(Template.from_image(template_ref))
            continue
        if catalog is None:
            catalog = get_ui_coordinates().templates
        if (template := catalog.get(template_ref.lower())) is not None:
            templates.append(template)
        else:
            LOGGER.warning(f"Template not defined: {template_ref}")
    return templates


def named_roi(name: str) -> np.ndarray:
    region: np.ndarray = getattr(get_ui_coordinates().roi, name)
    return region
