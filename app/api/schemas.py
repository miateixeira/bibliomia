from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BookBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    subtitle: str | None = Field(default=None, max_length=500)
    authors: list[str] = Field(default_factory=list)
    description: str | None = None
    publisher: str | None = Field(default=None, max_length=255)
    published_date: str | None = Field(default=None, max_length=50)
    cover_url: str | None = Field(default=None, max_length=1000)
    metadata_source: str | None = Field(default=None, max_length=50)


class BookCreate(BookBase):
    pass


class BookRead(BookBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, book) -> "BookRead":
        return cls(
            id=book.id,
            title=book.title,
            subtitle=book.subtitle,
            authors=book.authors_json or [],
            description=book.description,
            publisher=book.publisher,
            published_date=book.published_date,
            cover_url=book.cover_url,
            metadata_source=book.metadata_source,
            created_at=book.created_at,
            updated_at=book.updated_at,
        )


class IdentifierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scheme: str
    value: str
    normalized_value: str
    is_primary: bool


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


class CopyCreate(BaseModel):
    isbn: str = Field(min_length=1, max_length=32)
    book: BookCreate
    location_id: int
    owner_name: str | None = Field(default=None, max_length=255)
    inventory_code: str | None = Field(default=None, max_length=100)
    notes: str | None = None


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
