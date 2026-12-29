from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.version import APP_VERSION


@pytest.fixture
def engine(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture
def db_session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture
def client(engine, db_session_factory) -> Generator[TestClient]:
    app = create_app()

    def override_db() -> Generator[Session]:
        with db_session_factory() as session:
            yield session

    def override_settings() -> Settings:
        return Settings(
            database_url=engine.url.render_as_string(hide_password=False),
            default_owner_name="Mia",
            household_members=["Mia", "Alex"],
        )

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = override_settings

    with TestClient(app) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": APP_VERSION}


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


def test_delete_empty_location_and_missing_location(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Spare Shelf", "code": "spare-shelf", "active": False},
    ).json()

    response = client.delete(f"/v1/locations/{location['id']}")

    assert response.status_code == 200
    assert response.json() == {"location_id": location["id"], "deleted": True}
    assert client.get("/v1/locations?include_inactive=true").json() == []
    assert client.delete(f"/v1/locations/{location['id']}").status_code == 404
    assert client.delete("/v1/locations/999999").status_code == 404


def test_delete_location_with_copies_is_rejected_until_empty(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Shelf A", "code": "shelf-a"},
    ).json()
    other = client.post(
        "/v1/locations",
        json={"name": "Shelf B", "code": "shelf-b"},
    ).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()

    blocked = client.delete(f"/v1/locations/{location['id']}")
    assert blocked.status_code == 409
    assert "1 copy is still assigned" in blocked.json()["detail"]
    assert "Move or remove them first." in blocked.json()["detail"]
    assert [item["code"] for item in client.get("/v1/locations").json()] == [
        "shelf-a",
        "shelf-b",
    ]

    # Inactive locations with copies are still protected.
    client.patch(
        f"/v1/locations/{location['id']}",
        json={
            "name": "Shelf A",
            "code": "shelf-a",
            "notes": None,
            "sort_order": 0,
            "active": False,
        },
    )
    blocked_inactive = client.delete(f"/v1/locations/{location['id']}")
    assert blocked_inactive.status_code == 409
    assert "Move or remove them first." in blocked_inactive.json()["detail"]

    moved = client.patch(f"/v1/copies/{copy['id']}", json={"location_id": other["id"]})
    assert moved.status_code == 200

    deleted = client.delete(f"/v1/locations/{location['id']}")
    assert deleted.status_code == 200
    assert [item["code"] for item in client.get("/v1/locations").json()] == ["shelf-b"]


def test_delete_location_with_child_locations_is_rejected(client: TestClient) -> None:
    parent = client.post(
        "/v1/locations",
        json={"name": "Bookcase", "code": "bookcase"},
    ).json()
    child = client.post(
        "/v1/locations",
        json={"name": "Top Shelf", "code": "bookcase-top", "parent_id": parent["id"]},
    ).json()

    blocked = client.delete(f"/v1/locations/{parent['id']}")
    assert blocked.status_code == 409
    assert "child locations" in blocked.json()["detail"]

    assert client.delete(f"/v1/locations/{child['id']}").status_code == 200
    assert client.delete(f"/v1/locations/{parent['id']}").status_code == 200


def test_create_copy_with_owner(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    response = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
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


def test_create_copy_requires_owner(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    response = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    )

    assert response.status_code == 422


def test_create_copy_rejects_owner_outside_household(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    response = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Someone Else",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    )

    assert response.status_code == 400
    assert "household members" in response.json()["detail"]


def test_create_copy_accepts_ha_discovered_owner(client: TestClient, monkeypatch) -> None:
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members, "_ha_person_entries", lambda: [("person.reader", "HA Reader")]
    )
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    response = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "ha reader",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()["owner_name"] == "HA Reader"
    listed = client.get("/v1/books", params={"owner": "HA Reader"}).json()
    assert [book["title"] for book in listed] == ["The Left Hand of Darkness"]


def test_owner_settings_lists_and_saves_ha_person_selection(
    client: TestClient, monkeypatch
) -> None:
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.alex", "Alex"),
            ("person.test", "Test"),
            ("person.mia", "Mia"),
        ],
    )

    initial = client.get("/v1/owner-settings")
    assert initial.status_code == 200
    data = initial.json()
    assert data["has_saved_selection"] is False
    assert data["selection_source"] == "all"
    assert data["fallback_members"] == ["Mia", "Alex"]
    assert [(p["entity_id"], p["selected"]) for p in data["persons"]] == [
        ("person.alex", True),
        ("person.test", True),
        ("person.mia", True),
    ]

    updated = client.put(
        "/v1/owner-settings",
        json={"entity_ids": ["person.alex", "person.mia"]},
    )
    assert updated.status_code == 200
    saved = updated.json()
    assert saved["has_saved_selection"] is True
    assert saved["selection_source"] == "app"
    assert [(p["entity_id"], p["selected"]) for p in saved["persons"]] == [
        ("person.alex", True),
        ("person.test", False),
        ("person.mia", True),
    ]

    reloaded = client.get("/v1/owner-settings").json()
    assert reloaded["has_saved_selection"] is True
    assert [p["entity_id"] for p in reloaded["persons"] if p["selected"]] == [
        "person.alex",
        "person.mia",
    ]

    access = client.get("/v1/access", headers={"X-Ingress-Path": "/"}).json()
    assert access["household_members"] == ["Alex", "Mia"]
    assert access["default_owner_name"] == "Mia"


