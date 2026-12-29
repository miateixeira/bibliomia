import asyncio
import json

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
    hardcover_token: str | None = None,
) -> object:
    resolver = MetadataResolver(
        Settings(google_books_api_key=api_key, hardcover_api_token=hardcover_token),
        transport=transport,
    )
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


def test_google_description_is_cleaned() -> None:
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


def test_open_library_series_parsed_from_edition() -> None:
    ol_json = dict(OL_JSON)
    ol_json["series"] = ["Discworld ; 4"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.book.series_name == "Discworld"
    assert result.book.series_position == "4"


def test_library_of_congress_provider_supplies_metadata() -> None:
    loc_payload = {
        "results": [
            {
                "title": "Fallback Title",
                "contributor": ["Fallback Author"],
                "publisher": "Fallback Press",
                "date": "1999",
                "subject": ["Science fiction"],
                "description": ["A fallback description of the story."],
                "number_isbn": ["9780441478125"],
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/books/":
            return httpx.Response(200, json=loc_payload)
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "library_of_congress"
    assert result.book.title == "Fallback Title"
    assert result.book.authors == ["Fallback Author"]
    assert result.book.publisher == "Fallback Press"
    assert result.book.published_date == "1999"
    assert result.book.genres == ["Science Fiction"]
    assert result.book.description == "A fallback description of the story."


def test_wikidata_wikipedia_provider_supplies_metadata_and_summary() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/sparql":
            return httpx.Response(
                200,
                json={
                    "results": {
                        "bindings": [
                            {
                                "itemLabel": {"value": "Wikidata Book"},
                                "authorLabel": {"value": "Wikidata Author"},
                                "publisherLabel": {"value": "Wiki Press"},
                                "date": {"value": "1958-01-01T00:00:00Z"},
                                "genreLabel": {"value": "Science Fiction"},
                                "article": {"value": "https://en.wikipedia.org/wiki/Wikidata_Book"},
                            }
                        ]
                    }
                },
            )
        if request.url.path == "/api/rest_v1/page/summary/Wikidata_Book":
            return httpx.Response(
                200,
                json={
                    "extract": (
                        "Wikidata Book follows a hero on a long journey. "
                        "It is a classic adventure story."
                    )
                },
            )
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "wikidata"
    assert result.book.title == "Wikidata Book"
    assert result.book.authors == ["Wikidata Author"]
    assert result.book.publisher == "Wiki Press"
    assert result.book.published_date == "1958"
    assert result.book.genres == ["Science Fiction"]
    assert result.book.description is not None
    assert result.book.description.startswith("Wikidata Book follows")


def test_openalex_provider_supplies_metadata_and_reconstructed_abstract() -> None:
    work = {
        "results": [
            {
                "title": "OpenAlex Book",
                "authorships": [{"author": {"display_name": "OA Author"}}],
                "publication_year": 2005,
                "primary_location": {"source": {"display_name": "OA Press"}},
                "abstract_inverted_index": {
                    "This": [0],
                    "book": [1],
                    "explores": [2],
                    "a": [3],
                    "journey": [4],
                    ".": [5],
                },
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/works":
            return httpx.Response(200, json=work)
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "openalex"
    assert result.book.title == "OpenAlex Book"
    assert result.book.authors == ["OA Author"]
    assert result.book.publisher == "OA Press"
    assert result.book.published_date == "2005"
    assert result.book.description == "This book explores a journey."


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
    if request.url.path == GOOGLE_PATH:
        return google_handler(request)
    return httpx.Response(404)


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


def test_search_combines_google_and_open_library_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/books/v1/volumes":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "volumeInfo": {
                                "title": "Dune",
                                "authors": ["Frank Herbert"],
                                "publishedDate": "1965-08-01",
                                "industryIdentifiers": [
                                    {"type": "ISBN_13", "identifier": "9780441172719"}
                                ],
                            }
                        }
                    ]
                },
            )
        if request.url.path == "/search.json":
            return httpx.Response(
                200,
                json={
                    "docs": [
                        {
                            "title": "Dune",
                            "author_name": ["Frank Herbert"],
                            "first_publish_year": 1965,
                            "isbn": ["9780441172719"],
                        },
                        {
                            "title": "Children of Dune",
                            "author_name": ["Frank Herbert"],
                            "first_publish_year": 1976,
                            "isbn": ["9780441104024"],
                        },
                    ]
                },
            )
        return httpx.Response(404)

    resolver = MetadataResolver(Settings(), transport=httpx.MockTransport(handler))
    results = asyncio.run(resolver.search(title="Dune", author="Herbert"))

    titles = [item.title for item in results]
    assert titles.count("Dune") == 1
    assert "Children of Dune" in titles
    dune = next(item for item in results if item.title == "Dune")
    assert dune.source == "google_books"
    assert dune.published_date == "1965"
    assert dune.isbn_13 == "9780441172719"


def test_resolve_title_author_merges_search_candidates_and_options() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/books/v1/volumes":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "volumeInfo": {
                                "title": "Old Manual Book",
                                "authors": ["Jane Doe"],
                                "publisher": "Google Press",
                                "publishedDate": "1921-05-01",
                                "description": "A summary from Google Books. It has two sentences.",
                                "imageLinks": {"thumbnail": "http://covers.example/google.jpg"},
                                "categories": ["Fiction"],
                            }
                        },
                        {
                            "volumeInfo": {
                                "title": "Other Book",
                                "authors": ["Someone Else"],
                                "publishedDate": "2001",
                            }
                        },
                    ]
                },
            )
        if request.url.path == "/search.json":
            return httpx.Response(
                200,
                json={
                    "docs": [
                        {
                            "title": "Old Manual Book",
                            "author_name": ["Jane Doe"],
                            "first_publish_year": 1922,
                            "publisher": ["Open Library Press"],
                            "cover_i": 42,
                            "subject": ["Fiction"],
                        }
                    ]
                },
            )
        return httpx.Response(404)

    resolver = MetadataResolver(Settings(), transport=httpx.MockTransport(handler))
    result = asyncio.run(resolver.resolve_title_author("Old Manual Book", ["Jane Doe"]))

    assert result is not None
    assert result.source == "google_books"
    assert result.book.title == "Old Manual Book"
    assert result.book.authors == ["Jane Doe"]
    assert result.book.publisher == "Google Press"
    assert result.book.published_date == "1921"
    assert result.book.cover_url == "https://covers.example/google.jpg"
    assert [cover.url for cover in result.cover_candidates] == [
        "https://covers.example/google.jpg",
        "https://covers.openlibrary.org/b/id/42-L.jpg",
    ]
    by_field: dict[str, list] = {}
    for option in result.field_options:
        by_field.setdefault(option.field, []).append(option)
    assert {option.value for option in by_field["publisher"]} == {
        "Google Press",
        "Open Library Press",
    }
    assert {option.value for option in by_field["published_date"]} == {"1921", "1922"}
    assert any(option.is_default and option.value == "Google Press" for option in by_field["publisher"])


