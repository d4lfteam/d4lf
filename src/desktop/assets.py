import sys
from pathlib import Path


def get_asset_path(filename: str) -> Path:
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return base / "assets" / filename


ICON_PATH = get_asset_path("logo.png")
DISCORD_ICON = get_asset_path("Discord.png")
GITHUB_ICON = get_asset_path("Github.png")
