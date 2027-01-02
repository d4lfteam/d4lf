from src import paragon, perception
from src.game_data import ItemType
from src.item.filter import Filter
from src.profiles import ProfileDocumentStore, ProfileModel


def test_saved_profile_round_trips_typed_paragon_and_transforms_board(tmp_path) -> None:
    payload = {
        "Name": "Imported build",
        "Source": "fixture",
        "ParagonBoardsList": [[{"Name": "Start", "Rotation": 90, "Nodes": [False] * 441}]],
    }

    store = ProfileDocumentStore(tmp_path / "profiles", full_dump=False)
    document = store.prepare_new(file_name="imported", profile=ProfileModel(name="imported", Paragon=payload))
    saved = store.save_new(document, source="fixture")
    assert "Paragon:" in saved.path.read_text(encoding="utf-8")
    loaded = store.load(saved.path).profile

    assert loaded.paragon is not None
    assert loaded.paragon.paragon_boards_list[0][0].rotation == "90°"
    rotation = paragon.parse_rotation(loaded.paragon.paragon_boards_list[0][0].rotation)
    assert paragon.transform_flat_index(1, rotation // 90) == 41


def test_perception_item_is_evaluated_by_public_filter_facade() -> None:
    item = perception.parse_item_text(["GREATER MATERIALS CACHE", "Legendary Cache"])
    assert item is not None
    assert item.item_type == ItemType.Cache
    assert Filter().should_keep(item).keep is False
