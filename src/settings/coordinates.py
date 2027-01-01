import logging
from threading import Lock

from src.singleton import singleton

type Point = tuple[int, int]
type Region = tuple[int, int, int, int]

LOGGER = logging.getLogger(__name__)
# All positions below were measured at this resolution.
REFERENCE = (3840, 2160)
TOOLTIP_WIDTH = 780
TOOLTIP_PADDING = 30
TOOLTIP_FOOTER = 104
ITEM_CENTERS = (
    (2994, 244),
    (2994, 432),
    (2994, 624),
    (2994, 810),
    (2994, 992),
    (2994, 1196),
    (3722, 428),
    (3722, 618),
    (3722, 808),
    (3614, 1220),
    (3730, 1220),
    (3304, 1218),
    (3416, 1218),
    # Charm slots
    (3127, 468),  # Top
    (3393, 615),  # Top-Right
    (3393, 911),  # Bottom-Right
    (3126, 1066),  # Bottom (Locked in screenshot)
    (2865, 915),  # Bottom-Left
    (2861, 622),  # Top-Left
    # Seal slot
    (3134, 778),
)
SCREEN_REGIONS = {
    "slots_8x1": (1178, 165, 125, 1462),
    "slots_3x11": (2536, 1444, 1214, 486),
    "slots_5x10": (92, 538, 1224, 972),
    "sort_icon": (2440, 1332, 126, 124),
    "stash_sort_icon": (107, 412, 126, 124),
    "tab_slots_6": (300, 284, 800, 102),
    "tab_slots_7": (240, 292, 930, 106),
}
# These are offsets from an item, so the position of the game on the screen does not apply.
RELATIVE_REGIONS = {
    "rel_descr_search_left": (-920, 0, 150, 1760),
    "rel_descr_search_right": (60, 0, 120, 1760),
    "rel_fav_flag": (8, 6, 16, 20),
}


class _UiCoordinates:
    def __init__(self) -> None:
        self.lock = Lock()
        self._scale_to(REFERENCE)

    def set_resolution(self, resolution: tuple[int, int]) -> None:
        if resolution != self.resolution:
            LOGGER.info("Setting ui resolution to %sx%s", *resolution)
            self._scale_to(resolution)

    def _scale_to(self, resolution: tuple[int, int]) -> None:
        width, height = resolution
        scale = height / REFERENCE[1]
        scaled_width = int(scale * REFERENCE[0])
        black_bar = max(0, width - 3 * height) // 2

        def place(x: int) -> int:
            # Menus stay attached to the left or right edge of the playable area.
            offset = width - scaled_width - black_bar if x * scale > scaled_width / 2 else black_bar
            return int(x * scale + offset)

        def scaled(values: Region) -> Region:
            x, y, w, h = values
            return int(x * scale), int(y * scale), int(w * scale), int(h * scale)

        item_centers: list[Point] = [(place(x), int(y * scale)) for x, y in ITEM_CENTERS]
        regions: dict[str, Region] = {name: scaled(region) for name, region in RELATIVE_REGIONS.items()}
        for name, region in SCREEN_REGIONS.items():
            regions[name] = place(region[0]), *scaled(region)[1:]

        with self.lock:
            self.right_edge = width - black_bar
            self.tooltip_width = int(TOOLTIP_WIDTH * scale)
            self.tooltip_padding = int(TOOLTIP_PADDING * scale)
            self.tooltip_footer = int(TOOLTIP_FOOTER * scale)
            self.item_centers = item_centers
            self.regions = regions
            self.resolution = resolution


UiCoordinates = singleton(_UiCoordinates)
type UiCoordinatesType = _UiCoordinates
