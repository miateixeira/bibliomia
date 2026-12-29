import re
import unicodedata
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import (
    BookCreate,
    BookListRead,
    BookPatch,
    BookRead,
    BookSearchResult,
    BorrowerCreate,
    BorrowerIdentity,
    BorrowerPatch,
    BorrowerRead,
    BulkCopyDelete,
    BulkCopyMove,
    BulkCopyResponse,
    BulkFailure,
    CopyCreate,
    CopyDeleteResponse,
    CopyPatch,
    CopyRead,
    CoverOption,
    FacetCount,
    LoanCreate,
    LoanRead,
    LoanReturn,
    LocationCreate,
    LocationDeleteResponse,
    LocationRead,
    MetadataLookupRequest,
    MetadataLookupResponse,
    MetadataRefreshResponse,
    NormalizeGenresResponse,
    OwnerSettingsRead,
    OwnerSettingsUpdate,
    ResolveRequest,
    ResolveResponse,
    SummaryRead,
)
from app.core.genres import CANONICAL_GENRES, clean_stored_genres, normalize_genres
from app.core.isbn import BarcodeType, ISBNError, canonicalize_isbn, classify_barcode
from app.core.settings import Settings, get_settings
from app.db.models import Book, BookIdentifier, Borrower, Copy, Loan, Location
from app.db.session import get_db
from app.services.ha_members import ha_person_entries
from app.services.metadata import MetadataResolver
from app.services.owner_settings import (
    clear_saved_owner_person_ids,
    owner_settings_payload,
    resolved_owner_names,
    set_saved_owner_person_ids,
)

router = APIRouter()