def test_resolve_title_author_returns_none_without_matching_candidate() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/books/v1/volumes":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "volumeInfo": {
                                "title": "Completely Different",
                                "authors": ["Another Person"],
                            }
                        }
                    ]
                },
            )
        return httpx.Response(404)

    resolver = MetadataResolver(Settings(), transport=httpx.MockTransport(handler))
    assert asyncio.run(resolver.resolve_title_author("Old Manual Book", ["Jane Doe"])) is None
    assert asyncio.run(resolver.resolve_title_author("   ", ["Jane Doe"])) is None


def test_hardcover_provider_uses_token_and_reads_edition() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            seen["auth"] = request.headers.get("authorization")
            body = json.loads(request.content.decode())
            seen["isbn"] = body.get("variables", {}).get("isbn")
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "id": 123,
                                "title": "Hardcover Edition",
                                "release_year": 2020,
                                "publisher": {"name": "Hardcover Press"},
                                "image": {"url": "https://example.com/cover.jpg"},
                                "book": {
                                    "title": "Hardcover Book",
                                    "description": (
                                        "A detective follows a trail of clues across a strange city. "
                                        "The case changes everything."
                                    ),
                                    "contributions": [
                                        {"author": {"name": "Hardcover Author"}}
                                    ],
                                    "book_series": [
                                        {"series": {"name": "Hardcover Series"}, "position": 2}
                                    ],
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert seen["auth"] == "Bearer secret-token"
    assert seen["isbn"] == ISBN
    assert result is not None
    assert result.source == "hardcover"
    assert result.book.title == "Hardcover Book"
    assert result.book.authors == ["Hardcover Author"]
    assert result.book.publisher == "Hardcover Press"
    assert result.book.published_date == "2020"
    assert result.book.cover_url == "https://example.com/cover.jpg"
    assert result.book.series_name == "Hardcover Series"
    assert result.book.series_position == "2"
    assert result.book.description is not None
    assert result.book.description.startswith("A detective follows")


def test_google_series_subtitle_parsed_into_series_fields() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "The Way of Kings",
                    "subtitle": "Book One of the Stormlight Archive",
                    "authors": ["Brandon Sanderson"],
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
    assert result.book.title == "The Way of Kings"
    assert result.book.subtitle is None
    assert result.book.series_name == "The Stormlight Archive"
    assert result.book.series_position == "1"


def test_open_library_series_preferred_over_google_subtitle_with_position_fill() -> None:
    ol_json = dict(OL_JSON)
    ol_json["subtitle"] = None
    ol_json["series"] = ["Wayfarers"]
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "The Long Way to a Small, Angry Planet",
                    "subtitle": "Wayfarers, #1",
                }
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        if request.url.path == GOOGLE_PATH:
            return httpx.Response(200, json=google_json)
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "google_books"
    assert result.book.series_name == "Wayfarers"
    assert result.book.series_position == "1"
    assert result.book.subtitle is None


