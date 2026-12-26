import importlib
import inspect

from src import profiles


def test_profile_session_implementation_is_pyqt_free() -> None:
    session_module = importlib.import_module(profiles.ProfileSession.__module__)

    assert "PyQt" not in inspect.getsource(session_module)