def _normalize_match_text(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()


def _possible_duplicate_books(
    db: Session, title: str | None, authors: list[str] | None
) -> list[BookRead]:
    norm_title = _normalize_match_text(title)
    if not norm_title:
        return []
    norm_authors = {_normalize_match_text(a) for a in (authors or []) if _normalize_match_text(a)}
    matches: list[BookRead] = []
    candidates = db.scalars(select(Book).options(joinedload(Book.identifiers)).order_by(Book.title)).unique().all()
    for candidate in candidates:
        if _normalize_match_text(candidate.title) != norm_title:
            continue
        candidate_authors = {
            _normalize_match_text(a) for a in (candidate.authors_json or []) if _normalize_match_text(a)
        }
        if norm_authors and candidate_authors and not (norm_authors & candidate_authors):
            continue
        matches.append(BookRead.from_model(candidate))
        if len(matches) >= 5:
            break
    return matches


@router.post("/books/resolve", response_model=ResolveResponse, tags=["books"])
async def resolve_book(
    payload: ResolveRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ResolveResponse:
    barcode = classify_barcode(payload.isbn)
    if barcode.kind is BarcodeType.INVALID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=barcode.issue or "Invalid barcode.",
        )
    if barcode.isbn_13 is None:
        return ResolveResponse(
            kind=barcode.kind.value,
            found_existing=False,
            source=None,
            book=None,
            warnings=[barcode.issue] if barcode.issue else [],
        )

    isbn_13 = barcode.isbn_13
    identifier = db.scalar(
        select(BookIdentifier)
        .options(joinedload(BookIdentifier.book))
        .where(BookIdentifier.scheme == "isbn_13", BookIdentifier.normalized_value == isbn_13)
    )
    if identifier is not None:
        existing_copies = db.scalars(
            select(Copy)
            .options(joinedload(Copy.book), joinedload(Copy.location))
            .where(Copy.book_id == identifier.book_id)
            .order_by(Copy.created_at.desc(), Copy.id.desc())
        ).all()
        return ResolveResponse(
            isbn_13=isbn_13,
            kind=barcode.kind.value,
            found_existing=True,
            source="local",
            book=BookRead.from_model(identifier.book),
            candidates=[isbn_13],
            existing_copies=[CopyRead.from_model(copy) for copy in existing_copies],
            cover_candidates=(
                [CoverOption(url=identifier.book.cover_url, source="library", label="Saved cover")]
                if identifier.book.cover_url
                else []
            ),
        )

    result = await MetadataResolver(settings).resolve(isbn_13)
    if result is None:
        return ResolveResponse(
            isbn_13=isbn_13,
            kind=barcode.kind.value,
            found_existing=False,
            source=None,
            book=None,
            warnings=["No metadata found in configured providers. Enter book details manually."],
            candidates=[isbn_13],
        )

    possible_duplicates = _possible_duplicate_books(db, result.book.title, result.book.authors)
    warnings = list(result.warnings)
    if possible_duplicates:
        warnings.append(
            "Possible duplicate in the library: "
            + ", ".join(book.title for book in possible_duplicates)
            + "."
        )
    return ResolveResponse(
        isbn_13=isbn_13,
        kind=barcode.kind.value,
        found_existing=False,
        source=result.source,
        book=result.book,
        warnings=warnings,
        candidates=[isbn_13],
        possible_duplicates=possible_duplicates,
        cover_candidates=result.cover_candidates,
        metadata_options=result.field_options,
    )


_SURNAME_PARTICLES = {
    "al", "bin", "da", "de", "del", "della", "den", "der", "di", "du", "el",
    "ibn", "la", "le", "st", "ten", "ter", "van", "von",
}


def _fold_sort_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", (ascii_text or value).casefold()).strip()


def _author_sort_key(name: str | None) -> str:
    cleaned = re.sub(r"\s+", " ", (name or "").strip())
    if not cleaned:
        return ""
    # "Last, First" form.
    if "," in cleaned:
        surname = cleaned.split(",", 1)[0].strip()
        return _fold_sort_text(surname)
    tokens = cleaned.split(" ")
    surname_tokens = [tokens[-1]]
    index = len(tokens) - 2
    while index >= 0 and tokens[index].strip(".").casefold() in _SURNAME_PARTICLES:
        surname_tokens.insert(0, tokens[index])
        index -= 1
    key = _fold_sort_text(" ".join(surname_tokens))
    return key or _fold_sort_text(tokens[-1])


def _series_position_key(value: str | None) -> tuple[float, str]:
    match = re.search(r"\d+(?:\.\d+)?", value or "")
    if not match:
        return (float("inf"), (value or "").casefold())
    return (float(match.group(0)), (value or "").casefold())


def _book_sort_key(book: Book, sort: str):
    title = _fold_sort_text(book.title or "")
    authors = book.authors_json or []
    first_author = _author_sort_key(authors[0] if authors else None)
    if sort == "author":
        return (first_author or "~", title)
    if sort == "series":
        series_key = _fold_sort_text(book.series_name or "")
        return (
            "" if series_key else "~",
            series_key,
            _series_position_key(book.series_position),
            title,
        )
    if sort == "recently_added":
        return ((book.created_at.isoformat() if book.created_at else ""),)
    if sort == "recent_activity":
        return (str(getattr(book, "_recent_activity", None) or ""),)
    return (title, first_author)


@router.get("/books", response_model=list[BookListRead], tags=["books"])
def list_books(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None),
    location_id: int | None = Query(default=None),
    owner: str | None = Query(default=None),
    author: str | None = Query(default=None),
    genre: str | None = Query(default=None),
    series: str | None = Query(default=None),
    available: bool | None = Query(default=None),
    sort: str = Query(default="title"),
) -> list[BookRead]:
    sort = (sort or "title").strip().lower()
    allowed_sorts = {"title", "author", "series", "recently_added", "recent_activity"}
    if sort not in allowed_sorts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid sort.")

    statement = select(Book).options(joinedload(Book.identifiers))
    if q:
        pattern = f"%{q.strip().lower()}%"
        authors_text = func.lower(func.coalesce(cast(Book.authors_json, String), ""))
        genres_text = func.lower(func.coalesce(cast(Book.genres_json, String), ""))
        statement = statement.outerjoin(BookIdentifier, BookIdentifier.book_id == Book.id).where(
            or_(
                func.lower(Book.title).like(pattern),
                func.lower(func.coalesce(Book.subtitle, "")).like(pattern),
                func.lower(func.coalesce(Book.publisher, "")).like(pattern),
                authors_text.like(pattern),
                genres_text.like(pattern),
                func.lower(func.coalesce(Book.series_name, "")).like(pattern),
                func.lower(func.coalesce(BookIdentifier.normalized_value, "")).like(pattern),
                func.lower(func.coalesce(BookIdentifier.value, "")).like(pattern),
            )
        )
    if genre:
        g = f"%{genre.strip().lower()}%"
        genres_text = func.lower(func.coalesce(cast(Book.genres_json, String), ""))
        statement = statement.where(genres_text.like(g))
    if author:
        target_author = _author_filter_key(author)
        matching_ids = [
            book_id
            for book_id, authors in db.execute(
                select(Book.id, Book.authors_json).where(Book.authors_json.is_not(None))
            ).all()
            if any(_author_filter_key(name) == target_author for name in (authors or []))
        ]
        if matching_ids:
            statement = statement.where(Book.id.in_(matching_ids))
        else:
            statement = statement.where(Book.id == -1)
    if series:
        target_key = _series_key(series)
        matching_ids = [
            book_id
            for book_id, series_name in db.execute(
                select(Book.id, Book.series_name).where(Book.series_name.is_not(None))
            ).all()
            if _series_key(series_name) == target_key
        ]
        if matching_ids:
            statement = statement.where(Book.id.in_(matching_ids))
        else:
            statement = statement.where(Book.id == -1)

    if location_id is not None or available is not None or owner:
        statement = statement.join(Copy, Copy.book_id == Book.id)
        if location_id is not None:
            statement = statement.where(Copy.location_id == location_id)
        if owner:
            statement = statement.where(Copy.owner_name == owner.strip())
        if available is True:
            statement = statement.where(Copy.status == "available")
        elif available is False:
            statement = statement.where(Copy.status != "available")

    statement = statement.distinct()
    books = list(db.scalars(statement).unique().all())

    if sort == "recent_activity":
        rows = db.execute(
            select(Loan.copy_id, func.max(func.coalesce(Loan.returned_at, Loan.checked_out_at)))
            .group_by(Loan.copy_id)
        ).all()
        last_by_copy = {copy_id: ts for copy_id, ts in rows}
        copy_rows = db.execute(select(Copy.id, Copy.book_id)).all()
        copies_by_book: dict[int, list[int]] = {}
        for copy_id, book_id in copy_rows:
            copies_by_book.setdefault(book_id, []).append(copy_id)
        for book in books:
            timestamps = [last_by_copy[cid] for cid in copies_by_book.get(book.id, []) if cid in last_by_copy]
            book._recent_activity = max(timestamps) if timestamps else None

    reverse = sort in {"recently_added", "recent_activity"}
    books.sort(key=lambda b: _book_sort_key(b, sort), reverse=reverse)
    # stable tiebreaker for recency sorts
    if reverse:
        books.sort(key=lambda b: (b.title or "").casefold())
        books.sort(key=lambda b: _book_sort_key(b, sort), reverse=True)

    book_ids = [book.id for book in books]
    counts_by_book: dict[int, dict[str, int]] = {}
    if book_ids:
        count_rows = db.execute(
            select(Copy.book_id, Copy.status, func.count(Copy.id))
            .where(Copy.book_id.in_(book_ids))
            .group_by(Copy.book_id, Copy.status)
        ).all()
        for book_id, copy_status, count in count_rows:
            counts_by_book.setdefault(book_id, {})[copy_status] = int(count)

    items: list[BookListRead] = []
    for book in books:
        counts = counts_by_book.get(book.id, {})
        items.append(
            BookListRead.from_model(
                book,
                available_copies=counts.get("available", 0),
                checked_out_copies=counts.get("checked_out", 0),
                total_copies=sum(counts.values()),
            )
        )
    return items


