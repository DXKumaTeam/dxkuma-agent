"""slow interrupt schema

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["slow_interrupt"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["slow_interrupt"].drop(bind=op.get_bind(), checkfirst=True)
