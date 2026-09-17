import re


class ISBNError(ValueError):
    """Raised when an ISBN cannot be normalized or validated."""


def compact_isbn(raw: str) -> str:
    value = re.sub(r"[\s-]", "", raw).upper()
    if value.startswith("ISBN"):
        value = re.sub(r"^ISBN(?:-1[03])?:?", "", value)
    return value


def is_valid_isbn10(value: str) -> bool:
    if not re.fullmatch(r"\d{9}[\dX]", value):
        return False
    total = 0
    for index, char in enumerate(value, start=1):
        digit = 10 if char == "X" else int(char)
        total += index * digit
    return total % 11 == 0


def is_valid_isbn13(value: str) -> bool:
    if not re.fullmatch(r"\d{13}", value):
        return False
    total = 0
    for index, char in enumerate(value[:12]):
        weight = 1 if index % 2 == 0 else 3
        total += int(char) * weight
    check_digit = (10 - (total % 10)) % 10
    return check_digit == int(value[-1])


def isbn10_to_isbn13(value: str) -> str:
    if not is_valid_isbn10(value):
        raise ISBNError("Invalid ISBN-10.")
    base = "978" + value[:9]
    total = 0
    for index, char in enumerate(base):
        weight = 1 if index % 2 == 0 else 3
        total += int(char) * weight
    check_digit = (10 - (total % 10)) % 10
    return f"{base}{check_digit}"


def canonicalize_isbn(raw: str) -> str:
    value = compact_isbn(raw)
    if is_valid_isbn13(value):
        return value
    if is_valid_isbn10(value):
        return isbn10_to_isbn13(value)
    raise ISBNError("Expected a valid ISBN-10 or ISBN-13.")
