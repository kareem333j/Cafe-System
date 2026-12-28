import re
import unicodedata


def digits(value: object) -> str:
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value.strip()
    )


def normalize(value: object) -> str:
    phone = digits(value).replace(" ", "").replace("-", "")
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if re.fullmatch(r"01[0125][0-9]{8}", phone):
        phone = "+2" + phone
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValueError
    if phone.startswith("+20") and not re.fullmatch(r"\+201[0125][0-9]{8}", phone):
        raise ValueError
    return phone


def password(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 10 <= len(value) <= 128
        or not value.strip()
        or not value.isprintable()
    ):
        raise ValueError
    return value