def test_owner_settings_saved_selection_controls_copy_validation(
    client: TestClient, monkeypatch
) -> None:
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [
            ("person.reader", "HA Reader"),
            ("person.test", "Test"),
        ],
    )
    response = client.put("/v1/owner-settings", json={"entity_ids": ["person.reader"]})
    assert response.status_code == 200

    location = client.post(
        "/v1/locations",
        json={"name": "Shelf A", "code": "shelf-a"},
    ).json()
    accepted = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "ha reader",
            "book": {"title": "Selected Owner Book", "metadata_source": "manual"},
        },
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["owner_name"] == "HA Reader"

    rejected = client.post(
        "/v1/copies",
        json={
            "isbn": "0-553-29335-4",
            "location_id": location["id"],
            "owner_name": "Test",
            "book": {"title": "Filtered Owner Book", "metadata_source": "manual"},
        },
    )
    assert rejected.status_code == 400


def test_owner_settings_rejects_unknown_person_and_resets(
    client: TestClient, monkeypatch
) -> None:
    from app.services import ha_members

    monkeypatch.setattr(
        ha_members,
        "_ha_person_entries",
        lambda: [("person.alex", "Alex"), ("person.test", "Test")],
    )
    unknown = client.put(
        "/v1/owner-settings", json={"entity_ids": ["person.unknown"]}
    )
    assert unknown.status_code == 400
    assert "Unknown Home Assistant person" in unknown.json()["detail"]

    assert (
        client.put("/v1/owner-settings", json={"entity_ids": ["person.alex"]}).status_code
        == 200
    )
    reset = client.delete("/v1/owner-settings")
    assert reset.status_code == 200
    data = reset.json()
    assert data["has_saved_selection"] is False
    assert data["selection_source"] == "all"
    assert all(person["selected"] for person in data["persons"])


def test_move_copy_to_different_location(client: TestClient) -> None:
    shelf_a = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    shelf_b = client.post("/v1/locations", json={"name": "Shelf B", "code": "shelf-b"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf_a["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()

    response = client.patch(f"/v1/copies/{copy['id']}", json={"location_id": shelf_b["id"]})

    assert response.status_code == 200
    assert response.json()["location"]["id"] == shelf_b["id"]
    assert response.json()["location"]["name"] == "Shelf B"

    listed = client.get("/v1/copies", params={"isbn": "9780441478125"}).json()
    assert listed[0]["location"]["id"] == shelf_b["id"]


def test_move_copy_rejects_unknown_location(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()

    response = client.patch(f"/v1/copies/{copy['id']}", json={"location_id": 999999})

    assert response.status_code == 404


def test_delete_copy_removes_book_when_last_copy_removed(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    book_id = copy["book_id"]

    response = client.delete(f"/v1/copies/{copy['id']}")

    assert response.status_code == 200
    assert response.json() == {"copy_id": copy["id"], "book_id": book_id, "book_deleted": True}
    assert client.get("/v1/copies", params={"isbn": "9780441478125"}).json() == []
    assert client.get(f"/v1/books/{book_id}").status_code == 404
    assert client.get("/v1/books").json() == []


def test_delete_copy_keeps_book_when_other_copies_remain(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    first = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "inventory_code": "copy-1",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    second = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "inventory_code": "copy-2",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()

    response = client.delete(f"/v1/copies/{first['id']}")

    assert response.status_code == 200
    assert response.json()["book_deleted"] is False
    assert client.get(f"/v1/books/{first['book_id']}").status_code == 200
    remaining = client.get("/v1/copies", params={"isbn": "9780441478125"}).json()
    assert [item["id"] for item in remaining] == [second["id"]]


def test_delete_copy_allows_returned_loan_history(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    ).json()
    assert "id" in loan
    returned = client.post(f"/v1/loans/{loan['id']}/return", json={"return_note": "done"})
    assert returned.status_code == 200

    response = client.delete(f"/v1/copies/{copy['id']}")

    assert response.status_code == 200
    assert response.json()["book_deleted"] is True
    assert client.get(f"/v1/books/{copy['book_id']}").status_code == 404


def test_delete_checked_out_copy_is_blocked(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    )
    assert loan.status_code == 201

    response = client.delete(f"/v1/copies/{copy['id']}")

    assert response.status_code == 409
    assert "checked-out" in response.json()["detail"].lower()
    assert client.get(f"/v1/books/{copy['book_id']}").status_code == 200
    assert len(client.get("/v1/copies", params={"isbn": "9780441478125"}).json()) == 1


def test_list_books_filters_by_owner_location_and_availability(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Mia's Book", "metadata_source": "manual"},
        },
    )
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Alex",
            "book": {"title": "Alex's Book", "metadata_source": "manual"},
        },
    )

    by_owner = client.get("/v1/books", params={"owner": "Alex"})
    assert by_owner.status_code == 200
    assert [book["title"] for book in by_owner.json()] == ["Alex's Book"]

    by_location = client.get(
        "/v1/books", params={"location_id": location["id"], "available": "true"}
    )
    assert [book["title"] for book in by_location.json()] == ["Alex's Book", "Mia's Book"]


def test_list_books_includes_copy_availability_counts(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()

    first_copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Book A", "metadata_source": "manual"},
        },
    ).json()
    second_copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "owner_name": "Alex",
            "book": {"title": "Book A", "metadata_source": "manual"},
        },
    )
    assert second_copy.status_code == 201, second_copy.text
    assert second_copy.json()["book_id"] == first_copy["book_id"]
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Book B", "metadata_source": "manual"},
        },
    )
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": second_copy.json()["id"],
            "borrower": {"display_name": "Sam", "email": "s@example.com"},
        },
    )
    assert loan.status_code == 201, loan.text

    response = client.get("/v1/books")
    assert response.status_code == 200
    by_title = {book["title"]: book for book in response.json()}

    assert by_title["Book A"]["total_copies"] == 2
    assert by_title["Book A"]["available_copies"] == 1
    assert by_title["Book A"]["checked_out_copies"] == 1
    assert by_title["Book B"]["total_copies"] == 1
    assert by_title["Book B"]["available_copies"] == 1
    assert by_title["Book B"]["checked_out_copies"] == 0

    # Single-book detail endpoint remains backward compatible.
    detail = client.get(f"/v1/books/{first_copy['book_id']}")
    assert detail.status_code == 200
    assert "available_copies" not in detail.json()


