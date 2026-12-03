from numpy import ndarray
from pydantic import BaseModel, InstanceOf

from src.settings.models.core import _IniBaseModel

type NpArray = InstanceOf[ndarray]


class HSVRangeModel(_IniBaseModel):
    h_s_v_min: NpArray
    h_s_v_max: NpArray

    def __getitem__(self, index: int) -> NpArray:
        return (self.h_s_v_min, self.h_s_v_max)[index]


class ColorsModel(_IniBaseModel):
    material_color: HSVRangeModel
    unique_gold: HSVRangeModel
    unusable_red: HSVRangeModel


class UiOffsetsModel(_IniBaseModel):
    find_bullet_points_width: int
    find_seperator_short_offset_top: int
    item_descr_line_height: int
    item_descr_off_bottom_edge: int
    item_descr_pad: int
    item_descr_width: int
    vendor_center_item_x: int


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
    tab_slots: NpArray
    vendor_menu_icon: NpArray
