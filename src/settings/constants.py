import sys
from pathlib import Path

IS_FROZEN = getattr(sys, "frozen", False)
BASE_DIR = Path(sys.executable).parent if IS_FROZEN else Path(__file__).resolve().parents[2]
PARAMS_INI = "params.ini"

__all__ = ["BASE_DIR", "IS_FROZEN", "PARAMS_INI"]
