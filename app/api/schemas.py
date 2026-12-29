from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.descriptions import normalize_text
from app.core.publication import publication_year


class BookBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    subtitle: str | None = Field(default=None, max_length=500)
    authors: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)
    series_name: str | None = Field(default=None, max_length=255)
    series_position: str | None = Field(default=None, max_length=50)
    reference_only: bool = False
    description: str | None = None
    publisher: str | None = Field(default=None, max_length=255)
    published_date: str | None = Field(default=None, max_length=50)
    cover_url: str | None = Field(default=None, max_length=1000)
    metadata_source: str | None = Field(default=None, max_length=50)

    @field_validator("published_date", mode="before")
    @classmethod
    def _normalize_published_date(cls, value):
        return publication_year(value)

    @field_validator("description", mode="before")
    @classmethod
    def _normalize_description(cls, value):
        return normalize_text(value) if isinstance(value, str) else value


class BookCreate(BookBase):
    pass


class IdentifierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scheme: str
    value: str
    normalized_value: str
    is_primary: bool


class BookRead(BookBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
    identifiers: list[IdentifierRead] = Field(default_factory=list)

    @classmethod
    def from_model(cls, book) -> "BookRead":
        identifiers = []
        # Avoid lazy-load surprises outside session by using loaded collection when present.
        if "identifiers" in getattr(book, "__dict__", {}):
            identifiers = [IdentifierRead.model_validate(i) for i in book.identifiers]
        return cls(
            id=book.id,
            title=book.title,
            subtitle=book.subtitle,
            authors=book.authors_json or [],
            genres=book.genres_json or [],
            series_name=book.series_name,
            series_position=book.series_position,
            reference_only=bool(book.reference_only),
            description=book.description,
            publisher=book.publisher,
            published_date=book.published_date,
            cover_url=book.cover_url,
            metadata_source=book.metadata_source,
            created_at=book.created_at,
            updated_at=book.updated_at,
            identifiers=identifiers,
        )


class BookListRead(BookRead):
    available_copies: int = 0
    checked_out_copies: int = 0
    total_copies: int = 0

    @classmethod
    def from_model(
        cls,
        book,
        *,
        available_copies: int = 0,
        checked_out_copies: int = 0,
        total_copies: int = 0,
    ) -> "BookListRead":
        base = BookRead.from_model(book)
        return cls(
            **base.model_dump(),
            available_copies=available_copies,
            checked_out_copies=checked_out_copies,
            total_copies=total_copies,
        )


class CoverOption(BaseModel):
    url: str
    source: str
    label: str | None = None


class MetadataFieldOption(BaseModel):
    field: str
    value: Any = None
    source: str
    label: str | None = None
    sources: list[str] = Field(default_factory=list)
    is_default: bool = False


class FacetCount(BaseModel):
    name: str
    count: int


class OwnerPersonOption(BaseModel):
    entity_id: str
    name: str
    selected: bool


class OwnerSettingsRead(BaseModel):
    persons: list[OwnerPersonOption]
    has_saved_selection: bool
    selection_source: str
    fallback_members: list[str]


class OwnerSettingsUpdate(BaseModel):
    entity_ids: list[str]


class BookSearchResult(BaseModel):
    source: str
    title: str
    subtitle: str | None = None
    authors: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)
    description: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    cover_url: str | None = None
    series_name: str | None = None
    series_position: str | None = None
    isbn_13: str | None = None
    metadata_source: str | None = None


class LocationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: int | None = None
    code: str = Field(min_length=1, max_length=100)
    notes: str | None = None
    sort_order: int = 0
    active: bool = True


