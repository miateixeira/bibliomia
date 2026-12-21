import asyncio

import httpx

from app.core.settings import Settings
from app.services.metadata import MetadataResolver

ISBN = "9780441478125"
OL_ISBN_PATH = f"/isbn/{ISBN}.json"
GOOGLE_PATH = "/books/v1/volumes"

OL_JSON = {
    "title": "The Left Hand of Darkness",
    "subtitle": "A novel",
    "publishers": ["Ace Books"],
    "publish_date": "March 15, 1969",
    "covers": [8239012],
    "description": "A science fiction novel.",
    "authors": [{"key": "/authors/OL123A"}],
}
OL_AUTHOR_JSON = {"name": "Ursula K. Le Guin"}
GOOGLE_JSON = {"items": [{"volumeInfo": {"title": "From Google", "authors": ["G. Author"]}}]}


def _transport(routes: dict[str, httpx.Response]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in routes:
            return routes[request.url.path]
        return httpx.Response(500)

    return httpx.MockTransport(handler)


def _resolve(
    transport: httpx.AsyncBaseTransport,
    *,
    api_key: str | None = None,
) -> object:
    resolver = MetadataResolver(Settings(google_books_api_key=api_key), transport=transport)
    return asyncio.run(resolver.resolve(ISBN))


def test_open_library_success() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json=OL_JSON),
                "/authors/OL123A.json": httpx.Response(200, json=OL_AUTHOR_JSON),
            }
        )
    )

    assert result is not None
    assert result.source == "open_library"
    assert result.warnings == []
    assert result.book.title == "The Left Hand of Darkness"
    assert result.book.subtitle == "A novel"
    assert result.book.publisher == "Ace Books"
    assert result.book.published_date == "1969"
    assert result.book.authors == ["Ursula K. Le Guin"]
    assert result.book.cover_url == "https://covers.openlibrary.org/b/id/8239012-L.jpg"
    assert result.book.metadata_source == "open_library"


def test_google_books_publication_date_normalized_to_year() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "authors": ["G. Author"],
                    "publishedDate": "2004-09-30",
                }
            }
        ]
    }
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.book.published_date == "2004"


def test_open_library_handles_description_dict() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(
                    200,
                    json={"title": "T", "description": {"type": "/type/text", "value": "Described."}},
                )
            }
        )
    )

    assert result is not None
    assert result.book.description == "Described."


def test_open_library_extracts_genres_from_books_api() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=OL_JSON)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(
                200,
                json={
                    f"ISBN:{ISBN}": {
                        "subjects": [
                            {"name": "Science fiction"},
                            {"name": "science fiction"},
                            {"name": "Speculative fiction"},
                        ]
                    }
                },
            )
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.book.genres == ["Science Fiction"]


def test_open_library_falls_back_to_work_subjects() -> None:
    json_with_work = dict(OL_JSON)
    json_with_work["works"] = [{"key": "/works/OL123W"}]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=json_with_work)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={f"ISBN:{ISBN}": {"subjects": []}})
        if request.url.path == "/works/OL123W.json":
            return httpx.Response(200, json={"subjects": ["Fiction", "Science fiction"]})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.book.genres == ["Fiction", "Science Fiction"]


def test_open_library_subjects_are_strictly_filtered() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=OL_JSON)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(
                200,
                json={
                    f"ISBN:{ISBN}": {
                        "subjects": [
                            {"name": "In library"},
                            {"name": "Protected DAISY"},
                            {"name": "Science-fiction"},
                            {"name": "Fiction / Mystery / General"},
                            {"name": "Mystère"},
                            {"name": "nyt:hardcover-fiction=2015-01-01"},
                            {"name": "Speculative fiction"},
                        ]
                    }
                },
            )
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.book.genres == ["Science Fiction", "Fiction", "Mystery"]


def test_google_books_primary_with_open_library_field_fallback() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "categories": ["Fiction / Science Fiction / General", "Sci-Fi"],
                }
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=OL_JSON)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(
                200,
                json={f"ISBN:{ISBN}": {"subjects": [{"name": "Fiction"}, {"name": "Fantasy"}]}},
            )
        if request.url.path == "/books/v1/volumes":
            return httpx.Response(200, json=google_json)
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "google_books"
    assert result.book.title == "From Google"
    assert result.book.authors == ["Ursula K. Le Guin"]
    assert result.book.subtitle == "A novel"
    assert result.book.publisher == "Ace Books"
    assert result.book.published_date == "1969"
    assert result.book.cover_url == "https://covers.openlibrary.org/b/id/8239012-L.jpg"
    assert result.book.genres == ["Fiction", "Science Fiction", "Fantasy"]
    assert result.book.metadata_source == "google_books"


def test_open_library_review_rejected_in_favor_of_google_summary() -> None:
    ol_json = dict(OL_JSON)
    ol_json["description"] = (
        "[Comment by Reviewer](https://example.com/review): One of my favorite novels. "
        "I've been recommending this book for years."
    )
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "description": (
                        "A lone envoy travels to an icy world to study a society with no fixed gender. "
                        "His mission becomes a dangerous journey across the ice."
                    ),
                }
            }
        ]
    }

    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json=ol_json),
                "/authors/OL123A.json": httpx.Response(200, json=OL_AUTHOR_JSON),
                "/api/books": httpx.Response(200, json={}),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.book.description.startswith("A lone envoy travels")


