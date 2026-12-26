import sys
import tkinter as tk

from src.desktop import is_alive
from src.paragon.data import _format_build_display_name, format_board_display_text
from src.paragon.overlay.contracts import ParagonOverlayContract
from src.paragon.overlay.helpers import tk_lbl
from src.paragon.overlay.theme import CARD_BG, FS_BOARD_CARD, FS_GRID_COLOR, GOLD, SELECT_BG, TEXT, TRANSPARENT_KEY
from src.paragon.transform import GRID, nodes_to_grid
from src.perception import game_window_roi

if sys.platform == "win32":
    import win32con
    import win32gui


class OverlayGridMixin(ParagonOverlayContract):
    def _update_board_selection(self) -> None:
        for i, card in enumerate(self.board_container.winfo_children()):
            bg, fg = (SELECT_BG, GOLD) if i == self.selected_board_idx else (CARD_BG, TEXT)
            card.configure({"bg": bg})
            for child in card.winfo_children():
                child.configure({"bg": bg, "fg": fg})

    def _select_board_card(self, idx: int) -> None:
        self.selected_board_idx = idx
        self._update_board_selection()
        self.redraw()
        self._persist_state()

    def _toggle_collapsed_mode(self) -> None:
        self._cfg.is_collapsed = not self._cfg.is_collapsed
        self.lbl_mode.config(text="Compact View" if self._cfg.is_collapsed else "Full View")
        self.btn_view_switch.config(text="⤢" if self._cfg.is_collapsed else "⤡")
        self.redraw()
        self._persist_state()

    def _refresh_lists(self) -> None:
        for w in self.board_container.winfo_children():
            w.destroy()

        self.lbl_title.config(text=_format_build_display_name(self.builds[self.current_build_idx]["name"]))
        acc = self._accent_frame_color()

        for idx, bd in enumerate(self.boards):
            bg, fg = (SELECT_BG, GOLD) if idx == self.selected_board_idx else (CARD_BG, TEXT)
            c = tk.Frame(
                self.board_container,
                bg=bg,
                highlightthickness=self._accent_frame_thickness(),
                highlightbackground=acc,
                highlightcolor=acc,
            )
            c.pack(fill="x", pady=8)
            lbl = tk_lbl(
                c,
                text=format_board_display_text(bd),
                fg=fg,
                bg=bg,
                anchor="w",
                font=("Segoe UI", int(FS_BOARD_CARD * self._cfg.ui_scale), "bold"),
                wraplength=max(200, self._cfg.panel_w - 40),
                justify="left",
            )
            lbl.pack(fill="both", expand=True, padx=14, pady=16)
            lbl.bind("<Button-1>", lambda _e, i=idx: self._select_board_card(i))
            c.bind("<Button-1>", lambda _e, i=idx: self._select_board_card(i))

        self._apply_accent_frames()
        self.btn_build_menu.config(state=(tk.NORMAL if len(self.builds) > 1 else tk.DISABLED))

    def _on_boards_mousewheel(self, e: tk.Event) -> None:
        self.boards_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _move_grid(self, dx: int, dy: int) -> None:
        if self._cfg.grid_locked:
            return
        if self._cfg.is_collapsed:
            self.grid_x_collapsed += dx
            self.grid_y_collapsed += dy
        else:
            self.grid_x += dx
            self.grid_y += dy
        self._translate(dx, dy)
        self._persist_state()

    def _zoom_grid(self, delta: int) -> None:
        if self._cfg.grid_locked:
            return
        if self._cfg.is_collapsed:
            self._cfg.cell_size_collapsed = max(8, min(50, self._cfg.cell_size_collapsed + delta))
        else:
            self._cfg.cell_size = max(10, min(80, self._cfg.cell_size + delta))
        self.redraw()
        self._persist_state()

    def _on_grid_drag_start(self, e: tk.Event) -> None:
        self.focus_set()
        self._dragging_grid = False
        if self._cfg.grid_locked or self._border_rect is None:
            return
        x1, y1, x2, y2 = self._border_rect
        g, x, y = self._border_grab, e.x, e.y
        if (
            not (x1 - g <= x <= x2 + g and y1 - g <= y <= y2 + g)
            or min(abs(x - x1), abs(x - x2), abs(y - y1), abs(y - y2)) > g
        ):
            return

        self._dragging_grid, self._drag_start_xy = True, (e.x_root, e.y_root)
        self._drag_start_grid = (
            (self.grid_x_collapsed, self.grid_y_collapsed) if self._cfg.is_collapsed else (self.grid_x, self.grid_y)
        )

    def _on_grid_drag_move(self, e: tk.Event) -> None:
        if not self._dragging_grid:
            return
        x = self._drag_start_grid[0] + e.x_root - self._drag_start_xy[0]
        y = self._drag_start_grid[1] + e.y_root - self._drag_start_xy[1]
        if self._cfg.is_collapsed:
            dx, dy = x - self.grid_x_collapsed, y - self.grid_y_collapsed
            self.grid_x_collapsed, self.grid_y_collapsed = x, y
        else:
            dx, dy = x - self.grid_x, y - self.grid_y
            self.grid_x, self.grid_y = x, y
        self._translate(dx, dy)

    def _translate(self, dx: int, dy: int) -> None:
        self.canvas.move("all", dx, dy)
        if self._border_rect is not None:
            left, top, right, bottom = self._border_rect
            self._border_rect = left + dx, top + dy, right + dx, bottom + dy

    def _on_grid_drag_end(self, _: tk.Event) -> None:
        if self._dragging_grid:
            self._dragging_grid = False
            self._persist_state()

    def _set_click_through(self, *, enabled: bool) -> None:
        if sys.platform != "win32":
            return
        hwnd = win32gui.GetAncestor(self.winfo_id(), win32con.GA_ROOT)
        styles = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        new_styles = styles | win32con.WS_EX_TRANSPARENT if enabled else styles & ~win32con.WS_EX_TRANSPARENT
        if new_styles != styles:
            win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_styles)
            win32gui.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                0,
                0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED,
            )

    def _update_click_through(self) -> None:
        if not self._cfg.grid_locked:
            self._set_click_through(enabled=False)
            return
        if not self.winfo_viewable():
            return

        px, py = self.winfo_pointerxy()
        rx, ry = self.winfo_rootx(), self.winfo_rooty()
        over_panel = rx <= px < rx + self._cfg.panel_w and ry <= py < ry + self.winfo_height()
        popup_active = is_alive(self._settings_popup, mapped=True) or is_alive(self._build_popup, mapped=True)
        self._set_click_through(enabled=not (over_panel or popup_active))

    def _poll_click_through(self) -> None:
        if is_alive(self):
            self.after(100, self._poll_click_through)
            self._update_click_through()

    def _get_resolution(self) -> tuple[int, ...]:
        return self._res.resolution

    def _get_cam_roi(self) -> tuple[int, int, int, int] | None:
        r = game_window_roi()
        return (r["left"], r["top"], r["width"], r["height"]) if r["width"] > 0 else None

    def _apply_geometry(self) -> None:
        self._close_build_dropdown()
        rx, ry, rw, rh = self._get_cam_roi() or (0, 0, *self._get_resolution())
        self.geometry(f"{rw}x{rh}+{rx}+{ry}")
        self.canvas.config(width=rw, height=rh)

    def redraw(self) -> None:
        self.canvas.delete("all")
        if not self.boards:
            return

        grid, acc = nodes_to_grid(self.boards[self.selected_board_idx].nodes), self._accent_frame_color()
        self._apply_accent_frames()

        cs = self._cfg.cell_size_collapsed if self._cfg.is_collapsed else self._cfg.cell_size
        gx, gy = (
            (self.grid_x_collapsed, self.grid_y_collapsed) if self._cfg.is_collapsed else (self.grid_x, self.grid_y)
        )

        gpx, bw = GRID * cs, self._grid_frame_thickness()
        bp = max(2, bw)

        self.canvas.create_rectangle(gx - bp, gy - bp, gx + gpx + bp, gy + gpx + bp, outline=acc, width=bw)
        self._border_rect = (gx - bp, gy - bp, gx + gpx + bp, gy + gpx + bp)
        self._border_grab = max(12, (bw * 2) + 2)

        for i in range(GRID + 1):
            p = i * cs
            self.canvas.create_line(gx, gy + p, gx + gpx, gy + p, fill=FS_GRID_COLOR, width=1)
            self.canvas.create_line(gx + p, gy, gx + p, gy + gpx, fill=FS_GRID_COLOR, width=1)

        ins, ow = max(2, cs // 4), max(2, cs // 10)
        for y in range(GRID):
            for x in range(GRID):
                if grid[y][x]:
                    self.canvas.create_rectangle(
                        gx + x * cs + ins,
                        gy + y * cs + ins,
                        gx + (x + 1) * cs - ins,
                        gy + (y + 1) * cs - ins,
                        fill=TRANSPARENT_KEY,
                        outline=acc,
                        width=ow,
                    )
