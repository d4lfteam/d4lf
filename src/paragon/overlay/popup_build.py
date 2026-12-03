import tkinter as tk
from typing import TYPE_CHECKING

from src.paragon.overlay.contracts import BuildRow, ParagonOverlayContract
from src.paragon.overlay.helpers import tk_btn, tk_lbl
from src.paragon.overlay.theme import (
    CARD_BG,
    FS_BUILDS_MENU,
    FS_HINT,
    FS_SETTINGS_ICON,
    FS_SETTINGS_LABEL,
    FS_ZOOM_BTN,
    GOLD,
    MUTED,
    SELECT_BG,
    TEXT,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.paragon.overlay.contracts import TkOption


class OverlayPopupBuildMixin(ParagonOverlayContract):
    def _build_build_popup(self, host: tk.Misc) -> None:
        scale = self._cfg.ui_scale
        c = tk.Frame(host, bg=CARD_BG, padx=int(12 * scale), pady=int(10 * scale))
        c.pack(fill="both", expand=True)
        max_h = int(360 * scale)

        cv = tk.Canvas(c, bg=CARD_BG, highlightthickness=0, bd=0, height=max_h)
        cv.pack(side="left", fill="both", expand=True)
        sb = tk.Scrollbar(c, orient="vertical", command=cv.yview)
        sb.pack(side="right", fill="y")
        cv.configure(yscrollcommand=sb.set)
        lf = tk.Frame(cv, bg=CARD_BG)
        wid = cv.create_window((0, 0), window=lf, anchor="nw")
        lf.bind("<Configure>", lambda *_: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=int(e.width)))

        def _select_and_close(idx: int) -> None:
            self._select_build(idx)
            self._close_build_dropdown()

        grps: dict[str, list[tuple[int, BuildRow]]] = {}
        for i, b in enumerate(self.builds):
            grps.setdefault(b["profile"], []).append((i, b))
        mul = len(grps) > 1

        for p in sorted(grps):
            if mul:
                tk_lbl(
                    lf,
                    text=p,
                    fg=MUTED,
                    font=("Segoe UI", int(FS_BUILDS_MENU * scale), "bold"),
                    anchor="w",
                    padx=int(6 * scale),
                    pady=int(6 * scale),
                ).pack(fill="x", pady=(int(4 * scale), int(2 * scale)))
            for i, b in grps[p]:
                act = i == self.current_build_idx
                tk_btn(
                    lf,
                    text=b["name"],
                    cmd=lambda idx=i: _select_and_close(idx),
                    bg=SELECT_BG if act else CARD_BG,
                    fg=GOLD if act else TEXT,
                    anchor="w",
                    padx=int(10 * scale),
                    pady=int(6 * scale),
                    font=("Segoe UI", int(FS_BUILDS_MENU * scale), "bold" if act else "normal"),
                ).pack(fill="x", pady=int(2 * scale))
            if mul:
                tk.Frame(lf, bg=MUTED, height=1).pack(fill="x", pady=int(6 * scale))

        host.update_idletasks()
        cv.configure(height=min(max_h, max(int(120 * scale), lf.winfo_reqheight())))

    def _build_settings_popup(self, host: tk.Frame) -> Callable[[], None]:
        s = self._cfg.ui_scale
        c = tk.Frame(host, bg=CARD_BG, padx=int(14 * s), pady=int(10 * s))
        c.pack(fill="both", expand=True)
        imgs = self._lock_img_cache
        icon_font = ("Segoe UI", int(FS_SETTINGS_ICON * s), "bold")

        def _run_and_refresh(action: Callable[[], None]) -> Callable[[], None]:
            def _run() -> None:
                action()
                _ref()

            return _run

        def _row(
            lbl_txt: str, cmd: Callable[[], None], text: str = "", **btn_opts: TkOption
        ) -> tuple[tk.Button, tk.Label]:
            r = tk.Frame(c, bg=CARD_BG)
            r.pack(fill="x", pady=int(3 * s))
            b = tk_btn(r, text, cmd, padx=int(6 * s), pady=int(4 * s), **btn_opts)
            b.pack(side="left")
            lbl = tk_lbl(r, text=lbl_txt, font=("Segoe UI", int(FS_SETTINGS_LABEL * s)), anchor="w")
            lbl.pack(side="left", padx=(int(8 * s), int(24 * s)))
            return b, lbl

        btn_lock, lbl_lock = _row(
            "Grid locked", _run_and_refresh(self._toggle_grid_lock), image=imgs[self._cfg.grid_locked]
        )
        btn_gold, lbl_gold = _row("Golden frames", _run_and_refresh(self._toggle_gold_frames), text="★", font=icon_font)
        _row("Reload profiles", self._reload_profiles, text="↻", font=icon_font)
        _row("Reset grid defaults", _run_and_refresh(self._reset_grid_defaults), text="↺", font=icon_font)

        tk.Frame(c, bg=MUTED, height=1).pack(fill="x", pady=int(6 * s))

        zr = tk.Frame(c, bg=CARD_BG)
        zr.pack(fill="x", pady=int(3 * s))

        def _zoom_btn(text: str, delta: int) -> tk.Button:
            b = tk_btn(
                zr,
                text=text,
                cmd=_run_and_refresh(lambda: self._zoom_grid(delta)),
                font=("Segoe UI", int(FS_ZOOM_BTN * s), "bold"),
                padx=int(8 * s),
                pady=int(2 * s),
            )
            b.pack(side="left")
            return b

        btn_zm = _zoom_btn("-", -1)
        lbl_cell = tk_lbl(zr, font=("Segoe UI", int(FS_SETTINGS_LABEL * s), "bold"), width=5, anchor="center")
        lbl_cell.pack(side="left")
        btn_zp = _zoom_btn("+", 1)
        tk_lbl(zr, text="Grid Zoom", fg=MUTED, font=("Segoe UI", int(FS_SETTINGS_LABEL * s)), anchor="w").pack(
            side="left", padx=(int(8 * s), 0)
        )

        tk.Frame(c, bg=MUTED, height=1).pack(fill="x", pady=int(4 * s))

        dp = tk.Frame(c, bg=CARD_BG)
        dp.pack(anchor="w", pady=(int(2 * s), int(2 * s)))
        dc = tk.Frame(dp, bg=CARD_BG)
        dc.pack(side="left")
        sp = int(30 * s)

        def _spacer(row: tk.Frame) -> None:
            tk.Frame(row, bg=CARD_BG, width=sp, height=1).pack(side="left")

        def _arrow(row: tk.Frame, text: str, dx: int, dy: int) -> tk.Button:
            b = tk_btn(
                row,
                text=text,
                cmd=_run_and_refresh(lambda: self._move_grid(dx, dy)),
                font=icon_font,
                width=2,
                pady=int(2 * s),
            )
            b.pack(side="left", padx=1, pady=1)
            return b

        r0, r1, r2 = (tk.Frame(dc, bg=CARD_BG) for _ in range(3))
        for r in (r0, r1, r2):
            r.pack()
        _spacer(r0)
        btn_up = _arrow(r0, "↑", 0, -1)
        _spacer(r0)
        btn_left = _arrow(r1, "←", -1, 0)
        _spacer(r1)
        btn_right = _arrow(r1, "→", 1, 0)
        _spacer(r2)
        btn_down = _arrow(r2, "↓", 0, 1)
        _spacer(r2)
        lockable = (btn_zm, btn_zp, btn_up, btn_left, btn_right, btn_down)

        tk_lbl(dp, text="Move\nGrid", fg=MUTED, font=("Segoe UI", int(FS_HINT * s)), anchor="w", justify="left").pack(
            side="left", padx=(int(8 * s), 0)
        )
        tk.Frame(c, bg=MUTED, height=1).pack(fill="x", pady=int(6 * s))
        tk_lbl(
            c,
            text="• Drag frame to move grid\n• D-Pad ↑ ↓ ← → moves grid per click\n• Use - + buttons to zoom\n• Use ★ to make all frames golden\n• Use ↺ to reset to default size/position\n• Use 🔓 to unlock/lock grid",
            fg=MUTED,
            font=("Segoe UI", int(FS_HINT * s)),
            anchor="w",
            justify="left",
            padx=int(4 * s),
            pady=int(6 * s),
        ).pack(fill="x")

        def _ref() -> None:
            lk, gd = self._cfg.grid_locked, self._cfg.gold_frames
            btn_lock.configure(image=imgs[lk])
            lbl_lock.configure(text="Grid locked" if lk else "Grid unlocked", fg=GOLD if lk else TEXT)
            btn_gold.configure(fg=GOLD if gd else TEXT)
            lbl_gold.configure(text="Golden frames (on)" if gd else "Golden frames (off)", fg=GOLD if gd else TEXT)
            for b in lockable:
                b.configure({"state": tk.DISABLED if lk else tk.NORMAL, "fg": MUTED if lk else TEXT})
            cell_size = self._cfg.cell_size_collapsed if self._cfg.is_collapsed else self._cfg.cell_size
            lbl_cell.configure(text=f"{cell_size}px", fg=MUTED if lk else TEXT)

        return _ref
