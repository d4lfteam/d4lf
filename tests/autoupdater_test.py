import logging
import zipfile

import pytest
from httpx2 import Client, MockTransport, Request, Response

from src.autoupdater import download_file, extract_release, get_latest_release, normalize_version, notify_if_update


class FakeGitHub:
    def __init__(self) -> None:
        self.responses: dict[str, Response] = {}

    def handle(self, request: Request) -> Response:
        return self.responses[str(request.url)]


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr("src.autoupdater.get", Client(transport=MockTransport(fake.handle)).get)
    return fake


def test_normalize_version_adds_prefix() -> None:
    assert normalize_version(" 1.2.3") == "v1.2.3"
    assert normalize_version("v1.2.3") == "v1.2.3"


@pytest.mark.parametrize(
    ("current", "payload", "endpoint", "latest"),
    [
        ("10.0.0-beta6", [{"tag_name": "v10.0.0-beta7"}, {"tag_name": "v9.0.0"}], "?per_page=100", "v10.0.0-beta7"),
        ("10.0.0-beta6", [{"tag_name": "v10.0.0"}, {"tag_name": "v10.0.0-beta7"}], "?per_page=100", "v10.0.0"),
        ("9.9.9", {"tag_name": "v10.0.0"}, "/latest", "v10.0.0"),
    ],
)
def test_latest_release_includes_prereleases_only_for_beta_versions(
    monkeypatch, github, current, payload, endpoint, latest
) -> None:
    monkeypatch.setattr("src.autoupdater.__version__", current)
    github.responses[f"https://api.github.com/repos/d4lfteam/d4lf/releases{endpoint}"] = Response(200, json=payload)

    release = get_latest_release()

    assert release is not None
    assert release["tag_name"] == latest


@pytest.mark.parametrize("response", [Response(500), Response(200, content=b"<html>")])
def test_release_check_reports_unusable_responses(github, caplog, response) -> None:
    github.responses["https://api.github.com/repos/d4lfteam/d4lf/releases/latest"] = response
    github.responses["https://api.github.com/repos/d4lfteam/d4lf/releases?per_page=100"] = response

    assert get_latest_release() is None
    assert "Error fetching release info" in caplog.text


def test_update_notification_lists_changes_once_within_the_cooldown(monkeypatch, tmp_path, github, caplog) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "assets").mkdir()
    monkeypatch.setattr("src.autoupdater.__version__", "9.0.0")
    api = "https://api.github.com/repos/d4lfteam/d4lf"
    github.responses[f"{api}/releases/latest"] = Response(200, json={"tag_name": "v9.0.1"})
    commits = {"commits": [{"commit": {"message": "Fix hotkeys"}}]}
    github.responses[f"{api}/compare/v9.0.0...v9.0.1"] = Response(200, json=commits)

    with caplog.at_level(logging.INFO, logger="src.autoupdater"):
        notify_if_update()
        notify_if_update()

    assert (
        len(
            [
                message
                for message in caplog.messages
                if "Run autoupdater.bat" in message and "v9.0.0 → v9.0.1" in message
            ]
        )
        == 1
    )
    assert caplog.messages.count("- Fix hotkeys") == 1


def test_extract_release_writes_version_and_files(tmp_path) -> None:
    archive = tmp_path / "release.zip"
    with zipfile.ZipFile(archive, "w") as release:
        release.writestr("d4lf/readme.txt", "ready")
    target_dir = tmp_path / "temp_update"

    assert extract_release(archive, target_dir, "v4.5.6")
    assert (target_dir / "d4lf/readme.txt").read_text() == "ready"
    assert (target_dir / "version").read_text() == "v4.5.6"


def test_download_file_follows_redirect_and_writes_streamed_content(monkeypatch, tmp_path) -> None:
    def handle(request: Request) -> Response:
        if request.url.path == "/release.zip":
            return Response(302, headers={"location": "https://assets.example.invalid/download.zip"})
        return Response(200, content=b"hello")

    target = tmp_path / "download.zip"
    with Client(transport=MockTransport(handle)) as client:
        monkeypatch.setattr("src.autoupdater.stream", client.stream)

        assert download_file("https://example.invalid/release.zip", target)
    assert target.read_bytes() == b"hello"
