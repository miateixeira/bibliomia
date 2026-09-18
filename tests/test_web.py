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