@router.get("/books/search", response_model=list[BookSearchResult], tags=["books"])
async def search_books(
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None),
    title: str | None = Query(default=None),
    author: str | None = Query(default=None),
) -> list[BookSearchResult]:
    if not any((value or "").strip() for value in (q, title, author)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enter a title, author, or search query.",
        )
    return await MetadataResolver(settings).search(query=q, title=title, author=author)


@router.post(
    "/books/lookup-metadata",
    response_model=MetadataLookupResponse,
    tags=["books"],
)
async def lookup_book_metadata(
    payload: MetadataLookupRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetadataLookupResponse:
    title = payload.title.strip()
    if not title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Title is required.",
        )
    result = await MetadataResolver(settings).resolve_title_author(
        title, payload.authors
    )
    if result is None:
        return MetadataLookupResponse(
            source=None,
            proposed_book=None,
            warnings=["No metadata found from configured providers."],
        )
    return MetadataLookupResponse(
        source=result.source,
        proposed_book=result.book,
        warnings=result.warnings,
        cover_candidates=result.cover_candidates,
        metadata_options=result.field_options,
    )


@router.get("/books/{book_id}", response_model=BookRead, tags=["books"])
def get_book(book_id: int, db: Annotated[Session, Depends(get_db)]) -> BookRead:
    book = db.scalar(select(Book).options(joinedload(Book.identifiers)).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")
    return BookRead.from_model(book)


@router.patch("/books/{book_id}", response_model=BookRead, tags=["books"])
def update_book(
    book_id: int,
    payload: BookPatch,
    db: Annotated[Session, Depends(get_db)],
) -> BookRead:
    book = db.scalar(select(Book).options(joinedload(Book.identifiers)).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "title" in changes:
        title = (changes["title"] or "").strip()
        if not title:
            raise HTTPException(status_code=400, detail="Title is required.")
        book.title = title
    if "subtitle" in changes:
        book.subtitle = changes["subtitle"]
    if "authors" in changes:
        book.authors_json = [a.strip() for a in (changes["authors"] or []) if a and a.strip()]
    if "genres" in changes:
        book.genres_json = normalize_genres(changes["genres"] or [])
    if "series_name" in changes:
        book.series_name = (changes["series_name"] or "").strip() or None
    if "series_position" in changes:
        book.series_position = (changes["series_position"] or "").strip() or None
    if "reference_only" in changes:
        book.reference_only = bool(changes["reference_only"])
    if "description" in changes:
        book.description = changes["description"]
    if "publisher" in changes:
        book.publisher = changes["publisher"]
    if "published_date" in changes:
        book.published_date = changes["published_date"]
    if "cover_url" in changes:
        book.cover_url = changes["cover_url"]
    if "metadata_source" in changes:
        book.metadata_source = changes["metadata_source"]
    db.commit()
    db.refresh(book)
    return BookRead.from_model(book)


@router.post(
    "/books/{book_id}/refresh-metadata",
    response_model=MetadataRefreshResponse,
    tags=["books"],
)
async def refresh_book_metadata(
    book_id: int,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetadataRefreshResponse:
    book = db.scalar(select(Book).options(joinedload(Book.identifiers)).where(Book.id == book_id))
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")
    identifier = next(
        (i for i in book.identifiers if i.scheme == "isbn_13"),
        book.identifiers[0] if book.identifiers else None,
    )
    resolver = MetadataResolver(settings)
    if identifier is None:
        result = await resolver.resolve_title_author(book.title, book.authors_json or [])
    else:
        try:
            isbn_13 = canonicalize_isbn(identifier.normalized_value or identifier.value)
        except ISBNError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        result = await resolver.resolve(isbn_13)
    current = BookRead.from_model(book)
    if result is None:
        return MetadataRefreshResponse(
            source=None,
            proposed_book=None,
            warnings=["No metadata found from configured providers."],
            current_book=current,
        )
    return MetadataRefreshResponse(
        source=result.source,
        proposed_book=result.book,
        warnings=result.warnings,
        current_book=current,
        cover_candidates=result.cover_candidates,
        metadata_options=result.field_options,
    )


@router.get("/genres", response_model=list[str], tags=["books"])
def list_genres(
    db: Annotated[Session, Depends(get_db)],
    include_canonical: bool = Query(default=False),
) -> list[str]:
    books = db.scalars(select(Book).where(Book.genres_json.is_not(None))).all()
    values: set[str] = set(CANONICAL_GENRES) if include_canonical else set()
    for book in books:
        values.update(normalize_genres(book.genres_json or []))
    return sorted(values, key=str.casefold)


@router.get("/genres/summary", response_model=list[FacetCount], tags=["books"])
def list_genre_counts(db: Annotated[Session, Depends(get_db)]) -> list[FacetCount]:
    books = db.scalars(select(Book).where(Book.genres_json.is_not(None))).all()
    counts: dict[str, dict[str, Any]] = {}
    for book in books:
        for genre in normalize_genres(book.genres_json or []):
            key = genre.casefold()
            entry = counts.setdefault(key, {"name": genre, "count": 0})
            entry["count"] += 1
    return [FacetCount(**entry) for entry in sorted(counts.values(), key=lambda item: item["name"].casefold())]


@router.get("/authors", response_model=list[FacetCount], tags=["books"])
def list_authors(db: Annotated[Session, Depends(get_db)]) -> list[FacetCount]:
    books = db.scalars(select(Book)).all()
    counts: dict[str, dict[str, Any]] = {}
    for book in books:
        seen_for_book: set[str] = set()
        for author in book.authors_json or []:
            if not isinstance(author, str) or not author.strip():
                continue
            name = " ".join(author.split()).strip()
            key = _author_filter_key(name)
            if not key or key in seen_for_book:
                continue
            seen_for_book.add(key)
            entry = counts.setdefault(key, {"name": name, "count": 0})
            entry["count"] += 1
    return [FacetCount(**entry) for entry in sorted(counts.values(), key=lambda item: item["name"].casefold())]


@router.get("/series", response_model=list[str], tags=["books"])
def list_series(db: Annotated[Session, Depends(get_db)]) -> list[str]:
    values = db.scalars(
        select(Book.series_name).where(Book.series_name.is_not(None)).distinct()
    ).all()
    # Group spelling variants of the same series and show the shortest label.
    by_key: dict[str, str] = {}
    for value in values:
        if not value or not value.strip():
            continue
        cleaned = value.strip()
        key = _series_key(cleaned)
        if not key:
            continue
        if key not in by_key or len(cleaned) < len(by_key[key]):
            by_key[key] = cleaned
    return sorted(by_key.values(), key=str.casefold)


_SERIES_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "book", "books", "novel", "novels",
    "series", "chronicles", "saga", "trilogy", "volume", "vol",
}


def _author_filter_key(value: str | None) -> str:
    return _fold_sort_text(value or "")


def _series_key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").casefold()
    tokens = [
        token
        for token in re.split(r"[^a-z0-9]+", ascii_text)
        if token and token not in _SERIES_STOPWORDS
    ]
    return " ".join(sorted(tokens))


@router.post("/books/normalize-genres", response_model=NormalizeGenresResponse, tags=["books"])
def normalize_library_genres(db: Annotated[Session, Depends(get_db)]) -> NormalizeGenresResponse:
    books = list(db.scalars(select(Book)).all())
    updated = 0
    for book in books:
        old = book.genres_json or []
        new = clean_stored_genres(old)
        if new != old:
            book.genres_json = new
            updated += 1
    db.commit()
    return NormalizeGenresResponse(updated_books=updated, total_books=len(books))


@router.get("/locations", response_model=list[LocationRead], tags=["locations"])
def list_locations(
    db: Annotated[Session, Depends(get_db)],
    include_inactive: bool = False,
) -> list[Location]:
    statement = select(Location).order_by(Location.sort_order, Location.name)
    if not include_inactive:
        statement = statement.where(Location.active.is_(True))
    return list(db.scalars(statement).all())


@router.post(
    "/locations",
    response_model=LocationRead,
    status_code=status.HTTP_201_CREATED,
    tags=["locations"],
)
def create_location(payload: LocationCreate, db: Annotated[Session, Depends(get_db)]) -> Location:
    existing = db.scalar(select(Location).where(Location.code == payload.code))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Location code already exists.",
        )
    if payload.parent_id is not None and db.get(Location, payload.parent_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent location not found.")

    location = Location(**payload.model_dump())
    db.add(location)
    db.commit()
    db.refresh(location)
    return location


@router.patch("/locations/{location_id}", response_model=LocationRead, tags=["locations"])
def update_location(
    location_id: int,
    payload: LocationCreate,
    db: Annotated[Session, Depends(get_db)],
) -> Location:
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    if payload.code != location.code:
        existing = db.scalar(select(Location).where(Location.code == payload.code))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Location code already exists.",
            )
    if payload.parent_id == location_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Location cannot be its own parent.")
    if payload.parent_id is not None and db.get(Location, payload.parent_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent location not found.")

    for field, value in payload.model_dump().items():
        setattr(location, field, value)
    db.commit()
    db.refresh(location)
    return location


@router.delete(
    "/locations/{location_id}",
    response_model=LocationDeleteResponse,
    tags=["locations"],
)
def delete_location(
    location_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> LocationDeleteResponse:
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    copy_count = db.scalar(
        select(func.count()).select_from(Copy).where(Copy.location_id == location_id)
    ) or 0
    if copy_count:
        noun = "copy is" if copy_count == 1 else "copies are"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot delete location: {copy_count} {noun} still assigned. "
                "Move or remove them first."
            ),
        )
    child_count = db.scalar(
        select(func.count()).select_from(Location).where(Location.parent_id == location_id)
    ) or 0
    if child_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot delete location while child locations reference it. "
                "Reassign or delete them first."
            ),
        )
    db.delete(location)
    db.commit()
    return LocationDeleteResponse(location_id=location_id)


