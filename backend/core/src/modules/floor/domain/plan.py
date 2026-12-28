import unicodedata
from uuid import UUID


class Conflict(Exception):
    pass


def identifier(value: object) -> UUID:
    if not isinstance(value, str):
        raise ValueError
    return UUID(value)


def name(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError
    label = unicodedata.normalize("NFC", value.strip())
    if not label or len(label) > 60 or not label.isprintable():
        raise ValueError
    return label


def numbers(start: object, count: object) -> range:
    if (
        type(start) is not int
        or type(count) is not int
        or not 1 <= count <= 100
        or start < 1
        or start + count > 10000
    ):
        raise ValueError
    return range(start, start + count)
