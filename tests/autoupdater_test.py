import zipfile

import httpx2

from src.autoupdater import download_file, extract_release, get_latest_release, normalize_version


def test_normalize_version_adds_prefix_and_preserves_empty_values() -> None:
    assert normalize_version(" 1.2.3") == "v1.2.3"
    assert normalize_version("v1.2.3") == "v1.2.3"
    assert not normalize_version("")


def test_get_latest_release_includes_prereleases_for_beta_versions(monkeypatch) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return [{"tag_name": "v10.0.0-beta7", "prerelease": True}, {"tag_name": "v10.0.0", "prerelease": False}]

    requests = []
    monkeypatch.setattr("src.autoupdater.__version__", "10.0.0-beta6")
    monkeypatch.setattr("src.autoupdater.httpx2.get", lambda url, **_kwargs: requests.append(url) or Response())

    release = get_latest_release()

    assert release is not None
    assert release["tag_name"] == "v10.0.0-beta7"
    assert requests == ["https://api.github.com/repos/d4lfteam/d4lf/releases?per_page=100"]


def test_get_latest_release_allows_beta_versions_to_update_to_final_release(monkeypatch) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return [{"tag_name": "v10.0.0", "prerelease": False}, {"tag_name": "v10.0.0-beta7", "prerelease": True}]

    monkeypatch.setattr("src.autoupdater.__version__", "10.0.0-beta6")
    monkeypatch.setattr("src.autoupdater.httpx2.get", lambda *_args, **_kwargs: Response())

    release = get_latest_release()
    assert release is not None
    assert release["tag_name"] == "v10.0.0"


def test_get_latest_release_uses_stable_endpoint_for_release_versions(monkeypatch) -> None:
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {"tag_name": "v10.0.0", "prerelease": False}

    requests = []
    monkeypatch.setattr("src.autoupdater.__version__", "9.9.9")
    monkeypatch.setattr("src.autoupdater.httpx2.get", lambda url, **_kwargs: requests.append(url) or Response())

    release = get_latest_release()
    assert release is not None
    assert release["tag_name"] == "v10.0.0"
    assert requests == ["https://api.github.com/repos/d4lfteam/d4lf/releases/latest"]


def test_extract_release_writes_version_and_files(tmp_path) -> None:
    archive = tmp_path / "release.zip"
    with zipfile.ZipFile(archive, "w") as release:
        release.writestr("d4lf/readme.txt", "ready")
    target_dir = tmp_path / "temp_update"

    assert extract_release(archive, target_dir, "v4.5.6")
    assert (target_dir / "d4lf/readme.txt").read_text() == "ready"
    assert (target_dir / "version").read_text() == "v4.5.6"


def test_download_file_follows_redirect_and_writes_streamed_content(monkeypatch, tmp_path) -> None:
    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/release.zip":
            return httpx2.Response(302, headers={"location": "https://assets.example.invalid/download.zip"})
        return httpx2.Response(200, content=b"hello")

    target = tmp_path / "download.zip"
    with httpx2.Client(transport=httpx2.MockTransport(handle)) as client:
        monkeypatch.setattr("src.autoupdater.httpx2.stream", client.stream)

        assert download_file("https://example.invalid/release.zip", target)
    assert target.read_bytes() == b"hello"