@router.get("/copies", response_model=list[CopyRead], tags=["copies"])
def list_copies(
    db: Annotated[Session, Depends(get_db)],
    isbn: str | None = Query(default=None),
    book_id: int | None = Query(default=None),
) -> list[CopyRead]:
    statement = (
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .order_by(Copy.created_at.desc(), Copy.id.desc())
    )
    if book_id is not None:
        statement = statement.where(Copy.book_id == book_id)
    if isbn:
        isbn_13 = _canonical_or_400(isbn)
        statement = statement.join(Book, Book.id == Copy.book_id).join(
            BookIdentifier, BookIdentifier.book_id == Book.id
        ).where(
            BookIdentifier.scheme == "isbn_13",
            BookIdentifier.normalized_value == isbn_13,
        )
    copies = db.scalars(statement).all()
    return [CopyRead.from_model(copy) for copy in copies]


def _copy_or_404(db: Session, copy_id: int) -> Copy:
    copy = db.scalar(
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .where(Copy.id == copy_id)
    )
    if copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copy not found.")
    return copy


def _active_loan_for_copy(db: Session, copy_id: int) -> Loan | None:
    return db.scalar(select(Loan).where(Loan.copy_id == copy_id, Loan.returned_at.is_(None)))


@router.get("/copies/{copy_id}", response_model=CopyRead, tags=["copies"])
def get_copy(copy_id: int, db: Annotated[Session, Depends(get_db)]) -> CopyRead:
    return CopyRead.from_model(_copy_or_404(db, copy_id))


