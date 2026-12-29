import pytest

from app.core.access import is_guest_allowed


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/browse",
        "/checkout",
        "/return",
        "/health",
        "/favicon.ico",
        "/v1/access",
        "/v1/books",
        "/v1/books/search",
        "/v1/books/42",
        "/v1/genres",
        "/v1/genres/summary",
        "/v1/authors",
        "/v1/series",
        "/v1/locations",
        "/v1/copies",
        "/v1/copies/7",
        "/v1/borrowers",
        "/v1/loans",
        "/v1/loans/active",
        "/v1/summary",
        "/static/library.js",
        "/static/vendor/zxing_reader.wasm",
    ],
)
def test_guest_read_paths_allowed(path: str) -> None:
    assert is_guest_allowed("GET", path) is True
    assert is_guest_allowed("HEAD", path) is True


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/v1/books/resolve"),
        ("POST", "/v1/loans"),
        ("POST", "/v1/loans/12/return"),
    ],
)
def test_guest_circulation_actions_allowed(method: str, path: str) -> None:
    assert is_guest_allowed(method, path) is True


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/add"),
        ("GET", "/locations"),
        ("GET", "/docs"),
        ("GET", "/openapi.json"),
        ("GET", "/redoc"),
        ("POST", "/v1/locations"),
        ("POST", "/v1/copies"),
        ("POST", "/v1/borrowers"),
        ("POST", "/v1/books"),
        ("POST", "/v1/books/search"),
        ("POST", "/v1/books/lookup-metadata"),
        ("POST", "/v1/books/normalize-genres"),
        ("POST", "/v1/books/1/refresh-metadata"),
        ("POST", "/v1/copies/bulk-move"),
        ("POST", "/v1/copies/bulk-delete"),
        ("POST", "/v1/loans/active"),
        ("POST", "/static/library.js"),
        ("POST", "/health"),
        ("PATCH", "/v1/books/1"),
        ("PATCH", "/v1/copies/1"),
        ("PATCH", "/v1/locations/1"),
        ("PATCH", "/v1/borrowers/1"),
        ("DELETE", "/v1/copies/1"),
        ("DELETE", "/v1/locations/1"),
        ("PUT", "/v1/books/1"),
        ("GET", "/v1/books/resolve"),
        ("GET", "/v1/loans/12/return"),
        ("POST", "/v1/loans/abc/return"),
        ("GET", "/v1/books/1/refresh-metadata"),
        ("GET", "/unknown"),
    ],
)
def test_guest_admin_and_unknown_requests_denied(method: str, path: str) -> None:
    assert is_guest_allowed(method, path) is False