def test_resolve_rejects_invalid_isbn(client: TestClient) -> None:
    response = client.post("/v1/books/resolve", json={"isbn": "bad"})

    assert response.status_code == 400

def test_reference_only_book_cannot_be_checked_out(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "Reference Dictionary",
                "reference_only": True,
                "metadata_source": "manual",
            },
        },
    ).json()
    assert copy["book"]["reference_only"] is True
    assert client.get(f"/v1/books/{copy['book_id']}").json()["reference_only"] is True

    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    )
    assert loan.status_code == 409
    assert "reference-only" in loan.json()["detail"].lower()

    patched = client.patch(f"/v1/books/{copy['book_id']}", json={"reference_only": False})
    assert patched.status_code == 200
    assert patched.json()["reference_only"] is False
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    )
    assert loan.status_code == 201


def test_create_copy_without_isbn_creates_manual_book(
    client: TestClient, monkeypatch
) -> None:
    from app.api import routes as routes_module

    async def fake_resolve_title_author(self, title, authors=None):
        assert title == "A Book With No ISBN"
        assert authors == ["Unknown Author"]
        return None

    monkeypatch.setattr(
        routes_module.MetadataResolver, "resolve_title_author", fake_resolve_title_author
    )
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    response = client.post(
        "/v1/copies",
        json={
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "A Book With No ISBN",
                "authors": ["Unknown Author"],
                "published_date": "1920",
                "metadata_source": "manual",
            },
        },
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["book"]["title"] == "A Book With No ISBN"
    assert data["book"]["identifiers"] == []
    book_id = data["book_id"]
    assert client.get(f"/v1/books/{book_id}").json()["identifiers"] == []
    refresh = client.post(f"/v1/books/{book_id}/refresh-metadata")
    assert refresh.status_code == 200
    assert refresh.json()["source"] is None
    assert refresh.json()["proposed_book"] is None
    assert "No metadata found" in refresh.json()["warnings"][0]


def test_lookup_metadata_by_title_and_author(client: TestClient, monkeypatch) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookBase, CoverOption, MetadataFieldOption
    from app.services.metadata import MetadataResult

    seen = {}

    async def fake_resolve_title_author(self, title, authors=None):
        seen["title"] = title
        seen["authors"] = authors
        return MetadataResult(
            source="google_books",
            book=BookBase(
                title="Manual Older Book",
                authors=["Jane Doe"],
                publisher="Google Press",
                published_date="1921",
                cover_url="https://covers.example/google.jpg",
                description="A summary.",
                metadata_source="google_books",
            ),
            warnings=[],
            cover_candidates=[
                CoverOption(
                    url="https://covers.example/google.jpg",
                    source="google_books",
                    label="Google Books",
                )
            ],
            field_options=[
                MetadataFieldOption(
                    field="publisher",
                    value="Google Press",
                    source="google_books",
                    label="Google Books",
                    is_default=True,
                ),
                MetadataFieldOption(
                    field="publisher",
                    value="Open Library Press",
                    source="open_library",
                    label="Open Library",
                ),
            ],
        )

    monkeypatch.setattr(
        routes_module.MetadataResolver, "resolve_title_author", fake_resolve_title_author
    )
    response = client.post(
        "/v1/books/lookup-metadata",
        json={"title": " Manual Older Book ", "authors": ["Jane Doe"]},
    )

    assert response.status_code == 200, response.text
    assert seen == {"title": "Manual Older Book", "authors": ["Jane Doe"]}
    data = response.json()
    assert data["source"] == "google_books"
    assert data["proposed_book"]["title"] == "Manual Older Book"
    assert data["proposed_book"]["publisher"] == "Google Press"
    assert [cover["url"] for cover in data["cover_candidates"]] == [
        "https://covers.example/google.jpg"
    ]
    assert [option["value"] for option in data["metadata_options"]] == [
        "Google Press",
        "Open Library Press",
    ]

    blank = client.post("/v1/books/lookup-metadata", json={"title": "   "})
    assert blank.status_code == 400


