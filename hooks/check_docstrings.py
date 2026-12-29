# /// script
# requires-python = ">=3.15"
# ///

from ast import Constant, Expr, parse, walk
from pathlib import Path
from sys import argv


def check_file(path: Path) -> int:
    try:
        tree = parse(path.read_bytes(), filename=str(path))
    except (OSError, SyntaxError) as error:
        print(f"{path}: {error}")
        return 1

    locations = sorted(
        (node.lineno, node.col_offset + 1)
        for node in walk(tree)
        if isinstance(node, Expr) and isinstance(node.value, Constant) and isinstance(node.value.value, str)
    )
    for line, column in locations:
        print(f"{path}:{line}:{column}: Docstrings and other standalone string literals are prohibited.")
    return len(locations)


if __name__ == "__main__":
    raise SystemExit(int(sum(check_file(Path(filename)) for filename in argv[1:]) > 0))
