from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def client(tmp_path) -> Generator[TestClient]:
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    app = create_app()

    def override_db() -> Generator[Session]:
        with TestingSessionLocal() as session:
            yield session

    def override_settings() -> Settings:
        return Settings(database_url=database_url, default_owner_name="Mia")

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = override_settings

    with TestClient(app) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_and_list_location(client: TestClient) -> None:
    response = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Test Location"

    list_response = client.get("/v1/locations")
    assert list_response.status_code == 200
    assert [item["code"] for item in list_response.json()] == ["test-location"]


def test_create_copy_defaults_owner_to_mia(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    response = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "book": {
                "title": "The Left Hand of Darkness",
                "authors": ["Ursula K. Le Guin"],
                "metadata_source": "manual",
            },
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["owner_name"] == "Mia"
    assert data["status"] == "available"
    assert data["book"]["title"] == "The Left Hand of Darkness"
    assert data["location"]["code"] == "test-location"


def test_resolve_rejects_invalid_isbn(client: TestClient) -> None:
    response = client.post("/v1/books/resolve", json={"isbn": "bad"})

    assert response.status_code == 400


def test_resolve_returns_guidance_for_retail_upc(client: TestClient) -> None:
    response = client.post("/v1/books/resolve", json={"isbn": "07980801295"})

    assert response.status_code == 200
    data = response.json()
    assert data["found_existing"] is False
    assert data["isbn_13"] is None
    assert data["book"] is None
    assert data["kind"] == "upc_a"
    assert data["candidates"] == []
    assert any("ISBN" in warning for warning in data["warnings"])


def test_resolve_returns_candidates_for_isbn10(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "book": {"title": "Test Book", "metadata_source": "manual"},
        },
    )

    response = client.post("/v1/books/resolve", json={"isbn": "0-394-74312-1"})

    assert response.status_code == 200
    data = response.json()
    assert data["kind"] == "isbn_10"
    assert data["isbn_13"] == "9780394743127"
    assert data["candidates"] == ["9780394743127"]
    assert data["found_existing"] is True
    assert data["book"]["title"] == "Test Book"


def test_list_copies_filters_by_isbn(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    )

    matching = client.get("/v1/copies", params={"isbn": "9780394743127"})
    assert matching.status_code == 200
    copies = matching.json()
    assert len(copies) == 1
    assert copies[0]["book"]["title"] == "The Left Hand of Darkness"

    no_match = client.get("/v1/copies", params={"isbn": "9780441478125"})
    assert no_match.status_code == 200
    assert no_match.json() == []

    invalid = client.get("/v1/copies", params={"isbn": "bad"})
    assert invalid.status_code == 400