def test_refresh_metadata_without_isbn_uses_title_and_author(client: TestClient, monkeypatch) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookBase
    from app.services.metadata import MetadataResult

    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "No ISBN Book",
                "authors": ["Manual Author"],
                "metadata_source": "manual",
            },
        },
    ).json()
    seen = {}

    async def fake_resolve_title_author(self, title, authors=None):
        seen["title"] = title
        seen["authors"] = authors
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title="No ISBN Book",
                authors=["Manual Author"],
                published_date="1955",
                description="Found summary.",
                metadata_source="open_library",
            ),
            warnings=[],
        )

    monkeypatch.setattr(
        routes_module.MetadataResolver, "resolve_title_author", fake_resolve_title_author
    )
    response = client.post(f"/v1/books/{copy['book_id']}/refresh-metadata")

    assert response.status_code == 200, response.text
    assert seen == {"title": "No ISBN Book", "authors": ["Manual Author"]}
    data = response.json()
    assert data["source"] == "open_library"
    assert data["proposed_book"]["published_date"] == "1955"
    assert data["proposed_book"]["description"] == "Found summary."


def test_search_books_requires_a_query(client: TestClient) -> None:
    response = client.get("/v1/books/search")

    assert response.status_code == 400


def test_search_books_returns_candidates(client: TestClient, monkeypatch) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookSearchResult

    async def fake_search(self, *, query=None, title=None, author=None):
        assert title == "Dune"
        assert author == "Herbert"
        return [
            BookSearchResult(
                source="open_library",
                title="Dune",
                authors=["Frank Herbert"],
                published_date="1965",
                isbn_13="9780441172719",
                metadata_source="open_library",
            )
        ]

    monkeypatch.setattr(routes_module.MetadataResolver, "search", fake_search)
    response = client.get("/v1/books/search", params={"title": "Dune", "author": "Herbert"})

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Dune"
    assert data[0]["isbn_13"] == "9780441172719"


def test_resolve_includes_cover_candidates(client: TestClient, monkeypatch) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookBase, CoverOption, MetadataFieldOption
    from app.services.metadata import MetadataResult

    async def fake_resolve(self, isbn_13: str):
        return MetadataResult(
            source="hardcover",
            book=BookBase(
                title="Cover Book",
                cover_url="https://covers.example/hardcover.jpg",
                metadata_source="hardcover",
            ),
            warnings=[],
            cover_candidates=[
                CoverOption(
                    url="https://covers.example/hardcover.jpg",
                    source="hardcover",
                    label="Hardcover",
                ),
                CoverOption(
                    url="https://covers.example/openlibrary.jpg",
                    source="open_library",
                    label="Open Library",
                ),
            ],
            field_options=[
                MetadataFieldOption(
                    field="title",
                    value="Cover Book",
                    source="hardcover",
                    label="Hardcover",
                    sources=["hardcover"],
                    is_default=True,
                ),
                MetadataFieldOption(
                    field="title",
                    value="Alternate Title",
                    source="open_library",
                    label="Open Library",
                    sources=["open_library"],
                ),
            ],
        )

    monkeypatch.setattr(routes_module.MetadataResolver, "resolve", fake_resolve)
    response = client.post("/v1/books/resolve", json={"isbn": "9780140449136"})

    assert response.status_code == 200
    data = response.json()
    assert [cover["url"] for cover in data["cover_candidates"]] == [
        "https://covers.example/hardcover.jpg",
        "https://covers.example/openlibrary.jpg",
    ]
    assert data["cover_candidates"][0]["source"] == "hardcover"
    assert [option["value"] for option in data["metadata_options"]] == [
        "Cover Book",
        "Alternate Title",
    ]
    assert data["metadata_options"][0]["is_default"] is True


def test_publication_dates_are_stored_as_year_only(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "The Left Hand of Darkness",
                "published_date": "March 15, 1969",
                "metadata_source": "manual",
            },
        },
    ).json()
    book_id = copy["book_id"]
    assert copy["book"]["published_date"] == "1969"
    assert client.get(f"/v1/books/{book_id}").json()["published_date"] == "1969"

    patched = client.patch(f"/v1/books/{book_id}", json={"published_date": "2004-09-30"})
    assert patched.status_code == 200
    assert patched.json()["published_date"] == "2004"
    assert client.get(f"/v1/books/{book_id}").json()["published_date"] == "2004"


def test_book_genres_saved_and_filterable(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "The Left Hand of Darkness",
                "authors": ["Ursula K. Le Guin"],
                "genres": ["sci-fi", "science fiction", "Custom Genre", "custom genre"],
                "metadata_source": "manual",
            },
        },
    )

    books = client.get("/v1/books", params={"genre": "science"}).json()
    assert len(books) == 1
    assert books[0]["genres"] == ["Science Fiction", "Custom Genre"]

    genres = client.get("/v1/genres").json()
    assert genres == ["Custom Genre", "Science Fiction"]
    assert "Fantasy" not in genres

    all_genres = client.get("/v1/genres", params={"include_canonical": "true"}).json()
    assert "Fantasy" in all_genres
    assert "Custom Genre" in all_genres


def test_normalize_library_genres_endpoint_cleans_existing_values(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "The Left Hand of Darkness",
                "genres": ["Science fiction", "Large type books", "Speculative fiction"],
                "metadata_source": "manual",
            },
        },
    ).json()
    book_id = copy["book_id"]
    assert "Large type books" in client.get(f"/v1/books/{book_id}").json()["genres"]

    response = client.post("/v1/books/normalize-genres")

    assert response.status_code == 200
    assert response.json() == {"updated_books": 1, "total_books": 1}
    assert client.get(f"/v1/books/{book_id}").json()["genres"] == ["Science Fiction"]


