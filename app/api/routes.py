from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.schemas import (
    BookCreate,
    BookRead,
    CopyCreate,
    CopyRead,
    LocationCreate,
    LocationRead,
    ResolveRequest,
    ResolveResponse,
)
from app.core.isbn import BarcodeType, ISBNError, canonicalize_isbn, classify_barcode
from app.core.settings import Settings, get_settings
from app.db.models import Book, BookIdentifier, Copy, Location
from app.db.session import get_db
from app.services.metadata import MetadataResolver

router = APIRouter()


@router.post("/books/resolve", response_model=ResolveResponse, tags=["books"])
async def resolve_book(
    payload: ResolveRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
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
        return ResolveResponse(
            isbn_13=isbn_13,
            kind=barcode.kind.value,
            found_existing=True,
            source="local",
            book=BookRead.from_model(identifier.book),
            candidates=[isbn_13],
        )

    result = await MetadataResolver(settings).resolve(isbn_13)
    if result is None:
        return ResolveResponse(
            isbn_13=isbn_13,
            kind=barcode.kind.value,
            found_existing=False,
            source=None,
            book=None,
            warnings=["No metadata found. Enter book details manually."],
            candidates=[isbn_13],
        )

    return ResolveResponse(
        isbn_13=isbn_13,
        kind=barcode.kind.value,
        found_existing=False,
        source=result.source,
        book=result.book,
        warnings=result.warnings,
        candidates=[isbn_13],
    )


@router.get("/books", response_model=list[BookRead], tags=["books"])
def list_books(
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[BookRead]:
    statement = select(Book).order_by(Book.title)
    if q:
        statement = statement.where(Book.title.ilike(f"%{q}%"))
    return [BookRead.from_model(book) for book in db.scalars(statement).all()]


@router.get("/books/{book_id}", response_model=BookRead, tags=["books"])
def get_book(book_id: int, db: Session = Depends(get_db)) -> BookRead:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Book not found.")
    return BookRead.from_model(book)


@router.get("/locations", response_model=list[LocationRead], tags=["locations"])
def list_locations(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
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
def create_location(payload: LocationCreate, db: Session = Depends(get_db)) -> Location:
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


@router.get("/copies", response_model=list[CopyRead], tags=["copies"])
def list_copies(
    isbn: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CopyRead]:
    statement = (
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .order_by(Copy.created_at.desc(), Copy.id.desc())
    )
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


@router.get("/copies/{copy_id}", response_model=CopyRead, tags=["copies"])
def get_copy(copy_id: int, db: Session = Depends(get_db)) -> CopyRead:
    copy = db.scalar(
        select(Copy)
        .options(joinedload(Copy.book), joinedload(Copy.location))
        .where(Copy.id == copy_id)
    )
    if copy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Copy not found.")
    return CopyRead.from_model(copy)


@router.post("/copies", response_model=CopyRead, status_code=status.HTTP_201_CREATED, tags=["copies"])
def create_copy(
    payload: CopyCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CopyRead:
    isbn_13 = _canonical_or_400(payload.isbn)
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
                value=payload.isbn,
                normalized_value=isbn_13,
                is_primary=True,
            )
        )
    else:
        book = identifier.book

    copy = Copy(
        book=book,
        location=location,
        owner_name=payload.owner_name or settings.default_owner_name,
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


def _book_from_create(payload: BookCreate) -> Book:
    return Book(
        title=payload.title,
        subtitle=payload.subtitle,
        authors_json=payload.authors,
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
