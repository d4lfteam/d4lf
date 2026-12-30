import re
from _tkinter import TCL_VERSION, TK_VERSION, TclError
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
from queue import SimpleQueue
from typing import TYPE_CHECKING, cast

from tests.fake_tk.canvas import Item, canvas_command
from tests.fake_tk.values import ALIASES, Options, TclValue, parse_options, to_int

if TYPE_CHECKING:
    from collections.abc import Callable

DEFAULTS: Options = {"-state": "normal", "-highlightthickness": 0}
MANAGERS = ("pack", "place", "grid")
WIDGETS = {"frame", "label", "button", "canvas", "text", "scrollbar", "toplevel"}
SCREEN = {"screenwidth": 1920, "screenheight": 1080, "vrootwidth": 1920, "vrootheight": 1080, "vrootx": 0, "vrooty": 0}
CHARACTER_WIDTH, LINE_HEIGHT = 8, 20
GEOMETRY = re.compile(r"(?:(\d+)x(\d+))?(?:\+(-?\d+)\+(-?\d+))?")


@dataclass
class Widget:
    path: str
    kind: str
    options: Options
    bindings: dict[str, str] = field(default_factory=dict)
    manager: str = ""
    layout: Options = field(default_factory=dict)
    wm: dict[str, TclValue] = field(default_factory=dict)
    state: str = "normal"
    position: tuple[int, int] = (0, 0)
    size: tuple[int, int] | None = None
    items: dict[int, Item] = field(default_factory=dict)

    @property
    def is_window(self) -> bool:
        return self.kind in {"toplevel", "tk"}


