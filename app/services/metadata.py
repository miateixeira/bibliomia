import asyncio
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

import httpx

from app.api.schemas import BookBase, BookSearchResult, CoverOption, MetadataFieldOption
from app.core.descriptions import DescriptionCandidate, choose_summary, shorten_description
from app.core.genres import normalize_provider_genres
from app.core.isbn import ISBNError, canonicalize_isbn
from app.core.publication import publication_year
from app.core.settings import Settings

USER_AGENT = "Bibliomia (self-hosted household library)"


def _description_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("value")
        return text if isinstance(text, str) else None
    return None


@dataclass(frozen=True)
class MetadataResult:
    source: str
    book: BookBase
    warnings: list[str]
    description_candidates: list[DescriptionCandidate] = field(default_factory=list)
    cover_candidates: list[CoverOption] = field(default_factory=list)
    field_options: list[MetadataFieldOption] = field(default_factory=list)


def _search_match_text(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _title_match_keys(value: str | None) -> set[str]:
    key = _search_match_text(value)
    if not key:
        return set()
    keys = {key}
    if key.startswith("the "):
        keys.add(key[4:])
    return keys


def _authors_match(query_author: str | None, candidate_authors: list[str] | None) -> bool:
    query_key = _search_match_text(query_author)
    if not query_key:
        return True
    query_tokens = {token for token in query_key.split() if len(token) > 1}
    for author in candidate_authors or []:
        author_key = _search_match_text(author)
        if not author_key:
            continue
        if query_key == author_key or query_key in author_key or author_key in query_key:
            return True
        author_tokens = {token for token in author_key.split() if len(token) > 1}
        if query_tokens & author_tokens:
            return True
    return False


def _metadata_result_from_search(candidate: BookSearchResult) -> MetadataResult:
    description = candidate.description or None
    book = BookBase(
        title=candidate.title,
        subtitle=candidate.subtitle,
        authors=list(candidate.authors or []),
        genres=list(candidate.genres or []),
        series_name=candidate.series_name,
        series_position=candidate.series_position,
        description=description,
        publisher=candidate.publisher,
        published_date=candidate.published_date,
        cover_url=candidate.cover_url,
        metadata_source=candidate.metadata_source or candidate.source,
    )
    descriptions = (
        [DescriptionCandidate(text=description, source=candidate.source)] if description else []
    )
    cover_url = _normalize_cover_url(candidate.cover_url)
    covers = (
        [
            CoverOption(
                url=cover_url,
                source=candidate.source,
                label=_PROVIDER_LABELS.get(candidate.source, candidate.source),
            )
        ]
        if cover_url
        else []
    )
    return MetadataResult(
        source=candidate.source,
        book=book,
        warnings=[],
        description_candidates=descriptions,
        cover_candidates=covers,
    )


class MetadataResolver:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport

    async def resolve(self, isbn_13: str) -> MetadataResult | None:
        # Query all enabled providers concurrently. Provider order is also the field
        # priority order; primary metadata comes from the first provider that returns a match.
        provider_results = await asyncio.gather(
            self._from_hardcover(isbn_13),
            self._from_google_books(isbn_13),
            self._from_open_library(isbn_13),
            self._from_library_of_congress(isbn_13),
            self._from_wikidata_wikipedia(isbn_13),
            self._from_openalex(isbn_13),
            return_exceptions=True,
        )
        results = [result for result in provider_results if isinstance(result, MetadataResult)]
        if not results:
            return None
        return self._merge_results(results)

    def _merge_results(self, results: list[MetadataResult]) -> MetadataResult | None:
        if not results:
            return None
        prepared = []  # (source, direct_series, parsed_series, adjusted_result)
        for result in results:
            original_series = (result.book.series_name, result.book.series_position)
            book = result.book
            parsed_series = None
            if book.subtitle:
                cleaned_subtitle, parsed_name, parsed_position = _parse_series_from_subtitle(book.subtitle)
                if parsed_name:
                    parsed_series = (parsed_name, parsed_position)
                    updates = {"subtitle": cleaned_subtitle}
                    if not book.series_name:
                        updates["series_name"] = parsed_name
                        updates["series_position"] = book.series_position or parsed_position
                    book = book.model_copy(update=updates)
            series_for_subtitle = book.series_name or (parsed_series[0] if parsed_series else None)
            if book.subtitle and series_for_subtitle and _subtitle_is_series_variant(
                book.subtitle, series_for_subtitle
            ):
                book = book.model_copy(update={"subtitle": None})
            if book.subtitle:
                split_title, split_subtitle = _split_title_subtitle(book.title, book.subtitle)
                if (split_title, split_subtitle) != (book.title, book.subtitle):
                    book = book.model_copy(update={"title": split_title, "subtitle": split_subtitle})
            if book is not result.book:
                result = MetadataResult(
                    source=result.source,
                    book=book,
                    warnings=result.warnings,
                    description_candidates=result.description_candidates,
                )
            prepared.append((result.source, original_series, parsed_series, result))

        results = [entry[3] for entry in prepared]
        primary = results[0]
        candidates: list[DescriptionCandidate] = []
        for result in results:
            candidates.extend(result.description_candidates)
        # Prefer an accepted description from the primary provider (Hardcover when configured),
        # then fall back to scoring across all providers.
        chosen_description = None
        if primary.description_candidates:
            chosen_description, _ = choose_summary(primary.description_candidates)
        if chosen_description is None:
            chosen_description, _ = choose_summary(candidates)

        # Series has its own priority (Hardcover -> Open Library -> other direct -> parsed subtitle).
        series_name, series_position = None, None
        for source_priority in ("hardcover", "open_library"):
            for source, direct, _parsed, _result in prepared:
                if source == source_priority and direct[0]:
                    series_name, series_position = direct
                    break
            if series_name:
                break
        if not series_name:
            for _source, direct, _parsed, _result in prepared:
                if direct[0]:
                    series_name, series_position = direct
                    break
        if not series_name:
            for _source, _direct, parsed, _result in prepared:
                if parsed and parsed[0]:
                    series_name, series_position = parsed
                    break
        if series_name and not series_position:
            for _source, direct, parsed, _result in prepared:
                if direct[0] and direct[0].casefold() == series_name.casefold() and direct[1]:
                    series_position = direct[1]
                    break
                if parsed and parsed[0].casefold() == series_name.casefold() and parsed[1]:
                    series_position = parsed[1]
                    break

        merged_genres = normalize_provider_genres(
            [genre for result in results for genre in result.book.genres]
        )
        updates: dict[str, Any] = {
            "genres": merged_genres,
            "description": chosen_description,
            "series_name": series_name,
            "series_position": series_position,
        }
        for field_name in ("subtitle", "authors", "publisher", "published_date", "cover_url"):
            if getattr(primary.book, field_name):
                continue
            for other in results[1:]:
                value = getattr(other.book, field_name)
                if value:
                    updates[field_name] = value
                    break

        merged_title = primary.book.title
        merged_subtitle = updates.get("subtitle", primary.book.subtitle)
        split_title, split_subtitle = _split_title_subtitle(merged_title, merged_subtitle)
        if split_title != merged_title or split_subtitle != merged_subtitle:
            updates["title"] = split_title
            updates["subtitle"] = split_subtitle

        summary_warnings: list[str] = []
        if candidates and chosen_description is None:
            summary_warnings.append(
                "Description candidates were rejected as reviews/marketing copy; edit the description manually if needed."
            )
        if updates.get("cover_url"):
            updates["cover_url"] = _normalize_cover_url(updates["cover_url"])
        elif primary.book.cover_url:
            updates["cover_url"] = _normalize_cover_url(primary.book.cover_url)
        merged_book = primary.book.model_copy(update=updates)
        return MetadataResult(
            source=primary.source,
            book=merged_book,
            warnings=list(primary.warnings) + summary_warnings,
            description_candidates=candidates,
            cover_candidates=_cover_candidates_for(results),
            field_options=_metadata_field_options(prepared, merged_book, chosen_description),
        )

    async def _search_provider_results(
        self,
        *,
        query: str | None = None,
        title: str | None = None,
        author: str | None = None,
    ) -> list[BookSearchResult]:
        provider_results = await asyncio.gather(
            self._search_google_books(title=title, author=author, query=query),
            self._search_open_library(title=title, author=author, query=query),
            self._search_library_of_congress(title=title, author=author, query=query),
            self._search_openalex(title=title, author=author, query=query),
            return_exceptions=True,
        )
        merged: list[BookSearchResult] = []
        for result_list in provider_results:
            if isinstance(result_list, list):
                merged.extend(result_list)
        return merged

    async def resolve_title_author(
        self,
        title: str,
        authors: list[str] | None = None,
    ) -> MetadataResult | None:
        title = (title or "").strip()
        if not title:
            return None
        author = next(
            (name.strip() for name in (authors or []) if isinstance(name, str) and name.strip()),
            None,
        )
        raw_candidates = await self._search_provider_results(title=title, author=author)
        if not raw_candidates:
            return None

        title_keys = _title_match_keys(title)

        def exact_title(candidate: BookSearchResult) -> bool:
            return bool(title_keys & _title_match_keys(candidate.title))

        def partial_title(candidate: BookSearchResult) -> bool:
            candidate_keys = _title_match_keys(candidate.title)
            return any(
                len(query_key) >= 4
                and any(query_key in cand_key or cand_key in query_key for cand_key in candidate_keys)
                for query_key in title_keys
            )

        matching = [
            candidate
            for candidate in raw_candidates
            if exact_title(candidate) and _authors_match(author, candidate.authors)
        ]
        if not matching:
            matching = [
                candidate
                for candidate in raw_candidates
                if partial_title(candidate) and _authors_match(author, candidate.authors)
            ]
        if not matching:
            return None

        deduped: list[BookSearchResult] = []
        seen: set[tuple[Any, ...]] = set()
        for candidate in matching:
            key = (
                candidate.source,
                _search_match_text(candidate.title),
                _search_match_text(candidate.subtitle),
                tuple(_search_match_text(name) for name in candidate.authors or []),
                candidate.published_date,
                _search_match_text(candidate.publisher),
                candidate.cover_url,
                (candidate.description or "")[:120],
            )
            if key in seen:
                continue
            seen.add(key)
            deduped.append(candidate)
            if len(deduped) >= 12:
                break
        return self._merge_results([_metadata_result_from_search(c) for c in deduped])

    async def search(
        self,
        *,
        query: str | None = None,
        title: str | None = None,
        author: str | None = None,
    ) -> list[BookSearchResult]:
        candidates = await self._search_provider_results(query=query, title=title, author=author)
        seen: set[tuple[str, str]] = set()
        merged: list[BookSearchResult] = []
        for candidate in candidates:
            key = (
                re.sub(r"[^a-z0-9]+", " ", (candidate.title or "").casefold()).strip(),
                re.sub(r"[^a-z0-9]+", " ", ((candidate.authors or [""])[0] or "").casefold()).strip(),
            )
            if key in seen:
                continue
            seen.add(key)
            merged.append(candidate)
            if len(merged) >= 12:
                return merged
        return merged

    @staticmethod
    def _search_text(title: str | None, author: str | None, query: str | None) -> str:
        parts = []
        if title and title.strip():
            parts.append(title.strip())
        if author and author.strip():
            parts.append(author.strip())
        if not parts and query and query.strip():
            parts.append(query.strip())
        return " ".join(parts).strip()

    @staticmethod
    def _clean_search_description(text: str | None, source: str) -> str | None:
        if not text or not text.strip():
            return None
        summary, _ = choose_summary([DescriptionCandidate(text=text, source=source)])
        return summary

    async def _search_google_books(
        self,
        *,
        query: str | None,
        title: str | None,
        author: str | None,
    ) -> list[BookSearchResult]:
        text = self._search_text(title, author, query)
        if not text:
            return []
        params: dict[str, Any] = {"maxResults": 8}
        if title and author:
            params["q"] = f'intitle:"{title.strip()}" inauthor:"{author.strip()}"'
        elif title:
            params["q"] = f'intitle:"{title.strip()}"'
        elif author:
            params["q"] = f'inauthor:"{author.strip()}"'
        else:
            params["q"] = text
        if self.settings.google_books_api_key:
            params["key"] = self.settings.google_books_api_key
        payload = await self._get_json("https://www.googleapis.com/books/v1/volumes", params=params)
        if not isinstance(payload, dict):
            return []
        out: list[BookSearchResult] = []
        for item in payload.get("items") or []:
            if not isinstance(item, dict):
                continue
            volume = item.get("volumeInfo") or {}
            title_value = volume.get("title")
            if not isinstance(title_value, str) or not title_value.strip():
                continue
            isbn_value = None
            for identifier in volume.get("industryIdentifiers") or []:
                if not isinstance(identifier, dict):
                    continue
                if identifier.get("type") in {"ISBN_13", "ISBN_10"}:
                    try:
                        isbn_value = canonicalize_isbn(identifier.get("identifier") or "")
                        if isbn_value:
                            break
                    except (ISBNError, TypeError):
                        continue
            links = volume.get("imageLinks") or {}
            subtitle = volume.get("subtitle")
            series_name, series_position = None, None
            if subtitle:
                cleaned_subtitle, parsed_name, parsed_position = _parse_series_from_subtitle(subtitle)
                if parsed_name:
                    subtitle, series_name, series_position = cleaned_subtitle, parsed_name, parsed_position
            split_values = _split_title_subtitle(title_value, subtitle) if subtitle else (title_value, subtitle)
            display_title, subtitle = split_values
            out.append(
                BookSearchResult(
                    source="google_books",
                    title=display_title.strip(),
                    subtitle=subtitle,
                    series_name=series_name,
                    series_position=series_position,
                    authors=volume.get("authors") or [],
                    genres=normalize_provider_genres(volume.get("categories") or []),
                    description=self._clean_search_description(volume.get("description"), "google_books"),
                    publisher=volume.get("publisher"),
                    published_date=publication_year(volume.get("publishedDate")),
                    cover_url=links.get("thumbnail") or links.get("smallThumbnail"),
                    isbn_13=isbn_value,
                    metadata_source="google_books",
                )
            )
        return out

    async def _search_open_library(
        self,
        *,
        query: str | None,
        title: str | None,
        author: str | None,
    ) -> list[BookSearchResult]:
        text = self._search_text(title, author, query)
        if not text:
            return []
        params: dict[str, Any] = {"limit": 8, "fields": "title,subtitle,author_name,first_publish_year,publisher,cover_i,isbn,subject,key"}
        if title and title.strip():
            params["title"] = title.strip()
        if author and author.strip():
            params["author"] = author.strip()
        if not title and not author:
            params["q"] = text
        payload = await self._get_json("https://openlibrary.org/search.json", params=params)
        if not isinstance(payload, dict):
            return []
        out: list[BookSearchResult] = []
        for doc in payload.get("docs") or []:
            if not isinstance(doc, dict):
                continue
            title_value = doc.get("title")
            if not isinstance(title_value, str) or not title_value.strip():
                continue
            isbn_value = None
            for candidate_isbn in doc.get("isbn") or []:
                try:
                    canonical = canonicalize_isbn(str(candidate_isbn))
                    if canonical:
                        isbn_value = canonical
                        break
                except ISBNError:
                    continue
            cover_id = doc.get("cover_i")
            cover_url = f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg" if cover_id else None
            publishers = doc.get("publisher") or []
            publisher = publishers[0] if isinstance(publishers, list) and publishers else None
            year = doc.get("first_publish_year")
            series_name, series_position = _parse_series(_first_text(doc.get("series")))
            if _series_looks_like_imprint(series_name, publisher if isinstance(publisher, str) else None):
                series_name, series_position = None, None
            subtitle = doc.get("subtitle")
            if subtitle and not series_name:
                cleaned_subtitle, parsed_name, parsed_position = _parse_series_from_subtitle(subtitle)
                if parsed_name:
                    subtitle, series_name, series_position = cleaned_subtitle, parsed_name, parsed_position
            if subtitle and series_name and _subtitle_is_series_variant(subtitle, series_name):
                subtitle = None
            split_values = _split_title_subtitle(title_value, subtitle) if subtitle else (title_value, subtitle)
            display_title, subtitle = split_values
            out.append(
                BookSearchResult(
                    source="open_library",
                    title=display_title.strip(),
                    subtitle=subtitle,
                    series_name=series_name,
                    series_position=series_position,
                    authors=[a for a in (doc.get("author_name") or []) if isinstance(a, str)],
                    genres=normalize_provider_genres(doc.get("subject") or []),
                    publisher=publisher if isinstance(publisher, str) else None,
                    published_date=str(year) if year else None,
                    cover_url=cover_url,
                    isbn_13=isbn_value,
                    metadata_source="open_library",
                )
            )
        return out

    async def _search_library_of_congress(
        self,
        *,
        query: str | None,
        title: str | None,
        author: str | None,
    ) -> list[BookSearchResult]:
        text = self._search_text(title, author, query)
        if not text:
            return []
        payload = await self._get_json(
            "https://www.loc.gov/books/",
            params={"q": text, "fo": "json", "c": 6},
        )
        if not isinstance(payload, dict):
            return []
        results = payload.get("results") or (payload.get("content") or {}).get("results") or []
        out: list[BookSearchResult] = []
        for item in results[:8]:
            if not isinstance(item, dict):
                continue
            title_value = _first_text(item.get("title"))
            if not title_value:
                item_data = item.get("item")
                if isinstance(item_data, dict):
                    title_value = _first_text(item_data.get("title"))
            if not title_value:
                continue
            isbn_value = None
            for candidate_isbn in _strings(item.get("number_isbn")) + _strings(item.get("isbn")):
                try:
                    canonical = canonicalize_isbn(candidate_isbn)
                    if canonical:
                        isbn_value = canonical
                        break
                except ISBNError:
                    continue
            out.append(
                BookSearchResult(
                    source="library_of_congress",
                    title=title_value,
                    authors=(_strings(item.get("contributor")) or _strings(item.get("author")))[:10],
                    genres=normalize_provider_genres(_strings(item.get("subject")) or _strings(item.get("subjects"))),
                    description=self._clean_search_description(_first_text(item.get("description")), "library_of_congress"),
                    publisher=_first_text(item.get("publisher")),
                    published_date=publication_year(_first_text(item.get("date")) or _first_text(item.get("publication_date"))),
                    isbn_13=isbn_value,
                    metadata_source="library_of_congress",
                )
            )
        return out

    async def _search_openalex(
        self,
        *,
        query: str | None,
        title: str | None,
        author: str | None,
    ) -> list[BookSearchResult]:
        text = self._search_text(title, author, query)
        if not text:
            return []
        payload = await self._get_json(
            "https://api.openalex.org/works",
            params={"search": text, "per-page": 8},
        )
        if not isinstance(payload, dict):
            return []
        out: list[BookSearchResult] = []
        for work in payload.get("results") or []:
            if not isinstance(work, dict):
                continue
            title_value = work.get("title") or work.get("display_name")
            if not isinstance(title_value, str) or not title_value.strip():
                continue
            authors: list[str] = []
            for authorship in work.get("authorships") or []:
                author_data = authorship.get("author") if isinstance(authorship, dict) else None
                name = author_data.get("display_name") if isinstance(author_data, dict) else None
                if isinstance(name, str) and name.strip() and name not in authors:
                    authors.append(name)
            primary_location = work.get("primary_location") or {}
            source_data = primary_location.get("source") if isinstance(primary_location, dict) else None
            publisher = source_data.get("display_name") if isinstance(source_data, dict) else None
            genre_names: list[str] = []
            for key in ("concepts", "topics"):
                for item in work.get(key) or []:
                    if isinstance(item, dict) and isinstance(item.get("display_name"), str):
                        genre_names.append(item["display_name"])
            abstract = _openalex_abstract(work.get("abstract_inverted_index"))
            out.append(
                BookSearchResult(
                    source="openalex",
                    title=title_value.strip(),
                    authors=authors[:10],
                    genres=normalize_provider_genres(genre_names),
                    description=self._clean_search_description(abstract, "openalex"),
                    publisher=publisher,
                    published_date=publication_year(work.get("publication_date") or work.get("publication_year")),
                    metadata_source="openalex",
                )
            )
        return out

    async def _get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> Any | None:
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                follow_redirects=True,
                transport=self.transport,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                response = await client.get(url, params=params)
        except httpx.HTTPError:
            return None
        if response.is_error:
            return None
        try:
            return response.json()
        except ValueError:
            return None

    async def _from_library_of_congress(self, isbn_13: str) -> MetadataResult | None:
        payload = await self._get_json(
            "https://www.loc.gov/books/",
            params={"q": isbn_13, "fo": "json"},
        )
        if not isinstance(payload, dict):
            return None
        results = payload.get("results") or (payload.get("content") or {}).get("results") or []
        if not results:
            return None
        isbn_digits = re.sub(r"\D", "", isbn_13)
        chosen = None
        for item in results:
            try:
                raw = json.dumps(item)
            except TypeError:
                raw = str(item)
            if isbn_digits in re.sub(r"\D", "", raw):
                chosen = item
                break
        if not isinstance(chosen, dict):
            return None

        title = _first_text(chosen.get("title"))
        if not title:
            item_data = chosen.get("item")
            if isinstance(item_data, dict):
                title = _first_text(item_data.get("title"))
        if not title:
            return None
        authors = _strings(chosen.get("contributor")) or _strings(chosen.get("author"))
        publisher = _first_text(chosen.get("publisher"))
        published = _first_text(chosen.get("date")) or _first_text(chosen.get("publication_date"))
        subjects = _strings(chosen.get("subject")) or _strings(chosen.get("subjects"))
        description_candidates = []
        for description in _strings(chosen.get("description")):
            if description.strip():
                description_candidates.append(
                    DescriptionCandidate(
                        text=description,
                        source="library_of_congress",
                        label="Library of Congress",
                    )
                )
        cover_url = _first_text(chosen.get("image_url"))
        if cover_url and not cover_url.startswith("http"):
            cover_url = None
        return MetadataResult(
            source="library_of_congress",
            book=BookBase(
                title=title,
                authors=authors[:10],
                genres=normalize_provider_genres(subjects),
                publisher=publisher,
                published_date=published,
                cover_url=cover_url,
                metadata_source="library_of_congress",
            ),
            warnings=[],
            description_candidates=description_candidates,
        )

    async def _from_wikidata_wikipedia(self, isbn_13: str) -> MetadataResult | None:
        query = f"""PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX schema: <http://schema.org/>
SELECT ?item ?itemLabel ?authorLabel ?publisherLabel ?date ?genreLabel ?article WHERE {{
  ?item wdt:P212 "{isbn_13}".
  OPTIONAL {{ ?item wdt:P50 ?author. }}
  OPTIONAL {{ ?item wdt:P123 ?publisher. }}
  OPTIONAL {{ ?item wdt:P577 ?date. }}
  OPTIONAL {{ ?item wdt:P136 ?genre. }}
  OPTIONAL {{ ?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>. }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
}} LIMIT 20"""
        payload = await self._get_json(
            "https://query.wikidata.org/sparql",
            params={"query": query, "format": "json"},
        )
        if not isinstance(payload, dict):
            return None
        bindings = (payload.get("results") or {}).get("bindings") or []
        if not bindings:
            return None

        title = None
        authors: list[str] = []
        publishers: list[str] = []
        dates: list[str] = []
        genres: list[str] = []
        article_url = None
        for binding in bindings:
            if not title:
                title = _binding_value(binding, "itemLabel")
            author = _binding_value(binding, "authorLabel")
            if author and author not in authors:
                authors.append(author)
            publisher = _binding_value(binding, "publisherLabel")
            if publisher and publisher not in publishers:
                publishers.append(publisher)
            date = _binding_value(binding, "date")
            if date and date not in dates:
                dates.append(date)
            genre = _binding_value(binding, "genreLabel")
            if genre and genre not in genres:
                genres.append(genre)
            if not article_url:
                article_url = _binding_value(binding, "article")
        if not title and article_url:
            title = unquote(article_url.rsplit("/", 1)[-1]).replace("_", " ")
        if not title:
            return None

        description_candidates: list[DescriptionCandidate] = []
        if article_url:
            article_title = article_url.rsplit("/", 1)[-1]
            summary = await self._get_json(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{article_title}"
            )
            if isinstance(summary, dict):
                extract = summary.get("extract")
                if isinstance(extract, str) and extract.strip():
                    description_candidates.append(
                        DescriptionCandidate(
                            text=extract,
                            source="wikipedia",
                            label="Wikipedia",
                        )
                    )
        return MetadataResult(
            source="wikidata",
            book=BookBase(
                title=title,
                authors=authors[:10],
                genres=normalize_provider_genres(genres),
                publisher=publishers[0] if publishers else None,
                published_date=publication_year(dates[0] if dates else None),
                metadata_source="wikidata",
            ),
            warnings=[],
            description_candidates=description_candidates,
        )

    async def _from_openalex(self, isbn_13: str) -> MetadataResult | None:
        payload = await self._get_json(
            "https://api.openalex.org/works",
            params={"filter": f"isbn:{isbn_13}"},
        )
        if not isinstance(payload, dict):
            return None
        results = payload.get("results") or []
        if not results or not isinstance(results[0], dict):
            return None
        work = results[0]
        title = work.get("title") or work.get("display_name")
        if not isinstance(title, str) or not title.strip():
            return None
        authors: list[str] = []
        for authorship in work.get("authorships") or []:
            author = authorship.get("author") if isinstance(authorship, dict) else None
            name = author.get("display_name") if isinstance(author, dict) else None
            if isinstance(name, str) and name.strip() and name not in authors:
                authors.append(name)
        primary_location = work.get("primary_location") or {}
        source_data = primary_location.get("source") if isinstance(primary_location, dict) else None
        publisher = source_data.get("display_name") if isinstance(source_data, dict) else None
        genre_names: list[str] = []
        for key in ("concepts", "topics"):
            for item in work.get(key) or []:
                if isinstance(item, dict):
                    name = item.get("display_name")
                    if isinstance(name, str):
                        genre_names.append(name)
        description_candidates: list[DescriptionCandidate] = []
        abstract = _openalex_abstract(work.get("abstract_inverted_index"))
        if abstract:
            description_candidates.append(
                DescriptionCandidate(
                    text=abstract,
                    source="openalex",
                    label="OpenAlex",
                )
            )
        return MetadataResult(
            source="openalex",
            book=BookBase(
                title=title.strip(),
                authors=authors[:10],
                genres=normalize_provider_genres(genre_names),
                publisher=publisher,
                published_date=publication_year(work.get("publication_date") or work.get("publication_year")),
                metadata_source="openalex",
            ),
            warnings=[],
            description_candidates=description_candidates,
        )

    async def _from_hardcover(self, isbn_13: str) -> MetadataResult | None:
        token = (self.settings.hardcover_api_token or "").strip()
        if not token:
            return None
        query = """query BookByIsbn($isbn: String!) {
  editions(where: {isbn_13: {_eq: $isbn}}, limit: 1) {
    id
    title
    subtitle
    isbn_13
    isbn_10
    release_date
    release_year
    publisher { name }
    language { language }
    image { url }
    book {
      id
      title
      subtitle
      description
      release_date
      release_year
      image { url }
      contributions { author { name } }
      book_series { series { name } position }
    }
  }
}"""
        try:
            async with httpx.AsyncClient(
                timeout=self.settings.metadata_timeout_seconds,
                transport=self.transport,
                headers={
                    "User-Agent": USER_AGENT,
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            ) as client:
                response = await client.post(
                    "https://api.hardcover.app/v1/graphql",
                    json={"query": query, "variables": {"isbn": isbn_13}},
                )
        except httpx.HTTPError:
            return None
        if response.is_error:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        if not isinstance(payload, dict) or payload.get("errors"):
            return None
        editions = (payload.get("data") or {}).get("editions") or []
        if not editions or not isinstance(editions[0], dict):
            return None
        edition = editions[0]
        book_data = edition.get("book") if isinstance(edition.get("book"), dict) else {}
        title = book_data.get("title") or edition.get("title")
        if not isinstance(title, str) or not title.strip():
            return None
        authors: list[str] = []
        for contribution in book_data.get("contributions") or []:
            if not isinstance(contribution, dict):
                continue
            author = contribution.get("author")
            name = author.get("name") if isinstance(author, dict) else None
            if isinstance(name, str) and name.strip() and name not in authors:
                authors.append(name)
        publisher_data = edition.get("publisher")
        publisher = publisher_data.get("name") if isinstance(publisher_data, dict) else None
        edition_image = edition.get("image") if isinstance(edition.get("image"), dict) else {}
        book_image = book_data.get("image") if isinstance(book_data.get("image"), dict) else {}
        cover_url = edition_image.get("url") or book_image.get("url")
        description_candidates: list[DescriptionCandidate] = []
        raw_description = _description_text(book_data.get("description"))
        if raw_description and raw_description.strip():
            description_candidates.append(
                DescriptionCandidate(
                    text=raw_description,
                    source="hardcover",
                    label="Hardcover",
                )
            )
        series_name = None
        series_position = None
        for entry in book_data.get("book_series") or []:
            if not isinstance(entry, dict):
                continue
            series_data = entry.get("series")
            name = series_data.get("name") if isinstance(series_data, dict) else None
            if isinstance(name, str) and name.strip():
                series_name = name.strip()
                position = entry.get("position")
                series_position = str(position) if position is not None else None
                break
        published = edition.get("release_year") or edition.get("release_date") or book_data.get("release_year") or book_data.get("release_date")
        return MetadataResult(
            source="hardcover",
            book=BookBase(
                title=title.strip(),
                subtitle=book_data.get("subtitle") or edition.get("subtitle"),
                authors=authors[:10],
                description=None,
                publisher=publisher,
                published_date=publication_year(str(published)) if published is not None else None,
                cover_url=cover_url,
                series_name=series_name,
                series_position=series_position,
                metadata_source="hardcover",
            ),
            warnings=[],
            description_candidates=description_candidates,
        )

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
        publisher = _first(data.get("publishers"))
        series_name, series_position = _parse_series(_first(data.get("series")))
        if _series_looks_like_imprint(series_name, publisher):
            series_name, series_position = None, None
        description_candidates: list[DescriptionCandidate] = []
        edition_description = _description_text(data.get("description"))
        if edition_description and edition_description.strip():
            description_candidates.append(
                DescriptionCandidate(
                    text=edition_description,
                    source="open_library",
                    label="Open Library edition",
                )
            )
        work_description = _description_text((work_data or {}).get("description"))
        if work_description and work_description.strip():
            description_candidates.append(
                DescriptionCandidate(
                    text=work_description,
                    source="open_library",
                    label="Open Library work",
                )
            )
        description, _ = choose_summary(description_candidates)
        return MetadataResult(
            source="open_library",
            book=BookBase(
                title=title,
                subtitle=data.get("subtitle"),
                authors=authors,
                genres=genres,
                description=description,
                publisher=publisher,
                published_date=publication_year(data.get("publish_date")),
                cover_url=cover_url,
                series_name=series_name,
                series_position=series_position,
                metadata_source="open_library",
            ),
            warnings=[],
            description_candidates=description_candidates,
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
        description_candidates: list[DescriptionCandidate] = []
        raw_description = _description_text(volume.get("description"))
        if raw_description and raw_description.strip():
            description_candidates.append(
                DescriptionCandidate(
                    text=raw_description,
                    source="google_books",
                    label="Google Books",
                )
            )
        description, _ = choose_summary(description_candidates)
        return MetadataResult(
            source="google_books",
            book=BookBase(
                title=title,
                subtitle=volume.get("subtitle"),
                authors=volume.get("authors") or [],
                genres=normalize_provider_genres(categories),
                description=description,
                publisher=volume.get("publisher"),
                published_date=publication_year(volume.get("publishedDate")),
                cover_url=image_links.get("thumbnail") or image_links.get("smallThumbnail"),
                metadata_source="google_books",
            ),
            warnings=[],
            description_candidates=description_candidates,
        )


_METADATA_FIELD_ORDER = [
    "title", "subtitle", "series", "authors", "publisher", "published_date", "description",
]
_METADATA_SIMPLE_FIELDS = ("title", "subtitle", "authors", "publisher", "published_date")


def _is_empty_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list):
        return not any(str(item).strip() for item in value)
    if isinstance(value, dict):
        return not any(not _is_empty_value(item) for item in value.values())
    return False


def _option_value_key(value: Any) -> str:
    if isinstance(value, dict):
        return "dict:" + "|".join(
            f"{key}={_option_value_key(item)}" for key, item in sorted(value.items())
        )
    if isinstance(value, list):
        return "list:" + "|".join(sorted(str(item).strip().casefold() for item in value))
    return "str:" + re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def _metadata_field_options(
    prepared: list[tuple[str, tuple[str | None, str | None], tuple[str | None, str | None] | None, MetadataResult]],
    merged_book: BookBase,
    chosen_description: str | None,
) -> list[MetadataFieldOption]:
    grouped: dict[str, dict[str, dict[str, Any]]] = {}

    def add(field_name: str, value: Any, source: str, index: int) -> None:
        if _is_empty_value(value):
            return
        key = _option_value_key(value)
        entry = grouped.setdefault(field_name, {}).setdefault(
            key, {"value": value, "sources": [], "first_index": index}
        )
        if source not in entry["sources"]:
            entry["sources"].append(source)

    for index, (source, _direct, _parsed, result) in enumerate(prepared):
        book = result.book
        for field_name in _METADATA_SIMPLE_FIELDS:
            add(field_name, getattr(book, field_name), source, index)
        if book.series_name:
            add(
                "series",
                {"name": book.series_name, "position": book.series_position},
                source,
                index,
            )
        for candidate in result.description_candidates:
            cleaned = shorten_description(candidate.text)
            if not cleaned:
                continue
            key = _option_value_key(cleaned)
            entry = grouped.setdefault("description", {}).setdefault(
                key, {"value": cleaned, "sources": [], "first_index": index}
            )
            if source not in entry["sources"]:
                entry["sources"].append(source)

    options: list[MetadataFieldOption] = []
    for field_name in _METADATA_FIELD_ORDER:
        groups = grouped.get(field_name)
        if not groups:
            continue
        if field_name == "series" and merged_book.series_name:
            default_value: Any = {
                "name": merged_book.series_name,
                "position": merged_book.series_position,
            }
        elif field_name == "description":
            default_value = chosen_description
        else:
            default_value = getattr(merged_book, field_name, None)
        default_key = None if _is_empty_value(default_value) else _option_value_key(default_value)
        entries = list(groups.items())
        if default_key and default_key not in groups:
            entries.append(
                (default_key, {"value": default_value, "sources": ["merged"], "first_index": -1})
            )
        if len(entries) < 2:
            continue
        entries.sort(key=lambda item: (0 if item[0] == default_key else 1, item[1]["first_index"]))
        for key, entry in entries[:6]:
            sources = entry["sources"]
            if sources == ["merged"]:
                label = "Best match"
            else:
                label = ", ".join(_PROVIDER_LABELS.get(source, source) for source in sources)
            options.append(
                MetadataFieldOption(
                    field=field_name,
                    value=entry["value"],
                    source=sources[0] if sources else "merged",
                    label=label,
                    sources=sources,
                    is_default=(key == default_key),
                )
            )
    return options


_PROVIDER_LABELS = {
    "hardcover": "Hardcover",
    "google_books": "Google Books",
    "open_library": "Open Library",
    "library_of_congress": "Library of Congress",
    "wikidata": "Wikidata",
    "openalex": "OpenAlex",
}


def _normalize_cover_url(url: str | None) -> str | None:
    if not url or not str(url).strip():
        return None
    value = str(url).strip()
    if value.startswith("http://"):
        value = "https://" + value[len("http://"):]
    return value


def _cover_candidates_for(results: list[MetadataResult]) -> list[CoverOption]:
    out: list[CoverOption] = []
    seen: set[str] = set()
    for result in results:
        url = _normalize_cover_url(result.book.cover_url)
        if not url or url in seen:
            continue
        seen.add(url)
        out.append(
            CoverOption(
                url=url,
                source=result.source,
                label=_PROVIDER_LABELS.get(result.source, result.source),
            )
        )
    return out


def _first(values: list[str] | None) -> str | None:
    if not values:
        return None
    return values[0]


def _first_text(value: Any) -> str | None:
    values = _strings(value)
    return values[0] if values else None


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                for key in ("title", "name", "value"):
                    candidate = item.get(key)
                    if isinstance(candidate, str) and candidate.strip():
                        out.append(candidate.strip())
                        break
        return out
    return []


def _binding_value(binding: dict[str, Any], key: str) -> str | None:
    item = binding.get(key)
    if not isinstance(item, dict):
        return None
    value = item.get("value")
    return value if isinstance(value, str) and value.strip() else None


def _openalex_abstract(inverted: Any) -> str | None:
    if not isinstance(inverted, dict) or not inverted:
        return None
    positions: list[tuple[int, str]] = []
    for word, indexes in inverted.items():
        if not isinstance(word, str) or not isinstance(indexes, list):
            continue
        for index in indexes:
            if isinstance(index, int):
                positions.append((index, word))
    if not positions:
        return None
    positions.sort(key=lambda item: item[0])
    text = " ".join(word for _, word in positions)
    return re.sub(r"\s+([.,;:!?])", r"\1", text).strip()


_IMPRINT_PHRASES = {
    "thrift editions", "penguin classics", "oxford world s classics", "wordsworth classics",
    "bantam classics", "signet classics", "vintage classics", "modern library",
    "everyman s library", "library of america", "loeb classical library", "collector s library",
    "dover thrift", "dover thrift editions",
}
_IMPRINT_WORDS = {
    "edition", "editions", "classic", "classics", "library", "press", "publication",
    "publications", "imprint", "thrift", "collection", "collectors", "collector",
}


def _normalized_words(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").casefold()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text).strip()


def _split_title_subtitle(title: str | None, subtitle: str | None) -> tuple[str, str | None]:
    """Split "Flatland: A Romance of Many Dimensions" into title + subtitle."""
    title_value = (title or "").strip()
    subtitle_value = (subtitle or "").strip()
    if not title_value or not subtitle_value:
        return title_value, subtitle_value or None
    title_key = re.sub(r"[^a-z0-9]+", "", _normalized_words(title_value))
    subtitle_key = re.sub(r"[^a-z0-9]+", "", _normalized_words(subtitle_value))
    if not title_key or not subtitle_key or len(subtitle_key) < 4:
        return title_value, subtitle_value
    if not title_key.endswith(subtitle_key):
        return title_value, subtitle_value
    if title_key == subtitle_key:
        return title_value, None

    separators = list(re.finditer(r"[:;|]|\s[–—]\s|\s-\s", title_value))
    for match in reversed(separators):
        suffix = title_value[match.end():].strip()
        if re.sub(r"[^a-z0-9]+", "", _normalized_words(suffix)) == subtitle_key:
            prefix = title_value[:match.start()].strip()
            if prefix:
                return prefix, subtitle_value
    prefix = title_value[: max(0, len(title_value) - len(subtitle_value))].rstrip(" :-–—;|,")
    if prefix:
        return prefix, subtitle_value
    return title_value, subtitle_value


def _series_looks_like_imprint(series_name: str | None, publisher: str | None) -> bool:
    if not series_name:
        return False
    series_key = _normalized_words(series_name)
    publisher_key = _normalized_words(publisher)
    if not series_key:
        return False
    if publisher_key and series_key == publisher_key:
        return True
    if any(phrase in series_key for phrase in _IMPRINT_PHRASES):
        return True
    series_tokens = set(series_key.split())
    publisher_tokens = set(publisher_key.split())
    if series_tokens & _IMPRINT_WORDS and series_tokens & publisher_tokens:
        return True
    return False


_SERIES_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "book", "books", "novel", "novels",
    "series", "chronicles", "saga", "trilogy", "volume", "vol",
}


def _series_word_tokens(value: str) -> set[str]:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").casefold()
    return {
        token
        for token in re.split(r"[^a-z0-9]+", ascii_text)
        if token and token not in _SERIES_STOPWORDS
    }


def _subtitle_is_series_variant(subtitle: str, series_name: str) -> bool:
    subtitle_tokens = _series_word_tokens(subtitle)
    series_tokens = _series_word_tokens(series_name)
    if not subtitle_tokens or not series_tokens:
        return False
    if subtitle_tokens == series_tokens:
        return True
    overlap = subtitle_tokens & series_tokens
    if len(overlap) < 2:
        return False
    if overlap != subtitle_tokens and overlap != series_tokens:
        return False
    return len(overlap) / max(len(subtitle_tokens), len(series_tokens)) >= 0.75


_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19", "twenty": "20",
    "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5",
    "sixth": "6", "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10",
}


def _number_value(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip().casefold().lstrip("#")
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return text
    return _NUMBER_WORDS.get(text)


def _clean_series_name(value: str) -> str:
    name = value.strip(" ,;:#-()")
    match = re.match(r"^(the|a|an)\s+(.+)$", name, re.IGNORECASE)
    if match and match.group(1)[0].islower():
        name = match.group(1).capitalize() + " " + match.group(2)
    return name


def _parse_series(value: str | None) -> tuple[str | None, str | None]:
    if not value or not str(value).strip():
        return None, None
    text = " ".join(str(value).split()).strip()
    patterns = [
        r"^(.*?)\s*\(\s*#?\s*(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+)?)\s*\)$",
        r"^(.*?)\s*#\s*(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+)?)$",
        r"^(.*?)\s*[,;:]\s*(?:book\s+)?#?\s*(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+)?)$",
        r"^(.*?)\s+(?:book\s+)?#?(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+)?)$",
    ]
    for pattern in patterns:
        match = re.match(pattern, text, re.IGNORECASE)
        if match and match.group(1).strip(" ,;:#-()"):
            return _clean_series_name(match.group(1)), match.group(2).strip()
    return text, None


def _parse_series_from_subtitle(value: str | None) -> tuple[str | None, str | None, str | None]:
    """Return (cleaned_subtitle, series_name, series_position) for series-like subtitles."""
    if not value or not str(value).strip():
        return value, None, None
    original = " ".join(str(value).split()).strip()
    # "Book One of the Stormlight Archive"
    match = re.match(r"^book\s+([a-z0-9]+(?:\.[0-9]+)?)\s+of\s+(.+)$", original, re.IGNORECASE)
    if match:
        position = _number_value(match.group(1))
        if position and match.group(2).strip():
            return None, _clean_series_name(match.group(2)), position
    # "The Stormlight Archive, Book 2" / "Series Book 2"
    match = re.match(r"^(.+?)[,\s]+book\s+([a-z0-9]+(?:\.[0-9]+)?)$", original, re.IGNORECASE)
    if match:
        position = _number_value(match.group(2))
        if position and match.group(1).strip():
            return None, _clean_series_name(match.group(1)), position
    # "Wayfarers, #1", "The Empyrean (#1)", "Discworld ; 4"
    series_name, position = _parse_series(original)
    if series_name and position:
        return None, series_name, position
    return value, None, None
