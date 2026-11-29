"""Execute template matching workers serially or on a thread pool."""

from concurrent.futures import FIRST_COMPLETED, Executor, ThreadPoolExecutor, wait
from typing import TYPE_CHECKING

from .matcher import find_image_matches

if TYPE_CHECKING:
    from collections.abc import Callable

    import numpy as np

    from src.settings import Template

    from .config import SearchConfig
    from .models import ImageMatch


def _run_parallel(
    templates: list[Template], worker: Callable[[Template], list[ImageMatch]], first_only: bool, executor: Executor
) -> list[list[ImageMatch]]:
    futures = [executor.submit(worker, template) for template in templates]
    if not first_only:
        # Reading futures in template order makes stop conditions deterministic even when workers finish out of order.
        return [future.result() for future in futures]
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
    resolved_roi: list[float] | None,
    resolved_color_match: list[np.ndarray] | None,
) -> list[list[ImageMatch]]:
    """Find matches for each template, in template order."""

    def worker(template: Template) -> list[ImageMatch]:
        return find_image_matches(
            template, img, resolved_roi, resolved_color_match, config.use_grayscale, config.threshold
        )

    if not config.use_parallel or len(templates) <= 1:
        return [worker(template) for template in templates]
    executor = ThreadPoolExecutor(max_workers=min(32, len(templates)))
    try:
        return _run_parallel(templates, worker, config.mode == "first" and config.stop_condition is None, executor)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
