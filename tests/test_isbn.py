import pytest

from app.core.isbn import ISBNError, canonicalize_isbn, is_valid_isbn10, is_valid_isbn13


def test_validates_isbn10() -> None:
    assert is_valid_isbn10("0441478123")
    assert is_valid_isbn10("097522980X")


def test_validates_isbn13() -> None:
    assert is_valid_isbn13("9780441478125")


def test_canonicalizes_isbn10_to_isbn13() -> None:
    assert canonicalize_isbn("0-441-47812-3") == "9780441478125"


def test_canonicalizes_isbn13_formatting() -> None:
    assert canonicalize_isbn("ISBN 978-0-441-47812-5") == "9780441478125"


def test_rejects_invalid_isbn() -> None:
    with pytest.raises(ISBNError):
        canonicalize_isbn("not-an-isbn")
