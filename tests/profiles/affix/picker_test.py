from src.game_data import GameCatalog, ItemType
from src.profiles.affix.picker import ItemTypePicker


def test_picker_uses_catalog_labels(qapp, monkeypatch) -> None:
    catalog = GameCatalog()
    monkeypatch.setattr(catalog, "item_types_dict", {**catalog.item_types_dict, "Helm": "Casque"})

    picker = ItemTypePicker(None, [ItemType.Helm], [])

    assert picker.checkboxes[ItemType.Helm].text() == "Casque"
    picker.close()
