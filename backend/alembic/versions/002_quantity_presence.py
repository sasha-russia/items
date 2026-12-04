"""Количество по учёту и явка комиссии «не отмечена» по умолчанию.

Revision ID: 002
Revises: 001
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def _has_column(table: str, column: str) -> bool:
    return column in {item["name"] for item in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # 001 создаёт схему из актуальных моделей, поэтому на свежей базе колонка уже есть.
    if not _has_column("assets", "quantity"):
        op.add_column("assets", sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"))
    op.alter_column("campaign_members", "present", server_default=sa.false())


def downgrade() -> None:
    op.alter_column("campaign_members", "present", server_default=sa.true())
    op.drop_column("assets", "quantity")
