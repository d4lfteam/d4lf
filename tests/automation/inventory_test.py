from src.automation.inventory import ItemSlot, SlotGrid


def test_item_slot_defaults_are_unmarked() -> None:
    slot = ItemSlot((2, 4))
    assert not slot.is_fav
    assert not slot.is_junk


def test_slot_centers_cover_each_grid() -> None:
    assert len(SlotGrid.CHARACTER.centers()) == 33
    assert len(SlotGrid.STASH.centers()) == 50
    assert len(SlotGrid.VENDOR.centers()) == 8