@router.post("/copies/bulk-move", response_model=BulkCopyResponse, tags=["copies"])
def bulk_move_copies(payload: BulkCopyMove, db: Annotated[Session, Depends(get_db)]) -> BulkCopyResponse:
    location = db.get(Location, payload.location_id)
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    if not location.active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot move copies to an inactive location.",
        )
    response = BulkCopyResponse()
    seen: set[int] = set()
    for copy_id in payload.copy_ids:
        if copy_id in seen:
            continue
        seen.add(copy_id)
        copy = db.get(Copy, copy_id)
        if copy is None:
            response.failed.append(BulkFailure(copy_id=copy_id, detail="Copy not found."))
            continue
        copy.location = location
        copy.location_id = location.id
        response.succeeded.append(copy_id)
    db.commit()
    return response


@router.post("/copies/bulk-delete", response_model=BulkCopyResponse, tags=["copies"])
def bulk_delete_copies(payload: BulkCopyDelete, db: Annotated[Session, Depends(get_db)]) -> BulkCopyResponse:
    response = BulkCopyResponse()
    seen: set[int] = set()
    for copy_id in payload.copy_ids:
        if copy_id in seen:
            continue
        seen.add(copy_id)
        copy = db.get(Copy, copy_id)
        if copy is None:
            response.failed.append(BulkFailure(copy_id=copy_id, detail="Copy not found."))
            continue
        if copy.status == "checked_out" or _active_loan_for_copy(db, copy_id) is not None:
            response.failed.append(
                BulkFailure(copy_id=copy_id, detail="Cannot remove a checked-out copy. Return it first.")
            )
            continue
        book_id = copy.book_id
        for loan in db.scalars(select(Loan).where(Loan.copy_id == copy_id)).all():
            db.delete(loan)
        db.delete(copy)
        db.flush()
        remaining = db.scalar(select(func.count()).select_from(Copy).where(Copy.book_id == book_id))
        if (remaining or 0) == 0:
            book = db.get(Book, book_id)
            if book is not None:
                db.delete(book)
                if book_id not in response.deleted_book_ids:
                    response.deleted_book_ids.append(book_id)
        response.succeeded.append(copy_id)
    db.commit()
    return response