def test_hardcover_takes_priority_over_google_books() -> None:
    google_json = {
        "items": [
            {
                "volumeInfo": {
                    "title": "Google Title",
                    "subtitle": "A Google Subtitle",
                    "authors": ["Google Author"],
                    "publishedDate": "1999",
                    "description": "A Google description of the story.",
                }
            }
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Hardcover Edition",
                                "release_year": 2020,
                                "publisher": {"name": "Hardcover Press"},
                                "book": {
                                    "title": "Hardcover Title",
                                    "description": (
                                        "A detective follows a trail of clues across a strange city. "
                                        "The case changes everything."
                                    ),
                                    "contributions": [{"author": {"name": "Hardcover Author"}}],
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == GOOGLE_PATH:
            return httpx.Response(200, json=google_json)
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    assert result.book.title == "Hardcover Title"
    assert result.book.authors == ["Hardcover Author"]
    assert result.book.publisher == "Hardcover Press"
    assert result.book.published_date == "2020"
    # Google fills fields Hardcover didn't provide.
    assert result.book.subtitle == "A Google Subtitle"
    assert result.book.description is not None
    assert result.book.description.startswith("A detective follows")


def test_hardcover_series_variant_subtitle_is_cleared() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Children of Blood and Bone",
                                "subtitle": "The Orisha Legacy",
                                "release_year": 2018,
                                "book": {
                                    "title": "Children of Blood and Bone",
                                    "description": (
                                        "Zélie Adebola remembers when the soil of Orïsha hummed with magic. "
                                        "But everything changed the night magic disappeared. "
                                        "Now Zélie has one chance to bring back magic and strike against the monarchy."
                                    ),
                                    "book_series": [
                                        {"series": {"name": "Legacy of Orïsha"}, "position": 1}
                                    ],
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    assert result.book.series_name == "Legacy of Orïsha"
    assert result.book.series_position == "1"
    assert result.book.subtitle is None


def test_primary_description_preferred_even_if_another_scores_higher() -> None:
    ol_json = dict(OL_JSON)
    ol_json["description"] = "Short description. Second sentence."

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Children of Blood and Bone",
                                "release_year": 2018,
                                "book": {
                                    "title": "Children of Blood and Bone",
                                    "description": (
                                        "Zélie Adebola remembers when the soil of Orïsha hummed with magic. "
                                        "Burners ignited flames and Tiders beckoned waves. "
                                        "But everything changed the night magic disappeared. "
                                        "Under the orders of a ruthless king, maji were killed. "
                                        "Now Zélie has one chance to bring back magic and strike against the monarchy."
                                    ),
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    assert result.book.description is not None
    assert result.book.description.startswith("Zélie Adebola remembers")
    assert "Now Zélie has one chance" in result.book.description
    assert result.book.description != "Short description. Second sentence."


def test_duplicate_subtitle_and_imprint_series_are_removed() -> None:
    ol_json = dict(OL_JSON)
    ol_json["title"] = "Flatland"
    ol_json["subtitle"] = "a romance of many dimensions"
    ol_json["publishers"] = ["Dover Publications"]
    ol_json["series"] = ["Dover thrift editions"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Flatland: A Romance of Many Dimensions",
                                "subtitle": "A Romance of Many Dimensions",
                                "release_year": 1884,
                                "book": {
                                    "title": "Flatland: A Romance of Many Dimensions",
                                    "description": (
                                        "A square living in a two-dimensional world learns about "
                                        "other dimensions. His journey changes how he sees his world."
                                    ),
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    assert result.book.title == "Flatland"
    assert result.book.subtitle == "A Romance of Many Dimensions"
    assert result.book.series_name is None
    assert result.book.series_position is None


def test_open_library_imprint_series_is_not_treated_as_series() -> None:
    ol_json = dict(OL_JSON)
    ol_json["series"] = ["Dover thrift editions"]
    ol_json["publishers"] = ["Dover Publications"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler))

    assert result is not None
    assert result.source == "open_library"
    assert result.book.series_name is None
    assert result.book.publisher == "Dover Publications"


def test_multiple_provider_covers_become_ordered_candidates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Covered Book",
                                "release_year": 2020,
                                "image": {"url": "http://covers.example/hardcover.jpg"},
                                "book": {
                                    "title": "Covered Book",
                                    "description": (
                                        "A hero travels across a strange land. "
                                        "The journey changes everything."
                                    ),
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=OL_JSON)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    assert result.book.cover_url == "https://covers.example/hardcover.jpg"
    assert [(cover.source, cover.url) for cover in result.cover_candidates] == [
        ("hardcover", "https://covers.example/hardcover.jpg"),
        ("open_library", "https://covers.openlibrary.org/b/id/8239012-L.jpg"),
    ]


def test_field_options_expose_conflicting_provider_values() -> None:
    ol_json = dict(OL_JSON)
    ol_json["title"] = "Open Library Title"
    ol_json["series"] = ["Adventures Sequence ; 2"]
    ol_json["publishers"] = ["OL Press"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/graphql":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "editions": [
                            {
                                "title": "Hardcover Title",
                                "release_year": 2020,
                                "publisher": {"name": "Hardcover Press"},
                                "book": {
                                    "title": "Hardcover Title",
                                    "description": (
                                        "A hero crosses a dangerous land. "
                                        "The journey changes everything."
                                    ),
                                    "book_series": [
                                        {"series": {"name": "Hardcover Series"}, "position": 1}
                                    ],
                                },
                            }
                        ]
                    }
                },
            )
        if request.url.path == OL_ISBN_PATH:
            return httpx.Response(200, json=ol_json)
        if request.url.path == "/authors/OL123A.json":
            return httpx.Response(200, json=OL_AUTHOR_JSON)
        if request.url.path == "/api/books":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    result = _resolve(httpx.MockTransport(handler), hardcover_token="secret-token")

    assert result is not None
    assert result.source == "hardcover"
    by_field: dict[str, list] = {}
    for option in result.field_options:
        by_field.setdefault(option.field, []).append(option)

    assert len(by_field["title"]) == 2
    assert {option.value for option in by_field["title"]} == {
        "Hardcover Title",
        "Open Library Title",
    }
    assert any(option.is_default and option.value == "Hardcover Title" for option in by_field["title"])

    assert len(by_field["publisher"]) == 2
    assert {option.value for option in by_field["publisher"]} == {
        "Hardcover Press",
        "OL Press",
    }

    series_values = {
        (option.value["name"], option.value["position"]) for option in by_field["series"]
    }
    assert series_values == {("Hardcover Series", "1"), ("Adventures Sequence", "2")}

    assert len(by_field["description"]) >= 2
    assert any(option.is_default for option in by_field["description"])