# Stands in for the Tcl interpreter below tkinter, so the overlays run their own code without opening windows.
class FakeTcl:
    def __init__(self) -> None:
        self._ids = count(1)
        self._commands: dict[str, Callable[..., TclValue]] = {}
        self._widgets = {".": Widget(".", "tk", {})}
        self._order: list[str] = []
        self._fonts: dict[str, Options] = {}
        self._images: set[str] = set()
        self._timers: dict[str, str] = {}
        self._ready: SimpleQueue[str | None] = SimpleQueue()
        self._focus = ""

    def getvar(self, name: str) -> str:
        return {"tk_version": TK_VERSION, "tcl_version": TCL_VERSION}[name]

    def createcommand(self, name: str, function: Callable[..., TclValue]) -> None:
        self._commands[name] = function

    def deletecommand(self, name: str) -> None:
        if self._commands.pop(name, None) is None:
            raise TclError(name)

    def splitlist(self, value: TclValue) -> tuple[TclValue, ...]:
        return value if isinstance(value, tuple) else tuple(str(value or "").split())

    def getint(self, value: TclValue) -> int:
        return to_int(value)

    def getdouble(self, value: TclValue) -> float:
        return float(cast("str", value))

    def getboolean(self, value: TclValue) -> bool:
        return bool(to_int(value))

    def mainloop(self, _threshold: int = 0) -> None:
        while (timer := self._ready.get()) is not None:
            self._run_timer(timer)

    def quit(self) -> None:
        self._ready.put(None)

    def call(self, *args: TclValue) -> TclValue:
        if len(args) == 1 and isinstance(args[0], tuple):
            args = args[0]
        name, *rest = args
        name = str(name)
        if name in WIDGETS:
            path = str(rest[0])
            self._widgets[path] = Widget(path, name, parse_options(tuple(rest[1:])))
            return path
        if name in self._widgets:
            return self._widget_command(self._widgets[name], *rest)
        if name in MANAGERS:
            return self._manage(name, *rest)
        if name in self._images:
            return ""
        command: Callable[..., TclValue] = getattr(self, f"_tcl_{name}")
        return command(*rest)

    def _run_timer(self, timer: str) -> None:
        if (command := self._timers.pop(timer, None)) is not None:
            self._commands[command]()

    def _tcl_after(self, when: TclValue, *args: TclValue) -> TclValue:
        if when == "cancel":
            self._timers.pop(str(args[0]), None)
            return ""
        if when == "info":
            if args[0] not in self._timers:
                raise TclError(args[0])
            return self._timers[str(args[0])], "timer"
        timer = f"after#{next(self._ids)}"
        self._timers[timer] = str(args[0])
        # Delayed timers never fire. Tests call their callbacks directly.
        if when in {0, "idle"}:
            self._ready.put(timer)
        return timer

    def _tcl_update(self, *_: TclValue) -> None:
        while not self._ready.empty():
            self._run_timer(str(self._ready.get()))

    def _tcl_destroy(self, path: TclValue) -> None:
        for name in [name for name in self._widgets if name == path or name.startswith(f"{path}.")]:
            del self._widgets[name]
            self._order = [managed for managed in self._order if managed != name]
        if path == ".":
            self.quit()

    def _tcl_focus(self, *args: TclValue) -> str:
        if args:
            self._focus = str(args[-1])
        return self._focus if self._focus in self._widgets else ""

    def _tcl_raise(self, *_: TclValue) -> None:
        pass

    def _tcl_tk(self, *_: TclValue) -> str:
        return "win32"

    def _tcl_image(self, action: str, *args: TclValue) -> TclValue:
        if action == "create":
            options = parse_options(args[2:])
            if "-file" in options and not Path(str(options["-file"])).is_file():
                raise TclError(options["-file"])
            self._images.add(str(args[1]))
            return args[1]
        if action == "delete":
            self._images.discard(str(args[0]))
        return 64

    def _tcl_font(self, action: str, name: TclValue, *args: TclValue) -> TclValue:
        if action == "delete":
            self._fonts.pop(str(name), None)
            return ""
        if action == "measure":
            return len(str(args[-1])) * CHARACTER_WIDTH
        if action == "metrics":
            return LINE_HEIGHT
        if len(args) == 1:
            value = str(self._fonts[str(name)][str(args[0])])
            return int(value) if value.isdecimal() else value
        self._fonts.setdefault(str(name), {}).update(parse_options(args))
        return str(name)

    def _tcl_bind(self, path: str, sequence: str, script: str | None = None) -> str:
        bindings = self._widgets[path].bindings
        sequence = re.sub(r"<Button-(\d)>", r"<ButtonPress-\1>", sequence)
        if script is not None:
            bindings[sequence] = script
        return bindings.get(sequence, "")

    def _tcl_event(self, _generate: str, path: str, sequence: str, *args: TclValue) -> None:
        widget = self._widgets[path]
        if not self._mapped(widget):
            return
        root_x, root_y = self._root_position(widget)
        given = parse_options(args)
        x, y = given.get("-x", 0), given.get("-y", 0)
        fields = dict.fromkeys("#bdfhkstwxyAEKNWTXYD", 0) | {
            "x": x,
            "y": y,
            "W": path,
            "T": "4",
            "X": given.get("-rootx", root_x + to_int(x)),
            "Y": given.get("-rooty", root_y + to_int(y)),
        }
        sequence = re.sub(r"<Button-(\d)>", r"<ButtonPress-\1>", sequence)
        for tag in dict.fromkeys((path, self._window(widget).path)):
            target = self._widgets.get(tag)
            if target is not None and (match := re.search(r"\[(\S+) ", target.bindings.get(sequence, ""))):
                self._commands[match[1]](*fields.values())

    def _tcl_wm(self, action: str, path: str, *args: TclValue) -> TclValue:
        widget = self._widgets[path]
        args = tuple(value for value in args if value is not None)
        match action:
            case "withdraw":
                widget.state = "withdrawn"
            case "deiconify":
                widget.state = "normal"
            case "state":
                return widget.state
            case "geometry" if args:
                width, height, x, y = cast("re.Match[str]", GEOMETRY.fullmatch(str(args[0]))).groups()
                widget.size = (int(width), int(height)) if width else widget.size
                widget.position = (int(x), int(y)) if x else widget.position
            case "geometry":
                (width, height), (x, y) = self._size(widget), widget.position
                return f"{width}x{height}+{x}+{y}"
            case _ if args:
                widget.wm[action] = args
            case _:
                return cast("tuple[TclValue, ...]", widget.wm.get(action, ("",)))[0]
        return ""

    def _manage(self, manager: str, *args: TclValue) -> None:
        action, path, *rest = args
        widget = self._widgets.get(str(path))
        # Frames also use the manager commands for column options.
        if action not in {"configure", "forget"} or widget is None:
            return
        self._order = [managed for managed in self._order if managed != path]
        widget.manager = ""
        if action == "configure":
            self._order.append(widget.path)
            widget.manager, widget.layout = manager, parse_options(tuple(rest))

    def _parent(self, widget: Widget) -> Widget:
        return self._widgets[widget.path.rpartition(".")[0] or "."]

    def _window(self, widget: Widget) -> Widget:
        return widget if widget.is_window else self._window(self._parent(widget))

    def _mapped(self, widget: Widget) -> bool:
        if widget.is_window:
            return widget.state == "normal"
        parent = self._parent(widget)
        in_canvas = any(str(item.options.get("-window")) == widget.path for item in parent.items.values())
        return (bool(widget.manager) or in_canvas) and self._mapped(parent)

    def _managed(self, parent: Widget) -> list[Widget]:
        children = [self._widgets[path] for path in self._order]
        return [child for child in children if child.manager == "pack" and self._parent(child) is parent]

    def _size(self, widget: Widget) -> tuple[int, int]:
        if widget.size is not None:
            return widget.size
        if text := str(widget.options.get("-text") or ""):
            lines = text.splitlines()
            return max(map(len, lines)) * CHARACTER_WIDTH, len(lines) * LINE_HEIGHT
        sizes = [(self._size(child), child.layout.get("-side") == "left") for child in self._managed(widget)]
        across = [size for size, left in sizes if left]
        down = [size for size, left in sizes if not left]
        width = max([sum(size[0] for size in across), *(size[0] for size in down)])
        return width, sum(size[1] for size in down) + max((size[1] for size in across), default=0)

    def _position(self, widget: Widget) -> tuple[int, int]:
        if widget.is_window:
            return widget.position
        if widget.manager != "pack":
            return to_int(widget.layout.get("-x", 0)), to_int(widget.layout.get("-y", 0))
        siblings = self._managed(self._parent(widget))
        before = siblings[: next(index for index, sibling in enumerate(siblings) if sibling is widget)]
        left = [self._size(sibling)[0] for sibling in before if sibling.layout.get("-side") == "left"]
        top = [self._size(sibling)[1] for sibling in before if sibling.layout.get("-side") != "left"]
        return sum(left), sum(top)

    def _root_position(self, widget: Widget) -> tuple[int, int]:
        x, y = self._position(widget)
        if widget.is_window:
            return x, y
        parent_x, parent_y = self._root_position(self._parent(widget))
        return parent_x + x, parent_y + y

    def _tcl_winfo(self, query: str, path: str) -> TclValue:
        if query == "exists":
            return int(path in self._widgets)
        widget = self._widgets[path]
        if query in SCREEN:
            return SCREEN[query]
        match query:
            case "children":
                return tuple(name for name in self._widgets if name != "." and name.rpartition(".")[0] == path)
            case "ismapped" | "viewable":
                return int(self._mapped(widget))
            case "toplevel":
                return self._window(widget).path
            case "x" | "y":
                return self._position(widget)["xy".index(query)]
            case "rootx" | "rooty":
                return self._root_position(widget)["xy".index(query[-1])]
            case "width" | "reqwidth":
                return self._size(widget)[0]
            case "height" | "reqheight":
                return self._size(widget)[1]
            case "id":
                return "0x0"
            case "pointerx" | "pointery":
                return 0
            case _:
                raise TclError(query)

    def _widget_command(self, widget: Widget, action: TclValue, *args: TclValue) -> TclValue:
        match action:
            case "configure":
                widget.options.update(parse_options(args))
            case "cget":
                key = ALIASES.get(str(args[0]), str(args[0]))
                return widget.options.get(key, DEFAULTS.get(key, ""))
            case "invoke":
                if widget.options.get("-state") != "disabled":
                    self._commands[str(widget.options["-command"])]()
            case _ if widget.kind == "canvas":
                return canvas_command(widget.items, self._ids, str(action), *args)
            case _:
                return ""
        return ""
