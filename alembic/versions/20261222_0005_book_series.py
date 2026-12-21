"""add series fields to books

Revision ID: 20261222_0005
Revises: 20261221_0004
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261222_0005"
down_revision: str | Sequence[str] | None = "20261221_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("books", sa.Column("series_name", sa.String(length=255), nullable=True))
    op.add_column("books", sa.Column("series_position", sa.String(length=50), nullable=True))
    op.create_index("ix_books_series_name", "books", ["series_name"])


def downgrade() -> None:
    op.drop_index("ix_books_series_name", table_name="books")
    op.drop_column("books", "series_position")
    op.drop_column("books", "series_name")
