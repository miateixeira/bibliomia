import asyncio
import html
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.api.schemas import BookBase
from app.core.genres import normalize_provider_genres
from app.core.publication import publication_year
from app.core.settings import Settings

_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘])")


def _description_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("value")
        return text if isinstance(text, str) else None
    return None


def _truncate_at_word(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return (cut or text[:max_chars]) + "..."


def shorten_description(value: Any, max_sentences: int = 3, max_chars: int = 480) -> str | None:
    """Clean provider descriptions and keep a short 2-3 sentence summary."""
    raw = _description_text(value)
    if not raw:
        return None
    text = html.unescape(raw)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _TAG_RE.sub("", text)
    text = re.sub(r"https?://\S+", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")

    lines: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r"^\s*(?:>+|[-*]+)\s*", "", line).strip()
        if not line:
            continue
        if re.fullmatch(
            r"[\-–—]*\s*\(?(back cover|front cover|first edition jacket|jacket)\)?\s*[\-–—]*",
            line,
            flags=re.IGNORECASE,
        ):
            continue
        lines.append(line)
    text = " ".join(lines)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None

    sentences = [s.strip() for s in _SENTENCE_BOUNDARY_RE.split(text) if s.strip()]
    if not sentences:
        sentences = [text]
    picked: list[str] = []
    for sentence in sentences[:max_sentences]:
        picked.append(sentence)
    result = " ".join(picked).strip()
    result = _truncate_at_word(result, max_chars)
    if result and result[-1] not in ".!?\"'”’":
        result = result.rstrip(" ,;:-") + "..."
    return result or None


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
        # Query both providers concurrently: Google Books is the primary metadata source,
        # with Open Library used as a fallback for missing fields and as the fallback result.
        ol_result, google_result = await asyncio.gather(
            self._from_open_library(isbn_13),
            self._from_google_books(isbn_13),
            return_exceptions=True,
        )
        open_library = None if isinstance(ol_result, Exception) else ol_result
        google_books = None if isinstance(google_result, Exception) else google_result

        if google_books is not None:
            if open_library is not None:
                gb_book = google_books.book
                ol_book = open_library.book
                merged_genres = normalize_provider_genres(
                    list(gb_book.genres) + list(ol_book.genres)
                )
                updates: dict[str, Any] = {"genres": merged_genres}
                for field in (
                    "subtitle",
                    "authors",
                    "publisher",
                    "published_date",
                    "cover_url",
                    "description",
                ):
                    if not getattr(gb_book, field) and getattr(ol_book, field):
                        updates[field] = getattr(ol_book, field)
                merged_book = gb_book.model_copy(update=updates)
                return MetadataResult(
                    source="google_books",
                    book=merged_book,
                    warnings=list(google_books.warnings),
                )
            return google_books
        return open_library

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

        work_data = await self._open_library_work(data)
        genres = await self._open_library_genres(isbn_13, data, work_data)
        edition_description = _description_text(data.get("description"))
        work_description = _description_text((work_data or {}).get("description"))
        description = shorten_description(edition_description) or shorten_description(work_description)
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title=title,
                subtitle=data.get("subtitle"),
                authors=authors,
                genres=genres,
                description=description,
                publisher=_first(data.get("publishers")),
                published_date=publication_year(data.get("publish_date")),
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

    async def _open_library_work(self, data: dict[str, Any]) -> dict[str, Any] | None:
        works = data.get("works") or []
        if not works:
            return None
        work = works[0]
        key = work.get("key") if isinstance(work, dict) else None
        if not key:
            return None
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                follow_redirects=True,
                transport=self.transport,
            ) as client:
                response = await client.get(f"https://openlibrary.org{key}.json")
        except httpx.HTTPError:
            return None
        if response.is_error:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    async def _open_library_genres(
        self,
        isbn_13: str,
        data: dict[str, Any],
        work_data: dict[str, Any] | None = None,
    ) -> list[str]:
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

        # 2) Use work subjects when available.
        if work_data:
            raw_subjects.extend(
                s for s in (work_data.get("subjects") or []) if isinstance(s, str)
            )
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

        try:
            payload = response.json()
        except ValueError:
            return None

        items = payload.get("items") or []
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
                description=shorten_description(volume.get("description")),
                publisher=volume.get("publisher"),
                published_date=publication_year(volume.get("publishedDate")),
                cover_url=image_links.get("thumbnail") or image_links.get("smallThumbnail"),
                metadata_source="google_books",
            ),
            warnings=[],
        )


def _first(values: list[str] | None) -> str | None:
    if not values:
        return None
    return values[0]
