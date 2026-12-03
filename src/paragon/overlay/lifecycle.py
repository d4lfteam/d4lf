from typing import TYPE_CHECKING, cast

from src.paragon.data import _save_overlay_settings
from src.paragon.overlay.contracts import PARAGON_SLOT, ParagonOverlayContract

if TYPE_CHECKING:
    from src.paragon.overlay.controller import ParagonOverlay


class OverlayLifecycleMixin(ParagonOverlayContract):
    def close(self) -> None:
        try:
            self._config_loader.unregister_change_listener(self._config_listener)
            self._close_build_dropdown()
            self._close_settings_dropdown()
            self._persist_state()
            self.destroy()
        finally:
            # The overlay worker thread blocks until this fires, so it must run even if teardown fails.
            self._on_close()
            PARAGON_SLOT.clear(cast("ParagonOverlay", self))

    def _persist_state(self) -> None:
        build = self.builds[self.current_build_idx]
        _save_overlay_settings(
            {
                "cell_size": self._cfg.cell_size,
                # Persist both the stable build identity and numeric index so old
                # settings continue to restore sensibly.
                "profile": build["profile"],
                "build_name": build["name"],
                "build_idx": self.current_build_idx,
                "board_idx": self.selected_board_idx,
                "grid_x": self.grid_x,
                "grid_y": self.grid_y,
                "is_collapsed": self._cfg.is_collapsed,
                "cell_size_collapsed": self._cfg.cell_size_collapsed,
                "grid_x_collapsed": self.grid_x_collapsed,
                "grid_y_collapsed": self.grid_y_collapsed,
                "grid_locked": self._cfg.grid_locked,
                "gold_frames": self._cfg.gold_frames,
            }
        )
