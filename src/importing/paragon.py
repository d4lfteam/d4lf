from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src import __version__
from src.paragon import prefix_with_class_slug, slugify
from src.profiles import ParagonPayloadModel

if TYPE_CHECKING:
    from src.type_aliases import JsonObject


def build_paragon_profile_payload(
    build_name: str, source_url: str, paragon_boards_list: list[list[JsonObject]]
) -> ParagonPayloadModel:
    return ParagonPayloadModel(
        Name=build_name,
        Source=source_url,
        GeneratedAt=datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M:%S UTC"),
        Generator=f"d4lf v{__version__}",
        ParagonBoardsList=paragon_boards_list,
    )


def class_prefixed_slug(raw_value: str, class_slug: str) -> str:
    return prefix_with_class_slug(slugify(raw_value), class_slug)
