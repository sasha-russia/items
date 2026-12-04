"""Дата и время постановки на учёт (первой печати наклейки).

Revision ID: 003
Revises: 002
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("assets")}
    if "labeled_at" not in columns:
        op.add_column("assets", sa.Column("labeled_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("assets", "labeled_at")