@router.patch("/copies/{copy_id}", response_model=CopyRead, tags=["copies"])
def update_copy(
    copy_id: int,
    payload: CopyPatch,
    db: Annotated[Session, Depends(get_db)],
) -> CopyRead:
    copy = _copy_or_404(db, copy_id)
    location = db.get(Location, payload.location_id)
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    if not location.active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot move a copy to an inactive location.",
        )

    copy.location = location
    copy.location_id = location.id
    db.commit()
    db.refresh(copy)
    return CopyRead.from_model(_copy_or_404(db, copy_id))


@router.delete("/copies/{copy_id}", response_model=CopyDeleteResponse, tags=["copies"])
def delete_copy(copy_id: int, db: Annotated[Session, Depends(get_db)]) -> CopyDeleteResponse:
    copy = _copy_or_404(db, copy_id)
    if copy.status == "checked_out" or _active_loan_for_copy(db, copy_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot remove a checked-out copy. Return it first.",
        )

    book_id = copy.book_id
    # Returned loan rows still reference the copy (copy_id is non-null). Since the copy is
    # not currently checked out, removing the physical copy also removes its loan history.
    for loan in db.scalars(select(Loan).where(Loan.copy_id == copy_id)).all():
        db.delete(loan)
    db.delete(copy)
    db.flush()

    book_deleted = False
    remaining = db.scalar(select(func.count()).select_from(Copy).where(Copy.book_id == book_id))
    if (remaining or 0) == 0:
        book = db.get(Book, book_id)
        if book is not None:
            db.delete(book)
            book_deleted = True

    db.commit()
    return CopyDeleteResponse(copy_id=copy_id, book_id=book_id, book_deleted=book_deleted)


@router.post("/copies", response_model=CopyRead, status_code=status.HTTP_201_CREATED, tags=["copies"])
def create_copy(
    payload: CopyCreate,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopyRead:
    raw_isbn = (payload.isbn or "").strip()
    isbn_13 = _canonical_or_400(raw_isbn) if raw_isbn else None
    location = db.get(Location, payload.location_id)
    if location is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Location not found.")
    if payload.inventory_code is not None:
        existing_inventory_code = db.scalar(
            select(Copy.id).where(Copy.inventory_code == payload.inventory_code)
        )
        if existing_inventory_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inventory code already exists.",
            )

    if isbn_13 is not None:
        identifier = db.scalar(
            select(BookIdentifier)
            .options(joinedload(BookIdentifier.book))
            .where(BookIdentifier.scheme == "isbn_13", BookIdentifier.normalized_value == isbn_13)
        )
        if identifier is None:
            book = _book_from_create(payload.book)
            db.add(book)
            db.flush()
            db.add(
                BookIdentifier(
                    book_id=book.id,
                    scheme="isbn_13",
                    value=raw_isbn,
                    normalized_value=isbn_13,
                    is_primary=True,
                )
            )
        else:
            book = identifier.book
    else:
        book = _book_from_create(payload.book)
        db.add(book)
        db.flush()

    owner_name = payload.owner_name.strip()
    if not owner_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner is required.",
        )
    allowed = resolved_owner_names(db, settings)
    matched_owner = next(
        (name for name in allowed if name.casefold() == owner_name.casefold()), None
    )
    if matched_owner is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner must be one of the configured household members.",
        )
    owner_name = matched_owner
    copy = Copy(
        book=book,
        location=location,
        owner_name=owner_name,
        inventory_code=payload.inventory_code,
        notes=payload.notes,
        status="available",
    )
    db.add(copy)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create copy because a unique constraint was violated.",
        ) from exc
    db.refresh(copy)

    copy = db.scalar(
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .where(Copy.id == copy.id)
    )
    return CopyRead.from_model(copy)


@router.get("/borrowers", response_model=list[BorrowerRead], tags=["borrowers"])
def list_borrowers(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None),
    include_inactive: bool = False,
) -> list[Borrower]:
    statement = select(Borrower).order_by(Borrower.display_name, Borrower.id)
    if not include_inactive:
        statement = statement.where(Borrower.active.is_(True))
    if q:
        statement = statement.where(Borrower.display_name.ilike(f"%{q.strip()}%"))
    return list(db.scalars(statement).all())