def test_book_sort_by_author(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    for isbn, title, author in [
        ("0-441-47812-3", "The Left Hand of Darkness", "Ursula K. Le Guin"),
        ("0-553-29335-4", "Foundation", "Isaac Asimov"),
    ]:
        client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {"title": title, "authors": [author], "metadata_source": "manual"},
            },
        )

    books = client.get("/v1/books", params={"sort": "author"}).json()
    assert [b["title"] for b in books] == ["Foundation", "The Left Hand of Darkness"]

def test_book_series_saved_filtered_sorted_and_listed(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    for isbn, title, position in [
        ("0-441-47812-3", "Series Book Two", "2"),
        ("0-553-29335-4", "Series Book One", "1"),
        ("0-394-74312-1", "Standalone Book", None),
    ]:
        response = client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {
                    "title": title,
                    "series_name": "Test Series" if position else None,
                    "series_position": position,
                    "metadata_source": "manual",
                },
            },
        )
        assert response.status_code == 201, response.text

    filtered = client.get("/v1/books", params={"series": "Test Series"}).json()
    assert [book["title"] for book in filtered] == ["Series Book One", "Series Book Two"]

    sorted_books = client.get("/v1/books", params={"sort": "series"}).json()
    assert [book["title"] for book in sorted_books] == [
        "Series Book One",
        "Series Book Two",
        "Standalone Book",
    ]
    assert sorted_books[0]["series_position"] == "1"

    series = client.get("/v1/series").json()
    assert series == ["Test Series"]


def test_series_filter_matches_spelling_variants(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    for isbn, title, series in [
        ("0-441-47812-3", "Variant One", "Legacy of Orïsha"),
        ("0-553-29335-4", "Variant Two", "The Orisha Legacy"),
    ]:
        response = client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {"title": title, "series_name": series, "metadata_source": "manual"},
            },
        )
        assert response.status_code == 201, response.text

    books = client.get("/v1/books", params={"series": "Legacy of Orïsha"}).json()
    assert sorted(book["title"] for book in books) == ["Variant One", "Variant Two"]

    series = client.get("/v1/series").json()
    assert series == ["Legacy of Orïsha"]


def test_author_filter_authors_list_and_genre_summary(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    for isbn, title, author, genres in [
        ("0-441-47812-3", "Book A", "Ursula K. Le Guin", ["Science Fiction", "Fiction"]),
        ("0-553-29335-4", "Book B", "Ursula K. Le Guin", ["Science Fiction"]),
        ("0-394-74312-1", "Book C", "Frank Herbert", ["Science Fiction"]),
    ]:
        response = client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {
                    "title": title,
                    "authors": [author],
                    "genres": genres,
                    "metadata_source": "manual",
                },
            },
        )
        assert response.status_code == 201, response.text

    filtered = client.get("/v1/books", params={"author": "Ursula K. Le Guin"}).json()
    assert sorted(book["title"] for book in filtered) == ["Book A", "Book B"]

    authors = client.get("/v1/authors").json()
    by_name = {item["name"]: item["count"] for item in authors}
    assert by_name == {"Frank Herbert": 1, "Ursula K. Le Guin": 2}

    genre_summary = client.get("/v1/genres/summary").json()
    by_genre = {item["name"]: item["count"] for item in genre_summary}
    assert by_genre == {"Fiction": 1, "Science Fiction": 3}


def test_book_sort_by_author_uses_surname_not_first_name(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    for isbn, title, author in [
        ("0-441-47812-3", "Zeller Book", "Alice Zeller"),
        ("0-553-29335-4", "Adams Book", "Zoe Adams"),
        ("0-394-74312-1", "Le Guin Comma", "Le Guin, Ursula K."),
        ("0-14-044913-2", "Le Guin Natural", "Ursula K. Le Guin"),
    ]:
        response = client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": location["id"],
                "owner_name": "Mia",
                "book": {"title": title, "authors": [author], "metadata_source": "manual"},
            },
        )
        assert response.status_code == 201, response.text

    books = client.get("/v1/books", params={"sort": "author"}).json()
    assert [book["title"] for book in books] == [
        "Adams Book",
        "Le Guin Comma",
        "Le Guin Natural",
        "Zeller Book",
    ]


def test_book_sort_recently_added_and_recent_activity(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    first = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "First Book", "metadata_source": "manual"},
        },
    ).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-553-29335-4",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Second Book", "metadata_source": "manual"},
        },
    )

    recently_added = client.get("/v1/books", params={"sort": "recently_added"}).json()
    assert len(recently_added) == 2

    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": first["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    ).json()
    assert client.get("/v1/books", params={"sort": "recent_activity"}).json()[0]["title"] == "First Book"
    assert client.post(f"/v1/loans/{loan['id']}/return", json={}).status_code == 200
    assert client.get("/v1/books", params={"sort": "recent_activity"}).json()[0]["title"] == "First Book"


def test_loan_history_query_by_copy(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    ).json()
    assert client.post(f"/v1/loans/{loan['id']}/return", json={"return_note": "fine"}).status_code == 200

    history = client.get("/v1/loans", params={"copy_id": copy["id"]})
    assert history.status_code == 200
    items = history.json()
    assert len(items) == 1
    assert items[0]["borrower"]["display_name"] == "Alex Reader"
    assert items[0]["returned_at"] is not None
    assert items[0]["return_note"] == "fine"