def test_google_marketing_copy_rejected_in_favor_of_open_library_summary() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "description": (
                        "Celebrating 75 years with an all new trade paperback edition. "
                        "Repackaged with new cover art. 500,000 first printing."
                    ),
                }
            }
        ]
    }

    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json=OL_JSON),
                "/authors/OL123A.json": httpx.Response(200, json=OL_AUTHOR_JSON),
                "/api/books": httpx.Response(200, json={}),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.book.description == "A science fiction novel."


def test_google_description_is_shortened_and_cleaned() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "authors": ["G. Author"],
                    "description": (
                        "<b>First sentence.</b> Second sentence! Third sentence? "
                        "Fourth sentence. Fifth sentence.<br>(back cover)"
                    ),
                }
            }
        ]
    }

    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.book.description == (
        "First sentence. Second sentence! Third sentence? Fourth sentence. Fifth sentence."
    )


def test_google_description_preferred_over_open_library() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "description": "Google description. Second sentence.",
                }
            }
        ]
    }

    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json=OL_JSON),
                "/authors/OL123A.json": httpx.Response(200, json=OL_AUTHOR_JSON),
                "/api/books": httpx.Response(200, json={}),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.source == "google_books"
    assert result.book.description == "Google description. Second sentence."


def test_google_rate_limit_falls_back_to_open_library() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json=OL_JSON),
                "/authors/OL123A.json": httpx.Response(200, json=OL_AUTHOR_JSON),
                "/api/books": httpx.Response(200, json={}),
                GOOGLE_PATH: httpx.Response(429, json={"error": {"code": 429}}),
            }
        )
    )

    assert result is not None
    assert result.source == "open_library"
    assert result.book.title == "The Left Hand of Darkness"
    assert result.book.description == "A science fiction novel."


def test_open_library_work_description_used_when_edition_has_none() -> None:
    ol_json = dict(OL_JSON)
    ol_json.pop("description", None)
    ol_json["works"] = [{"key": "/works/OL123W"}]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        if request.url.path == "/works/OL123W.json":
            return httpx.Response(
                200,
                json={
                    "subjects": ["Fantasy"],
                    "description": "Work description. More detail here. Third sentence.",
                },
            )
        return httpx.Response(500)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "open_library"
    assert result.book.description == "Work description. More detail here. Third sentence."


def test_google_books_extracts_categories_as_genres() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "From Google",
                    "authors": ["G. Author"],
                    "categories": ["Fiction", "Science Fiction"],
                }
            }
        ]
    }
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(200, json=google_json),
            }
        )
    )

    assert result is not None
    assert result.book.genres == ["Fiction", "Science Fiction"]


def test_open_library_404_falls_back_to_google() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(200, json=GOOGLE_JSON),
            }
        )
    )

    assert result is not None
    assert result.source == "google_books"
    assert result.book.title == "From Google"
    assert result.book.authors == ["G. Author"]


def test_open_library_network_error_falls_back_to_google() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/isbn/"):
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=GOOGLE_JSON)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "google_books"


def test_open_library_missing_title_falls_back_to_google() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, json={"publishers": ["Ace Books"]}),
                GOOGLE_PATH: httpx.Response(200, json=GOOGLE_JSON),
            }
        )
    )

    assert result is not None
    assert result.source == "google_books"


def test_open_library_invalid_json_falls_back_to_google() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(200, content=b"not json"),
                GOOGLE_PATH: httpx.Response(200, json=GOOGLE_JSON),
            }
        )
    )

    assert result is not None
    assert result.source == "google_books"


def test_google_books_success_without_api_key() -> None:
    seen_params = {}

    def google_handler(request: httpx.Request) -> httpx.Response:
        seen_params["value"] = request.url.params
        return httpx.Response(200, json=GOOGLE_JSON)

    transport = httpx.MockTransport(lambda request: _route(request, google_handler))
    result = _resolve(transport)

    assert result is not None
    assert result.source == "google_books"
    assert seen_params["value"].get("key") is None


def _route(request: httpx.Request, google_handler) -> httpx.Response:
    if request.url.path.startswith("/isbn/"):
        return httpx.Response(404)
    return google_handler(request)


def test_google_books_includes_api_key_when_configured() -> None:
    seen_params = {}

    def google_handler(request: httpx.Request) -> httpx.Response:
        seen_params["value"] = request.url.params
        return httpx.Response(200, json=GOOGLE_JSON)

    transport = httpx.MockTransport(lambda request: _route(request, google_handler))
    result = _resolve(transport, api_key="secret-key")

    assert result is not None
    assert seen_params["value"].get("key") == "secret-key"


def test_google_books_empty_items_returns_none() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(200, json={"totalItems": 0, "items": []}),
            }
        )
    )

    assert result is None


def test_google_books_error_returns_none() -> None:
    result = _resolve(
        _transport(
            {
                OL_ISBN_PATH: httpx.Response(404),
                GOOGLE_PATH: httpx.Response(500),
            }
        )
    )

    assert result is None


def test_both_providers_fail_returns_none() -> None:
    result = _resolve(_transport({OL_ISBN_PATH: httpx.Response(404)}))

    assert result is None