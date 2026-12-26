import threading

from src.game_data import GameCatalog, ItemType
from src.game_data import catalog as catalog_module


def test_catalog_has_expected_data_containers() -> None:
    catalog = GameCatalog()
    assert isinstance(catalog.affix_dict, dict)
    assert isinstance(catalog.aspect_list, list)


def test_catalog_reload_keeps_item_type_values_canonical() -> None:
    catalog = GameCatalog()
    canonical_values = {item_type: item_type.value for item_type in ItemType}

    catalog.load_data()

    assert {item_type: item_type.value for item_type in ItemType} == canonical_values


def test_catalog_resolves_item_type_names_values_and_labels(monkeypatch) -> None:
    catalog = GameCatalog()
    monkeypatch.setattr(catalog, "item_types_dict", {**catalog.item_types_dict, "Helm": "Casque", "Incense": "Encens"})

    assert catalog.item_type_label(ItemType.Helm) == "Casque"
    assert catalog.item_type_from_text("Helm") is ItemType.Helm
    assert catalog.item_type_from_text("helm") is ItemType.Helm
    assert catalog.item_type_from_text("  casque ") is ItemType.Helm
    assert catalog.item_type_from_text("encens") is ItemType.Incense
    assert catalog.item_type_from_text("unknown") is None


def test_catalog_resolves_item_type_aliases() -> None:
    catalog = GameCatalog()

    assert catalog.item_type_from_text("Phase Blade") is ItemType.Sword


def test_catalog_initialization_is_serialized(monkeypatch) -> None:
    monkeypatch.setattr(GameCatalog, "_instance", None)
    started = threading.Event()
    release = threading.Event()
    instances = []

    def load_data(instance) -> None:
        started.set()
        assert release.wait(timeout=2)
        instance.aspect_list = ["ready"]

    monkeypatch.setattr(GameCatalog, "load_data", load_data)
    first = threading.Thread(target=lambda: instances.append(GameCatalog()))
    second = threading.Thread(target=lambda: instances.append(GameCatalog()))
    first.start()
    assert started.wait(timeout=1)
    second.start()
    release.set()
    first.join(timeout=2)
    second.join(timeout=2)

    assert not first.is_alive()
    assert not second.is_alive()
    assert instances[0] is instances[1]
    assert instances[0].aspect_list == ["ready"]
    assert catalog_module.GAME_CATALOG_LOCK is not None


def test_catalog_normalizes_affix_labels() -> None:
    assert catalog_module.keep_letters_and_spaces("A1-B!") == "AB"


def test_reloading_catalog_replaces_cached_aspect_names(monkeypatch) -> None:
    monkeypatch.setattr(GameCatalog, "_instance", None)
    catalog = GameCatalog()
    assert catalog.find_aspect("accelerating_ring") == "accelerating"
    original_load = GameCatalog._load_json

    def load(path):
        return ["ring"] if path.name == "aspects.json" else original_load(path)

    monkeypatch.setattr(GameCatalog, "_load_json", staticmethod(load))
    catalog.load_data()
    assert catalog.find_aspect("accelerating_ring") == "ring"


def test_affix_lookup_reloads_labels_and_preserves_name_order(monkeypatch) -> None:
    monkeypatch.setattr(GameCatalog, "_instance", None)
    catalog = GameCatalog()
    original_load = GameCatalog._load_json

    def load(path):
        if path.name == "affixes.json":
            return {"first": "Shared", "second": "General"}
        if path.name == "seals_affixes.json":
            return {"first": "Seal +12%", "third": "Extra"}
        if path.name == "charms_affixes.json":
            return {"fourth": "Charm"}
        return original_load(path)

    monkeypatch.setattr(GameCatalog, "_load_json", staticmethod(load))
    catalog.load_data()

    assert catalog.affix_lookup(ItemType.Helm).labels == {"shared", "general"}
    assert catalog.affix_lookup(ItemType.Charm).labels == {"shared", "general", "charm"}
    seal = catalog.affix_lookup(ItemType.HoradricSeal)
    assert seal.labels == {"seal", "general", "extra"}
    assert seal.names == ("first", "second", "third")


def test_translated_names_refresh_without_shadowing_canonical_names(monkeypatch) -> None:
    catalog = GameCatalog()
    monkeypatch.setattr(catalog, "item_types_dict", {"Amulet": "helm", "Helm": " Casque "})
    assert catalog.item_type_from_text("helm") is ItemType.Helm
    assert "casque" in catalog.item_type_names(ItemType.Helm)
