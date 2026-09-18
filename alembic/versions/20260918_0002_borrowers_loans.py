"""borrowers and loans

Revision ID: 20260918_0002
Revises: 20260917_0001
Create Date: 2026-09-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260918_0002"
down_revision: str | None = "20260917_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "borrowers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "loans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("copy_id", sa.Integer(), sa.ForeignKey("copies.id"), nullable=False),
        sa.Column("borrower_id", sa.Integer(), sa.ForeignKey("borrowers.id"), nullable=False),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checkout_note", sa.Text(), nullable=True),
        sa.Column("return_note", sa.Text(), nullable=True),
    )

    op.create_index("ix_borrowers_display_name", "borrowers", ["display_name"])
    op.create_index("ix_loans_copy_id", "loans", ["copy_id"])
    op.create_index("ix_loans_borrower_id", "loans", ["borrower_id"])
    op.create_index("ix_loans_returned_at", "loans", ["returned_at"])
    op.create_index(
        "uq_borrowers_email_present",
        "borrowers",
        ["email"],
        unique=True,
        sqlite_where=sa.text("email IS NOT NULL"),
    )
    op.create_index(
        "uq_borrowers_phone_present",
        "borrowers",
        ["phone"],
        unique=True,
        sqlite_where=sa.text("phone IS NOT NULL"),
    )
    op.create_index(
        "uq_loans_active_per_copy",
        "loans",
        ["copy_id"],
        unique=True,
        sqlite_where=sa.text("returned_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_loans_active_per_copy", table_name="loans")
    op.drop_index("uq_borrowers_phone_present", table_name="borrowers")
    op.drop_index("uq_borrowers_email_present", table_name="borrowers")
    op.drop_index("ix_loans_returned_at", table_name="loans")
    op.drop_index("ix_loans_borrower_id", table_name="loans")
    op.drop_index("ix_loans_copy_id", table_name="loans")
    op.drop_index("ix_borrowers_display_name", table_name="borrowers")
    op.drop_table("loans")
    op.drop_table("borrowers")