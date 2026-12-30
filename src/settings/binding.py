_VALID_KEY_NAMES = frozenset(
    {
        "alt",
        "alt_gr",
        "backspace",
        "caps_lock",
        "cmd",
        "delete",
        "down",
        "end",
        "enter",
        "esc",
        "home",
        "left",
        "media_eject",
        "media_next",
        "media_play_pause",
        "media_previous",
        "media_volume_down",
        "media_volume_mute",
        "media_volume_up",
        "page_down",
        "page_up",
        "right",
        "shift",
        "space",
        "tab",
        "up",
        *(f"f{number}" for number in range(1, 21)),
    }
)
_MODIFIER_KEYS = ("ctrl", "shift", "alt", "cmd")
_KEY_ALIASES = {
    "control": "ctrl",
    "control_l": "ctrl",
    "control_r": "ctrl",
    "ctrl_l": "ctrl",
    "ctrl_r": "ctrl",
    "option": "alt",
    "option_l": "alt",
    "option_r": "alt",
    "alt_l": "alt",
    "alt_r": "alt",
    "command": "cmd",
    "command_l": "cmd",
    "command_r": "cmd",
    "cmd_l": "cmd",
    "cmd_r": "cmd",
}


def split_hotkey(hotkey: str) -> list[str]:
    return [_canonicalize_token(token) for part in hotkey.split("+") if (token := part.strip().lower())]


def _canonicalize_token(token: str) -> str:
    is_bracketed = token.startswith("<") and token.endswith(">")
    key_name = token[1:-1].strip() if is_bracketed else token
    key_name = _KEY_ALIASES.get(key_name, key_name)
    is_character = len(key_name) == 1 and not is_bracketed and key_name not in "<>"
    if is_character or key_name in _VALID_KEY_NAMES or key_name in _MODIFIER_KEYS:
        return key_name
    msg = f"Key '{key_name}' is not mapped to any known key."
    raise ValueError(msg)


def canonicalize_hotkey(hotkey: str) -> str:
    tokens = split_hotkey(hotkey)
    if not tokens:
        msg = "Hotkey cannot be empty."
        raise ValueError(msg)
    if len(set(tokens)) != len(tokens):
        msg = "Hotkey contains duplicate keys."
        raise ValueError(msg)
    modifiers = [modifier for modifier in _MODIFIER_KEYS if modifier in tokens]
    keys = [token for token in tokens if token not in _MODIFIER_KEYS]
    if not keys:
        msg = "Hotkey must include at least one non-modifier key."
        raise ValueError(msg)
    return "+".join([*modifiers, *keys])


def normalize_hotkey(hotkey: str) -> str:
    tokens = canonicalize_hotkey(hotkey).split("+")
    return "+".join(token if len(token) == 1 else f"<{token}>" for token in tokens)