@router.post(
    "/borrowers",
    response_model=BorrowerRead,
    status_code=status.HTTP_201_CREATED,
    tags=["borrowers"],
)
def create_borrower(payload: BorrowerCreate, db: Annotated[Session, Depends(get_db)]) -> Borrower:
    phone = _normalize_phone(payload.phone)
    email = _normalize_email(payload.email)
    _ensure_contact(phone, email)
    duplicate = _existing_by_contact(db, phone, email)
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A borrower with that phone number or email already exists.",
        )

    borrower = Borrower(
        display_name=payload.display_name.strip(),
        phone=phone,
        email=email,
        notes=payload.notes,
    )
    db.add(borrower)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A borrower with that phone number or email already exists.",
        ) from exc
    db.refresh(borrower)
    return borrower


@router.patch(
    "/borrowers/{borrower_id}",
    response_model=BorrowerRead,
    tags=["borrowers"],
)
def update_borrower(
    borrower_id: int,
    payload: BorrowerPatch,
    db: Annotated[Session, Depends(get_db)],
) -> Borrower:
    borrower = db.get(Borrower, borrower_id)
    if borrower is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Borrower not found.")

    changes = payload.model_dump(exclude_unset=True)
    if "display_name" in changes:
        borrower.display_name = changes["display_name"].strip()
    if "phone" in changes:
        borrower.phone = _normalize_phone(changes["phone"])
    if "email" in changes:
        borrower.email = _normalize_email(changes["email"])
    if "notes" in changes:
        borrower.notes = changes["notes"]
    if "active" in changes:
        borrower.active = changes["active"]

    _ensure_contact(borrower.phone, borrower.email)
    duplicate = _existing_by_contact(db, borrower.phone, borrower.email, exclude_id=borrower.id)
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another borrower already uses that phone number or email.",
        )
    db.commit()
    db.refresh(borrower)
    return borrower


def _loan_statement():
    return select(Loan).options(
        joinedload(Loan.copy).joinedload(Copy.book),
        joinedload(Loan.copy).joinedload(Copy.location),
        joinedload(Loan.borrower),
    )


def _loans_from(db: Session, statement) -> list[LoanRead]:
    return [LoanRead.from_model(loan) for loan in db.scalars(statement).all()]


@router.post(
    "/loans",
    response_model=LoanRead,
    status_code=status.HTTP_201_CREATED,
    tags=["loans"],
)
def create_loan(payload: LoanCreate, db: Annotated[Session, Depends(get_db)]) -> LoanRead:
    copy = db.scalar(
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .where(Copy.id == payload.copy_id)
    )
    if copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copy not found.")

    open_loan = db.scalar(
        select(Loan.id).where(Loan.copy_id == copy.id, Loan.returned_at.is_(None))
    )
    if open_loan is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That copy is already checked out.",
        )
    if copy.book is not None and copy.book.reference_only:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This book is reference-only and cannot be checked out.",
        )
    if copy.status != "available":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"That copy is not available (status: {copy.status}).",
        )

    borrower = _resolve_borrower(db, payload.borrower)
    loan = Loan(
        borrower=borrower,
        copy=copy,
        due_at=payload.due_at,
        checkout_note=payload.checkout_note,
    )
    copy.status = "checked_out"
    db.add(loan)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Checkout rejected: that copy may already be checked out.",
        ) from exc

    loan = db.scalar(_loan_statement().where(Loan.id == loan.id))
    return LoanRead.from_model(loan)


@router.get("/loans", response_model=list[LoanRead], tags=["loans"])
def list_loans(
    db: Annotated[Session, Depends(get_db)],
    active: bool | None = Query(default=None),
    copy_id: int | None = Query(default=None),
    borrower_id: int | None = Query(default=None),
) -> list[LoanRead]:
    statement = _loan_statement().order_by(Loan.checked_out_at.desc(), Loan.id.desc())
    if active is True:
        statement = statement.where(Loan.returned_at.is_(None))
    elif active is False:
        statement = statement.where(Loan.returned_at.is_not(None))
    if copy_id is not None:
        statement = statement.where(Loan.copy_id == copy_id)
    if borrower_id is not None:
        statement = statement.where(Loan.borrower_id == borrower_id)
    return _loans_from(db, statement)


@router.get("/loans/active", response_model=list[LoanRead], tags=["loans"])
def list_active_loans(db: Annotated[Session, Depends(get_db)]) -> list[LoanRead]:
    statement = (
        _loan_statement()
        .where(Loan.returned_at.is_(None))
        .order_by(Loan.checked_out_at.desc(), Loan.id.desc())
    )
    return _loans_from(db, statement)


@router.post("/loans/{loan_id}/return", response_model=LoanRead, tags=["loans"])
def return_loan(
    loan_id: int,
    db: Annotated[Session, Depends(get_db)],
    payload: LoanReturn | None = None,
) -> LoanRead:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Loan not found.")
    if loan.returned_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This loan has already been returned.",
        )

    loan.returned_at = datetime.now(UTC)
    if payload is not None and payload.return_note:
        loan.return_note = payload.return_note

    copy = db.get(Copy, loan.copy_id)
    if copy is not None and copy.status == "checked_out":
        copy.status = "available"

    db.commit()

    loan = db.scalar(_loan_statement().where(Loan.id == loan.id))
    return LoanRead.from_model(loan)


