from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Used in partial unique indexes below.
_BORROWER_EMAIL_PRESENT = "uq_borrowers_email_present"
_BORROWER_PHONE_PRESENT = "uq_borrowers_phone_present"
_LOANS_ACTIVE_PER_COPY = "uq_loans_active_per_copy"


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    subtitle: Mapped[str | None] = mapped_column(String(500))
    authors_json: Mapped[list[str] | None] = mapped_column(JSON)
    description: Mapped[str | None] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(String(255))
    published_date: Mapped[str | None] = mapped_column(String(50))
    cover_url: Mapped[str | None] = mapped_column(String(1000))
    genres_json: Mapped[list[str] | None] = mapped_column(JSON)
    series_name: Mapped[str | None] = mapped_column(String(255), index=True)
    series_position: Mapped[str | None] = mapped_column(String(50))
    reference_only: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    metadata_source: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    identifiers: Mapped[list["BookIdentifier"]] = relationship(
        back_populates="book", cascade="all, delete-orphan"
    )
    copies: Mapped[list["Copy"]] = relationship(back_populates="book")


class BookIdentifier(Base):
    __tablename__ = "book_identifiers"
    __table_args__ = (
        UniqueConstraint("scheme", "normalized_value", name="uq_book_identifiers_scheme_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), nullable=False)
    scheme: Mapped[str] = mapped_column(String(50), nullable=False)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)

    book: Mapped[Book] = relationship(back_populates="identifiers")


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (UniqueConstraint("code", name="uq_locations_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    code: Mapped[str] = mapped_column(String(100), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    parent: Mapped["Location | None"] = relationship(remote_side=[id])
    copies: Mapped[list["Copy"]] = relationship(back_populates="location")


class Copy(Base):
    __tablename__ = "copies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), nullable=False, index=True)
    owner_name: Mapped[str | None] = mapped_column(String(255))
    inventory_code: Mapped[str | None] = mapped_column(String(100))
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="available", server_default="available")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    book: Mapped[Book] = relationship(back_populates="copies")
    location: Mapped[Location] = relationship(back_populates="copies")
    loans: Mapped[list["Loan"]] = relationship(back_populates="copy")


class Borrower(Base):
    __tablename__ = "borrowers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    loans: Mapped[list["Loan"]] = relationship(back_populates="borrower")


class Loan(Base):
    __tablename__ = "loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    copy_id: Mapped[int] = mapped_column(ForeignKey("copies.id"), nullable=False, index=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("borrowers.id"), nullable=False, index=True)
    checked_out_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    checkout_note: Mapped[str | None] = mapped_column(Text)
    return_note: Mapped[str | None] = mapped_column(Text)

    copy: Mapped[Copy] = relationship(back_populates="loans")
    borrower: Mapped[Borrower] = relationship(back_populates="loans")


Index(
    "uq_copies_inventory_code_present",
    Copy.inventory_code,
    unique=True,
    sqlite_where=Copy.inventory_code.is_not(None),
)

Index(
    _BORROWER_EMAIL_PRESENT,
    Borrower.email,
    unique=True,
    sqlite_where=Borrower.email.is_not(None),
)

Index(
    _BORROWER_PHONE_PRESENT,
    Borrower.phone,
    unique=True,
    sqlite_where=Borrower.phone.is_not(None),
)

Index(
    _LOANS_ACTIVE_PER_COPY,
    Loan.copy_id,
    unique=True,
    sqlite_where=Loan.returned_at.is_(None),
)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
