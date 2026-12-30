import argparse
from pathlib import Path

from src.tools.data_generation.datasets import main

parser = argparse.ArgumentParser(description="Generate D4LF data from a d4data checkout")
parser.add_argument("d4data_dir", nargs="?", type=Path, default=Path(__file__).parents[4] / "d4data")
path = parser.parse_args().d4data_dir
if path.is_dir():
    main(path)
else:
    print(f"The provided path '{path}' does not exist or is not a directory.")
