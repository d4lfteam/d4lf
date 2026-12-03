from src.importing.d4guides.catalog import D4GuidesCatalogs


def test_resource_indexes_entries_and_reuses_catalog(mocker) -> None:
    response = mocker.Mock(status_code=200)
    response.json.return_value = {
        "success": True,
        "data": {"seals": [{"seal_id": 9, "name": "Ancestral Horadric Seal"}]},
    }
    get = mocker.patch("src.importing.d4guides.catalog.httpx2.get", return_value=response)
    catalogs = D4GuidesCatalogs("necromancer")

    assert catalogs.resource("seals")["9"]["name"] == "Ancestral Horadric Seal"
    assert catalogs.resource("seals")["9"]["name"] == "Ancestral Horadric Seal"
    get.assert_called_once_with(
        "https://d4guides.gg/api/v1/talisman.php?resource=seals",
        headers={"User-Agent": "Diablo 4 Loot Filter - Profile Importer"},
    )


def test_resource_returns_empty_catalog_when_optional_request_fails(mocker, caplog) -> None:
    get = mocker.patch("src.importing.d4guides.catalog.httpx2.get", return_value=mocker.Mock(status_code=404))

    with caplog.at_level("WARNING"):
        result = D4GuidesCatalogs("necromancer").resource("charms")

    assert result == {}
    assert get.call_count == 2
    assert "Could not load the D4Guides charms catalog" in caplog.text
