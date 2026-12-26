from src.game_data import GameCatalog
from src.profiles.aspect.dialogs import AddAspectUpgrade


def test_existing_upgrades_are_excluded(qapp) -> None:
    existing, available = GameCatalog().aspect_list[:2]
    dialog = AddAspectUpgrade([existing])

    assert dialog.name_input.findText(existing) == -1
    assert dialog.name_input.findText(available) >= 0
