import pytest

from src.settings.binding import canonicalize_hotkey, normalize_hotkey


@pytest.mark.parametrize(
    ("hotkey", "expected"),
    [
        ("a", "a"),
        ("shift+a", "shift+a"),
        ("cmd+f11", "cmd+f11"),
        ("F11+Shift+Control", "ctrl+shift+f11"),
        ("<ctrl>+<shift>+<f20>", "ctrl+shift+f20"),
    ],
)
def test_hotkey_binding_is_validated_to_canonical_form(hotkey: str, expected: str) -> None:
    assert canonicalize_hotkey(hotkey) == expected


def test_normalized_hotkey_brackets_named_keys() -> None:
    assert normalize_hotkey("Control+Shift+a") == "<ctrl>+<shift>+a"


@pytest.mark.parametrize(
    ("hotkey", "message"),
    [
        ("", "Hotkey cannot be empty."),
        ("ctrl+control+a", "Hotkey contains duplicate keys."),
        ("ctrl+shift", "Hotkey must include at least one non-modifier key."),
        ("non_existing_key", "Key 'non_existing_key' is not mapped to any known key."),
        ("<ctrl+a", "Key '<ctrl' is not mapped to any known key."),
        ("<", "Key '<' is not mapped to any known key."),
        ("<a>", "Key 'a' is not mapped to any known key."),
        ("f21", "Key 'f21' is not mapped to any known key."),
    ],
)
def test_invalid_hotkey_binding_is_rejected(hotkey: str, message: str) -> None:
    with pytest.raises(ValueError) as raised:  # ruff:ignore[PT011] - the exact message is asserted below
        canonicalize_hotkey(hotkey)
    assert str(raised.value) == message
