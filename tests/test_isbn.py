import pytest

from app.core.isbn import (
    BarcodeType,
    ISBNError,
    canonicalize_isbn,
    classify_barcode,
    is_valid_isbn10,
    is_valid_isbn13,
    isbn_candidates,
)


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


def test_accepts_979_prefix() -> None:
    assert is_valid_isbn13("9790123456785")
    assert canonicalize_isbn("9790123456785") == "9790123456785"


def test_classify_bookland_ean13() -> None:
    barcode = classify_barcode("9780394743127")
    assert barcode.kind is BarcodeType.ISBN_13
    assert barcode.isbn_13 == "9780394743127"
    assert barcode.issue is None
    assert isbn_candidates("9780394743127") == ["9780394743127"]


def test_classify_isbn10_scan() -> None:
    barcode = classify_barcode("0-394-74312-1")
    assert barcode.kind is BarcodeType.ISBN_10
    assert barcode.isbn_13 == "9780394743127"


def test_classify_retail_upc_11_digits_has_no_isbn() -> None:
    barcode = classify_barcode("07980801295")
    assert barcode.kind is BarcodeType.UPC_A
    assert barcode.isbn_13 is None
    assert barcode.issue
    assert isbn_candidates("07980801295") == []


def test_rejects_nonbook_ean13() -> None:
    nonbook = "0079808012959"
    assert is_valid_isbn13(nonbook) is False
    assert classify_barcode(nonbook).kind is BarcodeType.EAN_13_NONBOOK
    with pytest.raises(ISBNError, match="EAN-13"):
        canonicalize_isbn(nonbook)


def test_classify_valid_upc_a_is_not_isbn() -> None:
    barcode = classify_barcode("036000291452")
    assert barcode.kind is BarcodeType.UPC_A
    assert barcode.isbn_13 is None


def test_classify_ean8_is_not_isbn() -> None:
    barcode = classify_barcode("96385074")
    assert barcode.kind is BarcodeType.EAN_8
    assert barcode.isbn_13 is None


def test_classify_indeterminate_checksum_failure() -> None:
    barcode = classify_barcode("9780394743126")
    assert barcode.kind is BarcodeType.INDETERMINATE
    assert barcode.isbn_13 is None


def test_classify_invalid_input() -> None:
    assert classify_barcode("bad").kind is BarcodeType.INVALID
    assert classify_barcode("123").kind is BarcodeType.INVALID
