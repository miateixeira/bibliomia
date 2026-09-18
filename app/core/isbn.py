import re
from dataclasses import dataclass
from enum import StrEnum


class ISBNError(ValueError):
    """Raised when an ISBN cannot be normalized or validated."""


class BarcodeType(StrEnum):
    ISBN_13 = "isbn_13"
    ISBN_10 = "isbn_10"
    UPC_A = "upc_a"
    EAN_8 = "ean_8"
    EAN_13_NONBOOK = "ean_13_nonbook"
    INDETERMINATE = "indeterminate"
    INVALID = "invalid"


@dataclass(frozen=True)
class Barcode:
    kind: BarcodeType
    digits: str
    isbn_13: str | None = None
    issue: str | None = None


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
    if not value.startswith(("978", "979")):
        return False
    return _valid_ean13(value)


def isbn10_to_isbn13(value: str) -> str:
    if not is_valid_isbn10(value):
        raise ISBNError("Invalid ISBN-10.")
    base = "978" + value[:9]
    return f"{base}{_ean13_check_digit(base)}"


def canonicalize_isbn(raw: str) -> str:
    value = compact_isbn(raw)
    if is_valid_isbn13(value):
        return value
    if is_valid_isbn10(value):
        return isbn10_to_isbn13(value)
    if _valid_ean13(value):
        raise ISBNError(
            "Valid EAN-13 barcode but not a book ISBN (only 978/979 prefixes are ISBNs)."
        )
    raise ISBNError("Expected a valid ISBN-10 or ISBN-13.")


def classify_barcode(raw: str) -> Barcode:
    value = compact_isbn(raw)
    if not value.isdigit():
        return Barcode(kind=BarcodeType.INVALID, digits=value, issue="Not a numeric barcode.")

    size = len(value)
    if size == 10:
        if is_valid_isbn10(value):
            return Barcode(kind=BarcodeType.ISBN_10, digits=value, isbn_13=isbn10_to_isbn13(value))
        return Barcode(
            kind=BarcodeType.INDETERMINATE,
            digits=value,
            issue="10 digits but not a valid ISBN-10; re-scan or check the digits.",
        )
    if size == 13:
        if is_valid_isbn13(value):
            return Barcode(kind=BarcodeType.ISBN_13, digits=value, isbn_13=value)
        if _valid_ean13(value):
            return Barcode(
                kind=BarcodeType.EAN_13_NONBOOK,
                digits=value,
                issue=(
                    "Valid EAN-13 barcode but not a book ISBN (only 978/979 prefixes are "
                    "ISBNs). Enter the ISBN printed above the barcode."
                ),
            )
        return Barcode(
            kind=BarcodeType.INDETERMINATE,
            digits=value,
            issue="13 digits but the EAN-13 checksum failed; re-scan or check the digits.",
        )
    if size == 12:
        if _valid_upc_a(value):
            return Barcode(
                kind=BarcodeType.UPC_A,
                digits=value,
                issue=("Valid UPC-A barcode, but not an ISBN. Enter the ISBN printed above the barcode."),
            )
        return Barcode(
            kind=BarcodeType.INDETERMINATE,
            digits=value,
            issue="12 digits but the UPC-A checksum failed; re-scan or check the digits.",
        )
    if size == 11:
        return Barcode(
            kind=BarcodeType.UPC_A,
            digits=value,
            issue=(
                "11-digit barcode (a UPC-A/EAN without its check digit), but not an ISBN. "
                "Enter the ISBN printed above the barcode."
            ),
        )
    if size == 8:
        if _valid_ean8(value):
            return Barcode(
                kind=BarcodeType.EAN_8,
                digits=value,
                issue="EAN-8 barcode (a small-item code), not an ISBN.",
            )
        return Barcode(
            kind=BarcodeType.INDETERMINATE,
            digits=value,
            issue="8 digits but the EAN-8 checksum failed; re-scan or check the digits.",
        )
    return Barcode(
        kind=BarcodeType.INVALID,
        digits=value,
        issue=f"Unexpected barcode length ({size} digits).",
    )


def isbn_candidates(raw: str) -> list[str]:
    barcode = classify_barcode(raw)
    return [barcode.isbn_13] if barcode.isbn_13 else []


def _valid_ean13(value: str) -> bool:
    if not re.fullmatch(r"\d{13}", value):
        return False
    return _ean13_check_digit(value[:12]) == int(value[-1])


def _ean13_check_digit(first_12: str) -> int:
    total = 0
    for index, char in enumerate(first_12):
        weight = 1 if index % 2 == 0 else 3
        total += int(char) * weight
    return (10 - (total % 10)) % 10


def _valid_upc_a(value: str) -> bool:
    if not re.fullmatch(r"\d{12}", value):
        return False
    return _upc_a_check_digit(value[:11]) == int(value[-1])


def _upc_a_check_digit(first_11: str) -> int:
    odd = sum(int(first_11[i]) for i in range(0, 11, 2))
    even = sum(int(first_11[i]) for i in range(1, 11, 2))
    return (10 - ((odd * 3 + even) % 10)) % 10


def _valid_ean8(value: str) -> bool:
    if not re.fullmatch(r"\d{8}", value):
        return False
    return _ean8_check_digit(value[:7]) == int(value[-1])


def _ean8_check_digit(first_7: str) -> int:
    total = 0
    for index, char in enumerate(first_7):
        weight = 1 if index % 2 == 0 else 3
        total += int(char) * weight
    return (10 - (total % 10)) % 10