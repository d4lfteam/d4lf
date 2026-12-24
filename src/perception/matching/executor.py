from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import TYPE_CHECKING

from .matcher import find_image_matches
from .resources import process_template_refs

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    import numpy as np

    from src.settings import Template

    from .config import SearchConfig
    from .models import ImageMatch


_POOL = ThreadPoolExecutor(max_workers=12, thread_name_prefix="Template")


def match_grayscale_regions(ref: str, regions: list[np.ndarray], threshold: float) -> list[bool]:
    templates = process_template_refs(ref)
    if not templates:
        return [False] * len(regions)

    def matches(region: np.ndarray) -> bool:
        return bool(
            find_image_matches(templates[0], region, None, use_grayscale=True, threshold=threshold, first_only=True)
        )

    return list(_POOL.map(matches, regions))


def _first_parallel(
    templates: list[Template], worker: Callable[[Template], list[ImageMatch]]
) -> list[list[ImageMatch]]:
    futures = [_POOL.submit(worker, template) for template in templates]
    pending = set(futures)
    while pending:
        done, pending = wait(pending, return_when=FIRST_COMPLETED)
        # A simultaneous completion has no meaningful completion order. Use template order for that tie.
        for template_index, future in enumerate(futures):
            if future in done and (template_matches := future.result()):
                for pending_future in pending:
                    pending_future.cancel()
                return [template_matches if index == template_index else [] for index in range(len(templates))]
    return [[] for _ in templates]


def find_matches_for_templates(
    templates: list[Template],
    img: np.ndarray,
    config: SearchConfig,
    resolved_roi: Sequence[int | float] | np.ndarray | None,
) -> Iterable[list[ImageMatch]]:
    def worker(template: Template) -> list[ImageMatch]:
        return find_image_matches(
            template, img, resolved_roi, config.use_grayscale, config.threshold, first_only=config.mode == "first"
        )

    if not config.use_parallel or len(templates) <= 1:
        return (worker(template) for template in templates)
    if config.mode == "first" and config.stop_condition is None:
        return _first_parallel(templates, worker)
    # Preserve template order while limiting speculative work when enough rows may be found early.
    return _POOL.map(worker, templates, buffersize=4 if config.stop_condition is not None else None)
