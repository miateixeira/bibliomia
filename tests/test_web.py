import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def app_client() -> TestClient:
    with TestClient(create_app()) as test_client:
        yield test_client


def test_index_page_served(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert "Bibliomia" in response.text
    assert "scan" in response.text.lower()


def test_app_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/app.js")

    assert response.status_code == 200
    assert "resolveBarcode" in response.text


def test_add_copy_form_present(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert "Save copy" in response.text
    assert 'id="save-location"' in response.text
    assert 'id="book-title"' in response.text


def test_vendor_scanner_served(app_client: TestClient) -> None:
    response = app_client.get("/static/vendor/html5-qrcode.min.js")

    assert response.status_code == 200


def test_api_still_routes_under_v1(app_client: TestClient) -> None:
    assert app_client.get("/health").status_code == 200


def test_checkout_page_served(app_client: TestClient) -> None:
    response = app_client.get("/checkout")

    assert response.status_code == 200
    assert 'id="borrower-name"' in response.text
    assert 'id="due-input"' in response.text


def test_return_page_served(app_client: TestClient) -> None:
    response = app_client.get("/return")

    assert response.status_code == 200
    assert "check it back in" in response.text


def test_browse_page_served(app_client: TestClient) -> None:
    response = app_client.get("/browse")

    assert response.status_code == 200
    assert 'id="search-input"' in response.text
    assert 'href="/browse"' in response.text


def test_browse_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/browse.js")

    assert response.status_code == 200
    assert "loadBooks" in response.text


def test_nav_links_present(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert 'href="/checkout"' in response.text
    assert 'href="/return"' in response.text


def test_common_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/common.js")

    assert response.status_code == 200
    assert "setupScanner" in response.text


def test_checkout_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/checkout.js")

    assert response.status_code == 200
    assert "checkoutCopy" in response.text


def test_return_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/return.js")

    assert response.status_code == 200
    assert "returnLoan" in response.text