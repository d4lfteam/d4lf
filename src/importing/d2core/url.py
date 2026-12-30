from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit

from src.importing.d2core.errors import INVALID_URL, D2CoreImportError

ACCEPTED_HOSTS = frozenset({"d2core.com", "www.d2core.com"})
PLANNER_PATH = "/d4/planner"


@dataclass(frozen=True, slots=True)
class D2CoreUrl:
    canonical: str
    build_id: str
    variant: int


def parse_d2core_url(value: str) -> D2CoreUrl:
    parts = urlsplit(value.strip())
    # Comparing the whole netloc also rejects credentials and ports.
    if (
        parts.scheme != "https"
        or parts.netloc.casefold() not in ACCEPTED_HOSTS
        or parts.path != PLANNER_PATH
        or parts.fragment
    ):
        raise D2CoreImportError(INVALID_URL, "Use an HTTPS d2core planner URL")
    parameters = parse_qsl(parts.query, keep_blank_values=True)
    query = dict(parameters) | {"lang": "enUS"}
    build_id = query.get("bd", "").strip()
    if not build_id or sum(key == "bd" for key, _ in parameters) > 1:
        raise D2CoreImportError(INVALID_URL, "The d2core planner URL must contain a non-empty bd")
    variant = query.get("var", "")
    return D2CoreUrl(
        canonical=f"https://www.d2core.com{PLANNER_PATH}?{urlencode(query)}",
        build_id=build_id,
        variant=int(variant) if variant.isdecimal() else 1,
    )
