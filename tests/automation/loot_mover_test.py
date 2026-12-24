import pytest

from src.automation import loot_mover as mover
from src.automation.inventory import ItemSlot
from src.automation.loot_mover import State, Transfer
from src.settings import MoveItemsType, get_settings

A, B, C = (10, 10), (20, 10), (30, 10)
X, Y = (100, 10), (110, 10)
FAV = MoveItemsType.favorites
JUNK = MoveItemsType.junk
PLAIN = MoveItemsType.unmarked


@pytest.fixture
def transfer(mocker):
    clock = mocker.patch.object(mover, "time")
    clock.monotonic.return_value = 0.0

    def advance(seconds):
        clock.monotonic.return_value += seconds

    clock.sleep.side_effect = advance
    session = Transfer(deposit=True)
    mocker.patch.object(session, "foreground", return_value=True)
    mocker.patch.object(session.stash, "active_tab", return_value=2)
    mocker.patch.object(session.stash, "is_open", return_value=True)
    mocker.patch.object(session.stash, "switch_to_tab", return_value=True)
    mocker.patch.object(mover, "Mouse")
    return session


def test_requires_open_stash(transfer):
    transfer.stash.is_open.return_value = False
    transfer.run()
    transfer.stash.switch_to_tab.assert_not_called()


def test_no_eligible_items_does_not_change_tabs(transfer, mocker):
    mocker.patch.object(transfer.source, "scan", return_value=[])
    transfer.run()
    transfer.stash.switch_to_tab.assert_not_called()


def test_move_to_stash_respects_marks_and_tab_capacity(transfer, mocker):
    general = get_settings().general
    mocker.patch.object(general, "move_to_stash_item_type", [FAV])
    mocker.patch.object(general, "check_chest_tabs", [2, 4])
    mocker.patch.object(transfer.source, "scan", return_value=[ItemSlot(A, is_fav=True)])
    full = State({A: FAV, B: JUNK, C: PLAIN}, set())
    available = State(full.source, {X})
    done = State({B: JUNK, C: PLAIN}, set())
    mocker.patch.object(transfer, "observe", side_effect=[full, available])
    batch = mocker.patch.object(transfer, "batch", return_value=done)
    transfer.run()
    assert transfer.stash.switch_to_tab.call_args_list == [mocker.call(2), mocker.call(4)]
    batch.assert_called_once_with(4, available, [A])


def test_withdraw_stops_at_inventory_capacity(mocker):
    session = Transfer(deposit=False)
    mocker.patch.object(session, "foreground", return_value=True)
    mocker.patch.object(session.stash, "is_open", return_value=True)
    switch = mocker.patch.object(session.stash, "switch_to_tab", return_value=True)
    general = get_settings().general
    mocker.patch.object(general, "move_to_inv_item_type", [JUNK])
    mocker.patch.object(general, "check_chest_tabs", [2, 4])
    before = State({A: FAV, B: JUNK, C: JUNK}, {X})
    mocker.patch.object(session.destination, "scan")
    session.destination.empty = {X}
    mocker.patch.object(session, "observe", return_value=before)
    batch = mocker.patch.object(session, "batch", return_value=State({A: FAV, C: JUNK}, set()))
    session.run()
    switch.assert_called_once_with(2)
    batch.assert_called_once_with(2, before, [B])


def test_reads_marks_and_capacity(transfer, mocker):
    mocker.patch.object(
        transfer.source, "scan", return_value=[ItemSlot(A, is_fav=True), ItemSlot(B, is_junk=True), ItemSlot(C)]
    )
    mocker.patch.object(transfer.destination, "scan")
    transfer.destination.empty = {X}
    assert transfer.read() == State({A: FAV, B: JUNK, C: PLAIN}, {X})


def test_slow_frames_reduce_batch_and_do_not_repeat_clicks(transfer, mocker):
    before = State({A: FAV, B: PLAIN}, {X, Y})
    done = State({}, set())
    mocker.patch.object(transfer, "read", side_effect=[before] * 15 + [done, done])
    clicks = mocker.patch.object(transfer, "click", return_value=True)
    assert transfer.batch(2, before, [A, B]) == done
    assert clicks.call_count == 2
    assert transfer.batch_size < mover.MAX_BATCH
    assert transfer.dwell > 0.025


def test_only_retry_confirmed_misses(transfer, mocker):
    before = State({A: FAV, B: PLAIN}, {X, Y})
    partial = State({B: PLAIN}, {Y})
    done = State({}, set())
    clicks = mocker.patch.object(transfer, "click", return_value=True)
    mocker.patch.object(transfer, "read", side_effect=lambda: partial if clicks.call_count == 2 else done)
    assert transfer.batch(2, before, [A, B]) == done
    assert clicks.call_args_list == [mocker.call(2, A), mocker.call(2, B), mocker.call(2, B)]


def test_persistent_miss_only_retried_once(transfer, mocker):
    before = State({A: FAV}, {X})
    mocker.patch.object(transfer, "read", return_value=before)
    click = mocker.patch.object(transfer, "click", return_value=True)
    assert transfer.batch(2, before, [A]) is None
    assert click.call_count == 2


@pytest.mark.parametrize(
    "after", [State({B: JUNK}, {X, Y}), State({A: FAV}, {Y}), State({B: PLAIN}, {Y}), State({A: FAV, B: JUNK}, set())]
)
def test_stop_on_conflicting_changes(transfer, mocker, after):
    before = State({A: FAV, B: JUNK}, {X, Y})
    send = mocker.patch.object(transfer, "send", return_value=after)
    assert transfer.batch(2, before, [A]) is None
    send.assert_called_once()


def test_abort_if_late_result_arrives_before_retry(transfer, mocker):
    before = State({A: FAV}, {X})
    send = mocker.patch.object(transfer, "send", return_value=before)
    mocker.patch.object(transfer, "observe", return_value=State({}, set()))
    assert transfer.batch(2, before, [A]) is None
    send.assert_called_once()


@pytest.mark.parametrize(
    ("foreground", "tab", "position"), [([True, False], 2, A), ([True], 3, A), ([True, True], 2, B)]
)
def test_no_click_after_focus_tab_or_cursor_changes(transfer, mocker, foreground, tab, position):
    mouse = mocker.patch.object(mover, "Mouse")
    mocker.patch.object(mover, "window_to_monitor", side_effect=lambda point: point)
    mouse.at.return_value = position == A
    transfer.foreground.side_effect = foreground
    transfer.stash.active_tab.return_value = tab
    assert not transfer.click(2, A)
    mouse.click.assert_not_called()