def test_bulk_move_copies(client: TestClient) -> None:
    shelf_a = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    shelf_b = client.post("/v1/locations", json={"name": "Shelf B", "code": "shelf-b"}).json()
    copy_ids = []
    for isbn, title in [
        ("0-441-47812-3", "Book One"),
        ("0-553-29335-4", "Book Two"),
    ]:
        copy = client.post(
            "/v1/copies",
            json={
                "isbn": isbn,
                "location_id": shelf_a["id"],
                "owner_name": "Mia",
                "book": {"title": title, "metadata_source": "manual"},
            },
        ).json()
        copy_ids.append(copy["id"])

    response = client.post(
        "/v1/copies/bulk-move",
        json={"copy_ids": copy_ids + [999999], "location_id": shelf_b["id"]},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["succeeded"] == copy_ids
    assert data["failed"] == [{"copy_id": 999999, "detail": "Copy not found."}]
    for copy_id in copy_ids:
        assert client.get(f"/v1/copies/{copy_id}").json()["location"]["id"] == shelf_b["id"]


def test_bulk_delete_copies_skips_checked_out_and_deletes_orphan_books(client: TestClient) -> None:
    shelf = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    available = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "Available Book", "metadata_source": "manual"},
        },
    ).json()
    checked_out = client.post(
        "/v1/copies",
        json={
            "isbn": "0-553-29335-4",
            "location_id": shelf["id"],
            "owner_name": "Mia",
            "book": {"title": "Checked Out Book", "metadata_source": "manual"},
        },
    ).json()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": checked_out["id"],
            "borrower": {"display_name": "Alex Reader", "email": "alex@example.com"},
        },
    )
    assert loan.status_code == 201

    response = client.post(
        "/v1/copies/bulk-delete",
        json={"copy_ids": [available["id"], checked_out["id"]]},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["succeeded"] == [available["id"]]
    assert data["failed"][0]["copy_id"] == checked_out["id"]
    assert "checked-out" in data["failed"][0]["detail"].lower()
    assert data["deleted_book_ids"] == [available["book_id"]]
    assert client.get(f"/v1/books/{available['book_id']}").status_code == 404
    assert client.get(f"/v1/books/{checked_out['book_id']}").status_code == 200
    assert len(client.get("/v1/loans", params={"copy_id": checked_out["id"]}).json()) == 1


def test_book_description_normalizes_unicode_diacritics(client: TestClient) -> None:
    import unicodedata

    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    decomposed = unicodedata.normalize("NFD", "Zélie Adebola remembers the night the magic disappeared.")
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "Children of Blood and Bone",
                "description": "ZÃ©lie Adebola remembers the night the magic disappeared.",
                "metadata_source": "manual",
            },
        },
    ).json()
    assert copy["book"]["description"] == "Zélie Adebola remembers the night the magic disappeared."

    patched = client.patch(f"/v1/books/{copy['book_id']}", json={"description": decomposed})
    assert patched.status_code == 200
    assert patched.json()["description"] == "Zélie Adebola remembers the night the magic disappeared."


def test_update_book_metadata_and_genres(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Old Title", "metadata_source": "manual"},
        },
    ).json()
    book_id = copy["book_id"]

    response = client.patch(
        f"/v1/books/{book_id}",
        json={
            "title": "New Title",
            "authors": ["Ursula K. Le Guin"],
            "genres": ["Science fiction", "science fiction", "Fiction"],
            "publisher": "Ace Books",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "New Title"
    assert data["authors"] == ["Ursula K. Le Guin"]
    assert data["genres"] == ["Science Fiction", "Fiction"]
    assert data["publisher"] == "Ace Books"

    books = client.get("/v1/books", params={"genre": "science fiction"}).json()
    assert [book["title"] for book in books] == ["New Title"]


def test_resolve_existing_includes_existing_copies(client: TestClient) -> None:
    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    )

    response = client.post("/v1/books/resolve", json={"isbn": "9780441478125"})

    assert response.status_code == 200
    data = response.json()
    assert data["found_existing"] is True
    assert len(data["existing_copies"]) == 1
    copy = data["existing_copies"][0]
    assert copy["location"]["name"] == "Shelf A"
    assert copy["owner_name"] == "Mia"


def test_resolve_flags_possible_duplicate_under_different_isbn(
    client: TestClient, monkeypatch
) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookBase
    from app.services.metadata import MetadataResult

    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    existing = client.post(
        "/v1/copies",
        json={
            "isbn": "9780441478125",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {
                "title": "The Left Hand of Darkness",
                "authors": ["Ursula K. Le Guin"],
                "metadata_source": "manual",
            },
        },
    ).json()

    async def fake_resolve(self, isbn_13: str):
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title="The Left Hand of Darkness",
                authors=["Ursula K. Le Guin"],
                metadata_source="open_library",
            ),
            warnings=[],
        )

    monkeypatch.setattr(routes_module.MetadataResolver, "resolve", fake_resolve)
    response = client.post("/v1/books/resolve", json={"isbn": "9780553293357"})

    assert response.status_code == 200
    data = response.json()
    assert data["found_existing"] is False
    assert [book["id"] for book in data["possible_duplicates"]] == [existing["book_id"]]
    assert any("Possible duplicate" in warning for warning in data["warnings"])


