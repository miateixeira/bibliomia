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
    assert 'href="browse"' in response.text


def test_browse_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/browse.js")

    assert response.status_code == 200
    assert "loadBooks" in response.text


def test_locations_page_served(app_client: TestClient) -> None:
    response = app_client.get("/locations")

    assert response.status_code == 200
    assert 'id="location-form"' in response.text
    assert 'href="locations"' in response.text


def test_nav_links_present(app_client: TestClient) -> None:
    response = app_client.get("/")

    assert response.status_code == 200
    assert 'href="checkout"' in response.text
    assert 'href="return"' in response.text
    assert 'href="browse"' in response.text
    assert 'href="locations"' in response.text


def test_common_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/common.js")

    assert response.status_code == 200
    assert "setupScanner" in response.text
    assert "scanFile" in response.text
    assert "capture" in response.text


def test_checkout_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/checkout.js")

    assert response.status_code == 200
    assert "checkoutCopy" in response.text


def test_return_js_served(app_client: TestClient) -> None:
    response = app_client.get("/static/return.js")

    assert response.status_code == 200
    assert "returnLoan" in response.text
def test_guest_checkout_only_blocks_admin_pages(tmp_path) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.settings import Settings
    from app.db.base import Base
    from app.db.session import get_db
    from app.main import create_app

    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app = create_app(Settings(database_url=f"sqlite:///{db_path}", guest_access="checkout_only"))

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db

    with TestClient(app) as client:
        # Guest: browse/checkout/return allowed
        assert client.get("/checkout").status_code == 200
        assert client.get("/return").status_code == 200
        assert client.get("/browse").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get("/v1/books").status_code == 200
        assert client.get("/v1/access").json()["role"] == "guest"
        assert client.get("/v1/access").json()["can_manage_locations"] is False

        # Guest: admin pages redirect to browse
        root = client.get("/", follow_redirects=False)
        assert root.status_code == 302
        assert root.headers["location"].endswith("browse")
        loc = client.get("/locations", follow_redirects=False)
        assert loc.status_code == 302

        # Guest: admin/mutating endpoints blocked
        assert client.get("/v1/locations").status_code == 403
        assert client.post("/v1/locations", json={"name": "X", "code": "x"}).status_code == 403
        assert client.post("/v1/copies", json={}).status_code == 403

        # Ingress/admin: full access
        headers = {"X-Ingress-Path": "/api/hassio_ingress/abc"}
        assert client.get("/", headers=headers).status_code == 200
        assert client.get("/locations", headers=headers).status_code == 200
        assert client.get("/v1/locations", headers=headers).status_code == 200
        access = client.get("/v1/access", headers=headers).json()
        assert access["role"] == "admin"
        assert access["can_add_copy"] is True
        assert access["can_manage_locations"] is True
