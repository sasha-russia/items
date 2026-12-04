"""Схема инвентаризации.

Revision ID: 001
Revises:
Create Date: 2026-12-04
"""

from alembic import op

from app.db import Base
from app import models  # noqa: F401

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