@router.get("/owner-settings", response_model=OwnerSettingsRead, tags=["settings"])
def get_owner_settings(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OwnerSettingsRead:
    return OwnerSettingsRead(**owner_settings_payload(db, settings))


@router.put("/owner-settings", response_model=OwnerSettingsRead, tags=["settings"])
def update_owner_settings(
    payload: OwnerSettingsUpdate,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OwnerSettingsRead:
    available = {entity_id for entity_id, _ in ha_person_entries()}
    requested = [item.strip() for item in payload.entity_ids if isinstance(item, str)]
    unknown = sorted({item for item in requested if item not in available})
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown Home Assistant person(s): " + ", ".join(unknown),
        )
    selected: list[str] = []
    seen: set[str] = set()
    for entity_id in requested:
        if entity_id in available and entity_id not in seen:
            seen.add(entity_id)
            selected.append(entity_id)
    set_saved_owner_person_ids(db, selected)
    return OwnerSettingsRead(**owner_settings_payload(db, settings))


@router.delete("/owner-settings", response_model=OwnerSettingsRead, tags=["settings"])
def reset_owner_settings(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OwnerSettingsRead:
    clear_saved_owner_person_ids(db)
    return OwnerSettingsRead(**owner_settings_payload(db, settings))


@router.get("/summary", response_model=SummaryRead, tags=["summary"])
def get_summary(db: Annotated[Session, Depends(get_db)]) -> SummaryRead:
    books = db.scalar(select(func.count(Book.id))) or 0
    copies = db.scalar(select(func.count(Copy.id))) or 0
    locations = db.scalar(select(func.count(Location.id))) or 0
    copies_by_status = dict(
        db.execute(select(Copy.status, func.count(Copy.id)).group_by(Copy.status)).all()
    )
    active_loans = db.scalar(
        select(func.count(Loan.id)).where(Loan.returned_at.is_(None))
    ) or 0
    overdue_loans = db.scalar(
        select(func.count(Loan.id)).where(
            Loan.returned_at.is_(None), Loan.due_at.is_not(None), Loan.due_at < func.now()
        )
    ) or 0

    return SummaryRead(
        books=books,
        copies=copies,
        copies_by_status=copies_by_status,
        available_copies=copies_by_status.get("available", 0),
        checked_out_copies=copies_by_status.get("checked_out", 0),
        locations=locations,
        active_loans=active_loans,
        overdue_loans=overdue_loans,
        generated_at=datetime.now(UTC),
    )


def _ensure_contact(phone: str | None, email: str | None) -> None:
    if not phone and not email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A borrower needs a phone number or email.",
        )


def _normalize_phone(value: str | None) -> str | None:
    normalized = re.sub(r"[^0-9+]", "", value or "").strip()
    return normalized or None


def _normalize_email(value: str | None) -> str | None:
    normalized = (value or "").strip().lower()
    return normalized or None


def _existing_by_contact(
    db: Session,
    phone: str | None,
    email: str | None,
    exclude_id: int | None = None,
) -> Borrower | None:
    conditions: list = [Borrower.active.is_(True)]
    if exclude_id is not None:
        conditions.append(Borrower.id != exclude_id)
    if email:
        statement = select(Borrower).where(*conditions, Borrower.email == email)
        borrower = db.scalar(statement)
        if borrower is not None:
            return borrower
    if phone:
        statement = select(Borrower).where(*conditions, Borrower.phone == phone)
        borrower = db.scalar(statement)
        if borrower is not None:
            return borrower
    return None


def _resolve_borrower(db: Session, identity: BorrowerIdentity) -> Borrower:
    phone = _normalize_phone(identity.phone)
    email = _normalize_email(identity.email)
    name = identity.display_name.strip()

    matched = _existing_by_contact(db, phone, email)
    if matched is not None:
        return matched

    candidates = list(
        db.scalars(
            select(Borrower).where(
                Borrower.active.is_(True),
                func.lower(Borrower.display_name) == name.lower(),
            )
        ).all()
    )
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple borrowers share that name; add a phone number or email to pick one.",
        )

    _ensure_contact(phone, email)
    borrower = Borrower(display_name=name, phone=phone, email=email)
    db.add(borrower)
    db.flush()
    return borrower


def _book_from_create(payload: BookCreate) -> Book:
    return Book(
        title=payload.title,
        subtitle=payload.subtitle,
        authors_json=payload.authors,
        genres_json=normalize_genres(payload.genres),
        series_name=(payload.series_name or "").strip() or None,
        series_position=(payload.series_position or "").strip() or None,
        reference_only=payload.reference_only,
        description=payload.description,
        publisher=payload.publisher,
        published_date=payload.published_date,
        cover_url=payload.cover_url,
        metadata_source=payload.metadata_source,
    )


def _canonical_or_400(value: str) -> str:
    try:
        return canonicalize_isbn(value)
    except ISBNError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
