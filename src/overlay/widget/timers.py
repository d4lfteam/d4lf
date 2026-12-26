import threading
import time
from datetime import UTC, datetime, timedelta

import httpx2

from src.automation import is_self_foreground, is_window_foreground
from src.loot import get_filter_colors
from src.overlay.settings import load_settings as load_info_settings
from src.overlay.settings import save_settings as save_info_settings
from src.overlay.settings import scan_revision
from src.overlay.statistics import SessionStats, StatsSnapshot
from src.overlay.tracking import InventoryExpTracker
from src.overlay.widget.shared import LOGGER, PROGRESS_YELLOW, TEXT, WARNING_ORANGE, BossTimerContract

FOCUS_HYSTERESIS_SECONDS = 0.75
ACTIVE_PHASE_SECONDS = 3300
WB_INTERVAL = timedelta(hours=3.5)
LEGION_INTERVAL = timedelta(minutes=25)
LEGION_REFERENCE = datetime(2024, 1, 1, tzinfo=UTC)


def _fmt(remaining: timedelta) -> str:
    return str(remaining).split(".")[0]


def _next_occurrence(reference: datetime, interval: timedelta, now: datetime) -> datetime:
    return reference + ((now - reference) // interval + 1) * interval


class _OverlayTimers(BossTimerContract):
    _scan_revision = 0

    def _auto_sync(self) -> None:
        threading.Thread(target=self._fetch_schedule, daemon=True).start()

    def _fetch_schedule(self) -> None:
        try:
            with httpx2.Client(timeout=10) as client:
                response = client.get("https://helltides.com/api/schedule")
            response.raise_for_status()
            data = response.json()
            now = datetime.now(UTC)

            world_bosses = [(datetime.fromisoformat(wb["startTime"]), wb["boss"]) for wb in data.get("world_boss", [])]
            if upcoming_wb := [wb for wb in world_bosses if wb[0] > now]:
                self.synced_wb = min(upcoming_wb)
                self.settings.wb_reference, self.settings.next_boss_name = self.synced_wb
                save_info_settings(self.settings, "wb_reference", "next_boss_name")
                LOGGER.info(f"Auto-synced World Boss: {self.synced_wb[1]} at {self.synced_wb[0]}")

            legions = [datetime.fromisoformat(legion["startTime"]) for legion in data.get("legion", [])]
            if upcoming_legions := [dt for dt in legions if dt > now]:
                self.synced_legion = min(upcoming_legions)
                LOGGER.info(f"Auto-synced Legion: {self.synced_legion}")

            helltides = [datetime.fromisoformat(ht["startTime"]) for ht in data.get("helltide", [])]
            if latest_start := max((dt for dt in helltides if dt <= now), default=None) or min(helltides, default=None):
                self.synced_helltide = latest_start
                LOGGER.info(f"Auto-synced Helltide: {latest_start}")
        except (httpx2.HTTPError, KeyError, TypeError, ValueError) as e:
            LOGGER.error(f"Failed to auto-sync from helltides.com: {e}")

    def _update_timers(self) -> None:
        is_interacting = self._is_dragging or self._settings_popup is not None or is_self_foreground()

        is_fgrnd = is_window_foreground(self._win_spec) or is_interacting
        now_ts = time.time()
        if is_fgrnd:
            self._last_focus_time = now_ts

        # Keep the overlay visible briefly after focus loss to prevent a flash when releasing it.
        should_be_visible = is_fgrnd or (now_ts - self._last_focus_time < FOCUS_HYSTERESIS_SECONDS)

        if should_be_visible and self.state() == "withdrawn":
            self.deiconify()
        elif not should_be_visible and self.state() != "withdrawn":
            self.withdraw()

        if not should_be_visible:
            self._timer_id = self.after(500, self._update_timers)
            return

        now = datetime.now(UTC)
        self._flash_toggle = not self._flash_toggle
        matched = get_filter_colors().matched

        def flash_color(remaining: timedelta, base_color: str, threshold: int = 300) -> str:
            if 0 < remaining.total_seconds() < threshold:
                return WARNING_ORANGE if self._flash_toggle else TEXT
            return base_color

        if self.synced_wb is not None and self.synced_wb[0] > now:
            wb_remaining = self.synced_wb[0] - now
        else:
            wb_remaining = _next_occurrence(self.settings.wb_reference, WB_INTERVAL, now) - now
        self.wb_timer.config(text=_fmt(wb_remaining), fg=flash_color(wb_remaining, matched))

        if self.synced_legion is not None and self.synced_legion > now:
            legion_remaining = self.synced_legion - now
        else:
            legion_remaining = _next_occurrence(LEGION_REFERENCE, LEGION_INTERVAL, now) - now
        self.legion_timer.config(text=_fmt(legion_remaining), fg=flash_color(legion_remaining, matched))

        # Diablo 4 Helltides cycle every hour: 55 minutes active, 5 minutes break.
        ht_ref = self.synced_helltide or now.replace(minute=0, second=0, microsecond=0)
        diff = (now - ht_ref).total_seconds()
        if diff < 0:
            ht_rem, ht_color, ht_threshold = ht_ref - now, matched, 60
        elif (cycle_pos := diff % 3600) < ACTIVE_PHASE_SECONDS:
            ht_rem, ht_color, ht_threshold = timedelta(seconds=int(3300 - cycle_pos)), PROGRESS_YELLOW, 300
        else:
            ht_rem, ht_color, ht_threshold = timedelta(seconds=int(3600 - cycle_pos)), matched, 60
        self.ht_timer.config(text=_fmt(ht_rem), fg=flash_color(ht_rem, ht_color, ht_threshold))

        self.next_scan_value_label.config(text=self._next_scan_text())
        self._timer_id = self.after(250, self._update_timers)

    def _next_scan_text(self) -> str:
        revision = scan_revision()
        if self._scan_revision != revision:
            updated = load_info_settings()
            self.settings.check_exp_on_inventory_open = updated.check_exp_on_inventory_open
            self.settings.exp_age_before_refresh = updated.exp_age_before_refresh
            self._scan_revision = revision
        info_conf = self.settings
        if not info_conf.check_exp_on_inventory_open:
            return "Off"
        if info_conf.exp_age_before_refresh == -1:
            return "Never"
        if SessionStats().last_exp is None:
            return "Ready"
        remaining = info_conf.exp_age_before_refresh * 60 - (time.time() - InventoryExpTracker().last_hover_time)
        if remaining <= 0:
            return "Ready"
        m, s = divmod(int(remaining), 60)
        return f"{m}m {s}s" if m > 0 else f"{s}s"

    def update_stats(self, snapshot: StatsSnapshot) -> None:
        # Stats arrive from the publisher thread and can land after the overlay was closed.
        if self._closing:
            return
        initialized_before = (self._gold_initialized, self._exp_initialized)
        if self.settings.capture_gold_stats:
            if snapshot.gph is not None:
                self.gph_value_label.config(text=f"{snapshot.gph:,}")
                self._gold_initialized = True
            if snapshot.total_gained is not None:
                self.total_gained_value_label.config(text=f"{snapshot.total_gained:,}")
                self._gold_initialized = True
        if self.settings.capture_exp_stats:
            if snapshot.eph is not None:
                self.eph_value_label.config(text=f"{snapshot.eph:,}")
                self._exp_initialized = True
            if snapshot.total_exp is not None:
                self.total_exp_value_label.config(text=f"{snapshot.total_exp:,}")
                self._exp_initialized = True
            if snapshot.t2l is not None:
                self.t2l_value_label.config(text=snapshot.t2l)

        if (self._gold_initialized, self._exp_initialized) != initialized_before:
            self._repack()
            self.update_idletasks()
