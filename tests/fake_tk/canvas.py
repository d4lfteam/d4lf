from _tkinter import TclError
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from tests.fake_tk.values import Options, TclValue, flatten, parse_options, to_int

if TYPE_CHECKING:
    from collections.abc import Iterator


@dataclass
class Item:
    coords: list[float]
    options: Options


def canvas_command(all_items: dict[int, Item], ids: Iterator[int], action: str, *args: TclValue) -> TclValue:
    if action == "create":
        values = flatten(args[1:])
        split = next((index for index, value in enumerate(values) if isinstance(value, str)), len(values))
        item = Item([float(cast("float", value)) for value in values[:split]], parse_options(tuple(values[split:])))
        all_items[identifier := next(ids)] = item
        return identifier
    if action in {"lower", "raise", "xview", "yview"}:
        return ""
    items = all_items if not args or args[0] == "all" else {to_int(args[0]): all_items[to_int(args[0])]}
    match action:
        case "find":
            return tuple(items)
        case "delete":
            for identifier in list(items):
                del all_items[identifier]
        case "move":
            offsets = [float(cast("float", value)) for value in args[1:]]
            for item in items.values():
                item.coords = [value + offsets[index % 2] for index, value in enumerate(item.coords)]
        case "bbox":
            points = [item.coords for item in items.values()]
            xs, ys = [x for point in points for x in point[::2]], [y for point in points for y in point[1::2]]
            return min(xs), min(ys), max(xs), max(ys)
        case "coords":
            [item] = items.values()
            if len(args) > 1:
                item.coords = [float(cast("float", value)) for value in flatten(args[1:])]
            return tuple(item.coords)
        case "itemcget":
            [item] = items.values()
            return item.options[str(args[1])]
        case "itemconfigure":
            for item in items.values():
                item.options.update(parse_options(args[1:]))
        case _:
            raise TclError(action)
    return ""
