from numpy import ndarray
from pydantic import BaseModel, InstanceOf

from src.settings.models.core import _IniBaseModel

type NpArray = InstanceOf[ndarray]


class UiOffsetsModel(_IniBaseModel):
    find_bullet_points_width: int
    find_seperator_short_offset_top: int
    item_descr_line_height: int
    item_descr_off_bottom_edge: int
    item_descr_pad: int
    item_descr_width: int


class UiPosModel(_IniBaseModel):
    possible_centers: list[tuple[int, int]]
    window_dimensions: tuple[int, int]


class UiRoiModel(BaseModel):
    rel_descr_search_left: NpArray
    rel_descr_search_right: NpArray
    rel_fav_flag: NpArray
    slots_8x1: NpArray
    slots_3x11: NpArray
    slots_5x10: NpArray
    sort_icon: NpArray
    stash_menu_icon: NpArray
    tab_slots_6: NpArray
    tab_slots_7: NpArray
