from src.desktop import call_on_ui_thread, get_root, post_to_ui_thread
from src.overlay.statistics import StatsSnapshot, subscribe_stats, unsubscribe_stats
from src.overlay.widget.shared import BOSS_TIMER_SLOT
from src.overlay.widget.widget import BossTimerOverlay


def open_overlay() -> None:
    def create() -> None:
        if BOSS_TIMER_SLOT.get() is None:
            BOSS_TIMER_SLOT.set(BossTimerOverlay(get_root(), on_closed=_forget))
            subscribe_stats(update_stats)

    # Creation is serialized on the UI thread, so concurrent requests can't create two overlays.
    call_on_ui_thread(create)


def request_close() -> None:
    if (overlay := BOSS_TIMER_SLOT.get()) is not None:
        call_on_ui_thread(overlay.destroy)


def is_open() -> bool:
    return BOSS_TIMER_SLOT.is_open()


def _forget(overlay: BossTimerOverlay) -> None:
    if BOSS_TIMER_SLOT.get() is overlay:
        BOSS_TIMER_SLOT.clear()
        unsubscribe_stats(update_stats)


def update_stats(snapshot: StatsSnapshot) -> None:
    # Posting instead of blocking: stats resets are triggered from the UI thread itself.
    if (overlay := BOSS_TIMER_SLOT.get()) is not None:
        post_to_ui_thread(lambda: overlay.update_stats(snapshot))
