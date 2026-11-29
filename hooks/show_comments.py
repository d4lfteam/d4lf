# /// script
# requires-python = ">=3.15"
# ///

from pathlib import Path
from sys import argv
from tokenize import COMMENT, tokenize


def show_comments(path: Path) -> int:
    count = 0
    with path.open("rb") as source:
        for token in tokenize(source.readline):
            if token.type == COMMENT:
                print(f"{path.as_posix()}:{token.start[0]}: {token.string}")
                count += 1
    return count


def main(filenames: list[str]) -> None:
    counts = [show_comments(Path(filename)) for filename in sorted(filenames)]
    print(f"{sum(counts)} comment lines in {sum(count > 0 for count in counts)} Python files")


if __name__ == "__main__":
    main(argv[1:])