def test_refresh_book_metadata_previews_provider_result(
    client: TestClient, monkeypatch
) -> None:
    from app.api import routes as routes_module
    from app.api.schemas import BookBase, CoverOption
    from app.services.metadata import MetadataResult

    location = client.post("/v1/locations", json={"name": "Shelf A", "code": "shelf-a"}).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": "9780441478125",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Old Title", "metadata_source": "manual"},
        },
    ).json()

    async def fake_resolve(self, isbn_13: str):
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title="The Left Hand of Darkness",
                authors=["Ursula K. Le Guin"],
                genres=["Science fiction"],
                metadata_source="open_library",
            ),
            warnings=[],
            cover_candidates=[
                CoverOption(url="https://covers.example/a.jpg", source="open_library", label="Open Library"),
                CoverOption(url="https://covers.example/b.jpg", source="google_books", label="Google Books"),
            ],
        )

    monkeypatch.setattr(routes_module.MetadataResolver, "resolve", fake_resolve)
    response = client.post(f"/v1/books/{copy['book_id']}/refresh-metadata")

    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "open_library"
    assert data["current_book"]["title"] == "Old Title"
    assert data["proposed_book"]["title"] == "The Left Hand of Darkness"
    assert data["proposed_book"]["genres"] == ["Science fiction"]
    assert [cover["url"] for cover in data["cover_candidates"]] == [
        "https://covers.example/a.jpg",
        "https://covers.example/b.jpg",
    ]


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
            "owner_name": "Mia",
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
            "owner_name": "Mia",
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


def _create_copy(client: TestClient, isbn: str = "0-394-74312-1") -> dict:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    copy = client.post(
        "/v1/copies",
        json={
            "isbn": isbn,
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "The Left Hand of Darkness", "metadata_source": "manual"},
        },
    ).json()
    return copy


def test_list_copies_filters_by_book_id(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    first = client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Book A", "metadata_source": "manual"},
        },
    ).json()
    second = client.post(
        "/v1/copies",
        json={
            "isbn": "0-441-47812-3",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "Book B", "metadata_source": "manual"},
        },
    ).json()

    response = client.get("/v1/copies", params={"book_id": first["book_id"]})

    assert response.status_code == 200
    assert [copy["id"] for copy in response.json()] == [first["id"]]

    none = client.get("/v1/copies", params={"book_id": second["book_id"] + 1000})
    assert none.status_code == 200
    assert none.json() == []


def test_list_books_searches_subtitle(client: TestClient) -> None:
    location = client.post(
        "/v1/locations",
        json={"name": "Test Location", "code": "test-location"},
    ).json()
    client.post(
        "/v1/copies",
        json={
            "isbn": "0-394-74312-1",
            "location_id": location["id"],
            "owner_name": "Mia",
            "book": {"title": "A Day", "subtitle": "Winter's Tale", "metadata_source": "manual"},
        },
    )

    response = client.get("/v1/books", params={"q": "winter"})

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["title"] == "A Day"


def test_create_borrower_requires_contact(client: TestClient) -> None:
    response = client.post("/v1/borrowers", json={"display_name": "Sam"})

    assert response.status_code == 422


def test_create_borrower_normalizes_contacts(client: TestClient) -> None:
    response = client.post(
        "/v1/borrowers",
        json={"display_name": "Sam", "phone": "555-0100", "email": "Sam@Home.io"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["phone"] == "5550100"
    assert data["email"] == "sam@home.io"
    assert data["active"] is True


def test_create_borrower_rejects_duplicate_contact(client: TestClient) -> None:
    client.post("/v1/borrowers", json={"display_name": "Sam", "phone": "555-0100"})

    response = client.post("/v1/borrowers", json={"display_name": "Sammy", "phone": "555 0100"})

    assert response.status_code == 409


def test_patch_borrower(client: TestClient) -> None:
    borrower = client.post(
        "/v1/borrowers", json={"display_name": "Sam", "email": "sam@home.io"}
    ).json()

    response = client.patch(
        f"/v1/borrowers/{borrower['id']}",
        json={"display_name": "Samantha", "phone": "555-0200"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == "Samantha"
    assert data["phone"] == "5550200"
    assert data["email"] == "sam@home.io"


def test_checkout_auto_resolves_existing_borrower_by_contact(client: TestClient) -> None:
    copy = _create_copy(client)
    client.post("/v1/borrowers", json={"display_name": "Sam", "phone": "555-0100"})

    response = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Sam", "phone": "555 0100"},
        },
    )

    assert response.status_code == 201
    assert response.json()["borrower"]["display_name"] == "Sam"
    assert len(client.get("/v1/borrowers").json()) == 1


def test_checkout_auto_resolves_by_unique_name(client: TestClient) -> None:
    copy = _create_copy(client)
    client.post("/v1/borrowers", json={"display_name": "Sam", "email": "sam@home.io"})

    response = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "sam"}},
    )

    assert response.status_code == 201
    assert response.json()["borrower"]["id"] == 1


def test_checkout_creates_new_borrower_with_contact(client: TestClient) -> None:
    copy = _create_copy(client)

    response = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Pat", "email": "pat@home.io"},
        },
    )

    assert response.status_code == 201
    assert response.json()["borrower"]["display_name"] == "Pat"
    assert len(client.get("/v1/borrowers").json()) == 1


def test_checkout_requires_contact_for_new_borrower(client: TestClient) -> None:
    copy = _create_copy(client)

    response = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "New Person"}},
    )

    assert response.status_code == 422


