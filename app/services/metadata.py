import asyncio
from dataclasses import dataclass
from typing import Any

import httpx

from app.api.schemas import BookBase
from app.core.genres import normalize_provider_genres
from app.core.settings import Settings


@dataclass(frozen=True)
class MetadataResult:
    source: str
    book: BookBase
    warnings: list[str]


class MetadataResolver:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport

    async def resolve(self, isbn_13: str) -> MetadataResult | None:
        # Query both providers concurrently so Google Books categories can enrich genres
        # even when Open Library already provided the bibliographic metadata.
        ol_result, google_result = await asyncio.gather(
            self._from_open_library(isbn_13),
            self._from_google_books(isbn_13),
            return_exceptions=True,
        )
        open_library = None if isinstance(ol_result, Exception) else ol_result
        google_books = None if isinstance(google_result, Exception) else google_result

        if open_library is not None:
            if google_books is not None and google_books.book.genres:
                merged_genres = normalize_provider_genres(
                    list(google_books.book.genres) + list(open_library.book.genres)
                )
                open_library = MetadataResult(
                    source=open_library.source,
                    book=open_library.book.model_copy(update={"genres": merged_genres}),
                    warnings=open_library.warnings,
                )
            return open_library
        return google_books

    async def _from_open_library(self, isbn_13: str) -> MetadataResult | None:
        url = f"https://openlibrary.org/isbn/{isbn_13}.json"
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                follow_redirects=True,
                transport=self.transport,
            ) as client:
                response = await client.get(url)
        except httpx.HTTPError:
            return None

        if response.status_code == 404:
            return None
        if response.is_error:
            return None

        try:
            data = response.json()
        except ValueError:
            return None
            
        title = data.get("title")
        if not title:
            return None

        authors = await self._open_library_authors(data)
        covers = data.get("covers") or []
        cover_url = None
        if covers:
            cover_url = f"https://covers.openlibrary.org/b/id/{covers[0]}-L.jpg"

        genres = await self._open_library_genres(isbn_13, data)
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title=title,
                subtitle=data.get("subtitle"),
                authors=authors,
                genres=genres,
                description=_description_text(data.get("description")),
                publisher=_first(data.get("publishers")),
                published_date=data.get("publish_date"),
                cover_url=cover_url,
                metadata_source="open_library",
            ),
            warnings=[],
        )

    async def _open_library_authors(self, data: dict[str, Any]) -> list[str]:
        authors: list[str] = []
        author_refs = data.get("authors") or []
        async with httpx.AsyncClient(
            timeout=self.settings.metadata_timeout_seconds,
            transport=self.transport,
        ) as client:
            for author_ref in author_refs[:10]:
                key = author_ref.get("key")
                if not key:
                    continue
                try:
                    response = await client.get(f"https://openlibrary.org{key}.json")
                except httpx.HTTPError:
                    continue
                if not response.is_error:
                    name = response.json().get("name")
                    if name:
                        authors.append(name)
        return authors

    async def _open_library_genres(self, isbn_13: str, data: dict[str, Any]) -> list[str]:
        raw_subjects: list[str] = []
        for subject in data.get("subjects") or []:
            if isinstance(subject, dict) and isinstance(subject.get("name"), str):
                raw_subjects.append(subject["name"])
            elif isinstance(subject, str):
                raw_subjects.append(subject)

        # 1) Try the books data API for subjects (most direct when present).
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                follow_redirects=True,
                transport=self.transport,
            ) as client:
                response = await client.get(
                    "https://openlibrary.org/api/books",
                    params={"bibkeys": f"ISBN:{isbn_13}", "format": "json", "jscmd": "data"},
                )
                if not response.is_error:
                    payload = response.json().get(f"ISBN:{isbn_13}", {})
                    raw_subjects.extend(
                        s.get("name")
                        for s in (payload.get("subjects") or [])
                        if isinstance(s, dict) and isinstance(s.get("name"), str)
                    )
        except (httpx.HTTPError, ValueError):
            pass

        # 2) Also look at work subjects when the edition links to a work.
        works = data.get("works") or []
        for work in works[:1]:
            key = work.get("key") if isinstance(work, dict) else None
            if not key:
                continue
            try:
                async with httpx.AsyncClient(
                    timeout=self.settings.metadata_timeout_seconds,
                    follow_redirects=True,
                    transport=self.transport,
                ) as client:
                    response = await client.get(f"https://openlibrary.org{key}.json")
                if response.is_error:
                    continue
                raw_subjects.extend(
                    s for s in (response.json().get("subjects") or []) if isinstance(s, str)
                )
            except (httpx.HTTPError, ValueError):
                continue
        return normalize_provider_genres(raw_subjects)

    async def _from_google_books(self, isbn_13: str) -> MetadataResult | None:
        params = {"q": f"isbn:{isbn_13}"}
        if self.settings.google_books_api_key:
            params["key"] = self.settings.google_books_api_key

        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                transport=self.transport,
            ) as client:
                response = await client.get("https://www.googleapis.com/books/v1/volumes", params=params)
        except httpx.HTTPError:
            return None

        if response.is_error:
            return None

        items = response.json().get("items") or []
        if not items:
            return None

        volume = items[0].get("volumeInfo", {})
        title = volume.get("title")
        if not title:
            return None

        image_links = volume.get("imageLinks") or {}
        categories = volume.get("categories") or []
        return MetadataResult(
            source="google_books",
            book=BookBase(
                title=title,
                subtitle=volume.get("subtitle"),
                authors=volume.get("authors") or [],
                genres=normalize_provider_genres(categories),
                description=volume.get("description"),
                publisher=volume.get("publisher"),
                published_date=volume.get("publishedDate"),
                cover_url=image_links.get("thumbnail") or image_links.get("smallThumbnail"),
                metadata_source="google_books",
            ),
            warnings=[],
        )


def _first(values: list[str] | None) -> str | None:
    if not values:
        return None
    return values[0]


def _description_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("value")
        return text if isinstance(text, str) else None
    return None
