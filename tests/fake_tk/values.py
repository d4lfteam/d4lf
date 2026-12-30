from typing import cast

type TclValue = str | int | float | tuple[TclValue, ...] | None
type Options = dict[str, TclValue]

ALIASES = {"-bg": "-background", "-fg": "-foreground", "-bd": "-borderwidth"}


def parse_options(args: tuple[TclValue, ...]) -> Options:
    keys = [str(key) for key in args[::2]]
    return dict(zip((ALIASES.get(key, key) for key in keys), args[1::2], strict=True))


def flatten(values: tuple[TclValue, ...]) -> list[TclValue]:
    return [item for value in values for item in (flatten(value) if isinstance(value, tuple) else [value])]


def to_int(value: TclValue) -> int:
    return int(float(cast("str", value)))
