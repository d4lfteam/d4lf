import socket

from src.tools.benchmark import Timings
from src.tools.replay.features import replay_features


def test_offline_features_discard_warmup_and_never_connect(monkeypatch):
    def reject_connection(*_args):
        msg = "Offline replay attempted a connection"
        raise AssertionError(msg)

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    times = Timings()
    replay_features(2, times)
    samples = times.samples
    for key in (
        "profile_load",
        "profile_save",
        "transfer_verify",
        "paragon",
        "experience",
        "maxroll_board",
        "d4guides_board",
        "infinitybuilds_board",
        "mobalytics_board",
        "d4builds_seal",
        "d2core_import",
    ):
        assert len(samples[key]) == 2
    assert len(samples["gold"]) == 6
    total = 0
    for category in ("equipment", "charms", "seals", "sigils", "tributes", "special"):
        count = len(samples[f"parse_{category}"])
        assert count == len(samples[f"filter_{category}"]) > 0
        total += count
    assert len(samples["fast_feedback"]) == len(samples["tts_cleanup"]) == total