def test_checkout_marks_copy_checked_out(client: TestClient) -> None:
    copy = _create_copy(client)
    borrower = client.post(
        "/v1/borrowers", json={"display_name": "Sam", "email": "sam@home.io"}
    ).json()

    response = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Sam"},
            "due_at": "2026-10-01",
            "checkout_note": "loaned",
        },
    )

    assert response.status_code == 201
    loan = response.json()
    assert loan["borrower_id"] == borrower["id"]
    assert loan["due_at"] is not None
    assert loan["checkout_note"] == "loaned"
    assert loan["copy"]["book"]["title"] == "The Left Hand of Darkness"
    assert loan["copy"]["location"]["code"] == "test-location"
    assert (
        client.get(f"/v1/copies/{copy['id']}").json()["status"] == "checked_out"
    )


def test_duplicate_checkout_rejected(client: TestClient) -> None:
    copy = _create_copy(client)
    payload = {"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}}

    assert client.post("/v1/loans", json=payload).status_code == 201
    duplicate = client.post("/v1/loans", json=payload)

    assert duplicate.status_code == 409


def test_checkout_rejects_non_available_copy(client: TestClient, db_session_factory) -> None:
    copy = _create_copy(client)
    with db_session_factory() as session:
        from app.db.models import Copy

        session.get(Copy, copy["id"]).status = "lost"
        session.commit()

    response = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}},
    )

    assert response.status_code == 409
    assert "not available" in response.json()["detail"]


def test_return_loan_reshelves_copy(client: TestClient) -> None:
    copy = _create_copy(client)
    loan = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}},
    ).json()

    response = client.post(f"/v1/loans/{loan['id']}/return", json={"return_note": "thanks"})

    assert response.status_code == 200
    data = response.json()
    assert data["returned_at"] is not None
    assert data["return_note"] == "thanks"
    assert client.get(f"/v1/copies/{copy['id']}").json()["status"] == "available"

    double = client.post(f"/v1/loans/{loan['id']}/return", json={})
    assert double.status_code == 409


def test_loan_history_and_filters(client: TestClient) -> None:
    copy = _create_copy(client)
    loan = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}},
    ).json()

    active = client.get("/v1/loans/active")
    assert active.status_code == 200
    assert [item["id"] for item in active.json()] == [loan["id"]]

    by_copy = client.get("/v1/loans", params={"copy_id": copy["id"]})
    assert len(by_copy.json()) == 1

    by_borrower = client.get("/v1/loans", params={"borrower_id": loan["borrower_id"]})
    assert len(by_borrower.json()) == 1

    client.post(f"/v1/loans/{loan['id']}/return", json={})
    returned = client.get("/v1/loans", params={"active": "false"})
    assert [item["id"] for item in returned.json()] == [loan["id"]]
    assert client.get("/v1/loans/active").json() == []


def test_active_loan_without_due_date_is_not_overdue(client: TestClient) -> None:
    copy = _create_copy(client)
    loan = client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}},
    ).json()

    assert loan["due_at"] is None
    assert loan["is_overdue"] is False
    assert client.get("/v1/loans/active").json()[0]["is_overdue"] is False
    assert client.get("/v1/summary").json()["overdue_loans"] == 0


def test_active_loan_with_future_due_date_is_not_overdue(client: TestClient) -> None:
    copy = _create_copy(client)
    due_at = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Sam", "email": "s@h.i"},
            "due_at": due_at,
        },
    ).json()

    assert loan["due_at"] is not None
    assert loan["is_overdue"] is False
    assert client.get("/v1/loans/active").json()[0]["is_overdue"] is False
    assert client.get("/v1/summary").json()["overdue_loans"] == 0


def test_active_loan_with_past_due_date_is_overdue_and_matches_summary(
    client: TestClient,
) -> None:
    copy = _create_copy(client)
    due_at = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Sam", "email": "s@h.i"},
            "due_at": due_at,
        },
    ).json()

    assert loan["is_overdue"] is True
    active = client.get("/v1/loans/active").json()
    assert [item["id"] for item in active] == [loan["id"]]
    assert active[0]["is_overdue"] is True

    summary = client.get("/v1/summary").json()
    assert summary["active_loans"] == 1
    assert summary["overdue_loans"] == 1


def test_returned_loan_is_never_overdue(client: TestClient) -> None:
    copy = _create_copy(client)
    due_at = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    loan = client.post(
        "/v1/loans",
        json={
            "copy_id": copy["id"],
            "borrower": {"display_name": "Sam", "email": "s@h.i"},
            "due_at": due_at,
        },
    ).json()
    assert loan["is_overdue"] is True

    returned = client.post(f"/v1/loans/{loan['id']}/return", json={}).json()
    assert returned["returned_at"] is not None
    assert returned["due_at"] is not None
    assert returned["is_overdue"] is False

    history = client.get("/v1/loans", params={"copy_id": copy["id"]}).json()
    assert history[0]["is_overdue"] is False
    assert client.get("/v1/loans/active").json() == []
    assert client.get("/v1/summary").json()["overdue_loans"] == 0


def test_summary_counts(client: TestClient) -> None:
    copy = _create_copy(client)
    client.post(
        "/v1/loans",
        json={"copy_id": copy["id"], "borrower": {"display_name": "Sam", "email": "s@h.i"}},
    )

    summary = client.get("/v1/summary").json()

    assert summary["books"] == 1
    assert summary["copies"] == 1
    assert summary["locations"] == 1
    assert summary["available_copies"] == 0
    assert summary["checked_out_copies"] == 1
    assert summary["active_loans"] == 1
    assert summary["overdue_loans"] == 0
