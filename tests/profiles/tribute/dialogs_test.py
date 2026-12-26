from src.game_data import GameCatalog
from src.profiles.tribute.dialogs import CreateTribute


def test_tribute_selection_returns_catalog_key(qapp) -> None:
    key, label = next(iter(GameCatalog().tribute_dict.items()))
    dialog = CreateTribute([])
    dialog.name_input.setCurrentText(label)
    dialog.accept()

    assert dialog.get_value() == key
