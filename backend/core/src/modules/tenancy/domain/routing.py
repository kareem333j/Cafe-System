import re

RESERVED = frozenset(
    "api app admin management manage staff customer scan branches menu pos media static control platform auth licenses sync updates health docs vendor".split()
)
SLUG = r"[a-z0-9][a-z0-9-]{1,46}[a-z0-9]"


def address(value: object) -> str:
    if not isinstance(value, str) or not value.isascii():
        raise ValueError
    result = value.strip().lower()
    if result in RESERVED or not re.fullmatch(SLUG, result):
        raise ValueError
    return result


def parse_link(data: dict[str, object]) -> tuple[str, str, bool, int]:
    if set(data) != {"site", "branch", "enabled", "version"}:
        raise ValueError
    enabled, version = data["enabled"], data["version"]
    if (
        not isinstance(enabled, bool)
        or type(version) is not int
        or not 0 <= version < 2147483647
    ):
        raise ValueError
    return address(data["site"]), address(data["branch"]), enabled, version