class LocationRead(LocationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int


class LocationDeleteResponse(BaseModel):
    location_id: int
    deleted: bool = True


class CopyCreate(BaseModel):
    isbn: str | None = Field(default=None, max_length=32)
    book: BookCreate
    location_id: int
    owner_name: str = Field(min_length=1, max_length=255)
    inventory_code: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class CopyPatch(BaseModel):
    location_id: int


class CopyDeleteResponse(BaseModel):
    copy_id: int
    book_id: int
    book_deleted: bool


class BulkCopyMove(BaseModel):
    copy_ids: list[int] = Field(min_length=1)
    location_id: int


class BulkCopyDelete(BaseModel):
    copy_ids: list[int] = Field(min_length=1)


class BulkFailure(BaseModel):
    copy_id: int
    detail: str


class BulkCopyResponse(BaseModel):
    succeeded: list[int] = Field(default_factory=list)
    failed: list[BulkFailure] = Field(default_factory=list)
    deleted_book_ids: list[int] = Field(default_factory=list)


class CopyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    book_id: int
    owner_name: str | None
    inventory_code: str | None
    location_id: int
    status: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
    book: BookRead
    location: LocationRead

    @classmethod
    def from_model(cls, copy) -> "CopyRead":
        return cls(
            id=copy.id,
            book_id=copy.book_id,
            owner_name=copy.owner_name,
            inventory_code=copy.inventory_code,
            location_id=copy.location_id,
            status=copy.status,
            notes=copy.notes,
            created_at=copy.created_at,
            updated_at=copy.updated_at,
            book=BookRead.from_model(copy.book),
            location=LocationRead.model_validate(copy.location),
        )


class BookPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    subtitle: str | None = Field(default=None, max_length=500)
    authors: list[str] | None = None
    genres: list[str] | None = None
    series_name: str | None = Field(default=None, max_length=255)
    series_position: str | None = Field(default=None, max_length=50)
    reference_only: bool | None = None
    description: str | None = None
    publisher: str | None = Field(default=None, max_length=255)
    published_date: str | None = Field(default=None, max_length=50)
    cover_url: str | None = Field(default=None, max_length=1000)
    metadata_source: str | None = Field(default=None, max_length=50)

    @field_validator("published_date", mode="before")
    @classmethod
    def _normalize_published_date(cls, value):
        return publication_year(value)

    @field_validator("description", mode="before")
    @classmethod
    def _normalize_description(cls, value):
        return normalize_text(value) if isinstance(value, str) else value


class MetadataLookupRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    authors: list[str] = Field(default_factory=list)


class MetadataLookupResponse(BaseModel):
    source: str | None
    proposed_book: BookBase | None
    warnings: list[str] = Field(default_factory=list)
    cover_candidates: list[CoverOption] = Field(default_factory=list)
    metadata_options: list[MetadataFieldOption] = Field(default_factory=list)


class MetadataRefreshResponse(BaseModel):
    source: str | None
    proposed_book: BookBase | None
    warnings: list[str] = Field(default_factory=list)
    current_book: BookRead
    cover_candidates: list[CoverOption] = Field(default_factory=list)
    metadata_options: list[MetadataFieldOption] = Field(default_factory=list)


class NormalizeGenresResponse(BaseModel):
    updated_books: int
    total_books: int


class ResolveRequest(BaseModel):
    isbn: str = Field(min_length=1, max_length=32)


class ResolveResponse(BaseModel):
    found_existing: bool
    source: str | None
    book: BookRead | BookBase | None
    isbn_13: str | None = None
    kind: str | None = None
    warnings: list[str] = Field(default_factory=list)
    candidates: list[str] = Field(default_factory=list)
    existing_copies: list[CopyRead] = Field(default_factory=list)
    possible_duplicates: list[BookRead] = Field(default_factory=list)
    cover_candidates: list[CoverOption] = Field(default_factory=list)
    metadata_options: list[MetadataFieldOption] = Field(default_factory=list)


class BorrowerIdentity(BaseModel):
    display_name: str = Field(min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)


class BorrowerCreate(BorrowerIdentity):
    notes: str | None = None

    @model_validator(mode="after")
    def _require_contact(self) -> "BorrowerCreate":
        if not self.phone and not self.email:
            raise ValueError("A phone number or email is required for a borrower.")
        return self


class BorrowerRead(BorrowerCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    active: bool
    created_at: datetime
    updated_at: datetime


class BorrowerPatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    active: bool | None = None


class LoanCreate(BaseModel):
    copy_id: int
    borrower: BorrowerIdentity
    due_at: datetime | None = None
    checkout_note: str | None = None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class LoanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    copy_id: int
    borrower_id: int
    checked_out_at: datetime
    due_at: datetime | None
    returned_at: datetime | None
    is_overdue: bool
    checkout_note: str | None
    return_note: str | None
    copy_record: CopyRead = Field(alias="copy")
    borrower: BorrowerRead

    @classmethod
    def from_model(cls, loan) -> "LoanRead":
        is_overdue = (
            loan.returned_at is None
            and loan.due_at is not None
            and _as_utc(loan.due_at) < datetime.now(UTC)
        )
        return cls(
            id=loan.id,
            copy_id=loan.copy_id,
            borrower_id=loan.borrower_id,
            checked_out_at=loan.checked_out_at,
            due_at=loan.due_at,
            returned_at=loan.returned_at,
            is_overdue=is_overdue,
            checkout_note=loan.checkout_note,
            return_note=loan.return_note,
            copy_record=CopyRead.from_model(loan.copy),
            borrower=BorrowerRead.model_validate(loan.borrower),
        )


class LoanReturn(BaseModel):
    return_note: str | None = None


class SummaryRead(BaseModel):
    books: int
    copies: int
    copies_by_status: dict[str, int]
    available_copies: int
    checked_out_copies: int
    locations: int
    active_loans: int
    overdue_loans: int
    generated_at: datetime
