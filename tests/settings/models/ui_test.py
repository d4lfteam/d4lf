import numpy as np

from src.settings.models.ui import UiRoiModel


def _roi() -> UiRoiModel:
    values = np.array([1, 2, 3, 4])
    return UiRoiModel(
        rel_descr_search_left=values,
        rel_descr_search_right=values,
        rel_fav_flag=values,
        slots_8x1=values,
        slots_3x11=values,
        slots_5x10=values,
        sort_icon=values,
        stash_menu_icon=values,
        tab_slots=values,
    )


def test_ui_models_keep_numpy_arrays() -> None:
    roi = _roi()
    assert np.array_equal(roi.rel_fav_flag, np.array([1, 2, 3, 4]))
