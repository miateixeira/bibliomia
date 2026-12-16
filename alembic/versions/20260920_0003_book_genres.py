"""add genres to books

Revision ID: 20260920_0003
Revises: 20260918_0002
Create Date: 2026-09-20 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20260920_0003"
down_revision: str | Sequence[str] | None = "20260918_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("books", sa.Column("genres_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("books", "genres_json")
