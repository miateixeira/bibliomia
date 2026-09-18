"""initial v1 schema

Revision ID: 20260917_0001
Revises:
Create Date: 2026-09-17
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260917_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("subtitle", sa.String(length=500), nullable=True),
        sa.Column("authors_json", sa.JSON(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("publisher", sa.String(length=255), nullable=True),
        sa.Column("published_date", sa.String(length=50), nullable=True),
        sa.Column("cover_url", sa.String(length=1000), nullable=True),
        sa.Column("metadata_source", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=True),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("code", name="uq_locations_code"),
    )

    op.create_table(
        "book_identifiers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("scheme", sa.String(length=50), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.Column("normalized_value", sa.String(length=255), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("scheme", "normalized_value", name="uq_book_identifiers_scheme_value"),
    )

    op.create_table(
        "copies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("book_id", sa.Integer(), sa.ForeignKey("books.id"), nullable=False),
        sa.Column("owner_name", sa.String(length=255), nullable=True),
        sa.Column("inventory_code", sa.String(length=100), nullable=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="available"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("ix_books_title", "books", ["title"])
    op.create_index("ix_book_identifiers_normalized_value", "book_identifiers", ["normalized_value"])
    op.create_index("ix_copies_book_id", "copies", ["book_id"])
    op.create_index("ix_copies_location_id", "copies", ["location_id"])
    op.create_index(
        "uq_copies_inventory_code_present",
        "copies",
        ["inventory_code"],
        unique=True,
        sqlite_where=sa.text("inventory_code IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_copies_inventory_code_present", table_name="copies")
    op.drop_index("ix_copies_location_id", table_name="copies")
    op.drop_index("ix_copies_book_id", table_name="copies")
    op.drop_index("ix_book_identifiers_normalized_value", table_name="book_identifiers")
    op.drop_index("ix_books_title", table_name="books")
    op.drop_table("copies")
    op.drop_table("book_identifiers")
    op.drop_table("locations")
    op.drop_table("books")
