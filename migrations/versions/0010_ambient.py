"""ambient rate schema

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["ambient_rate"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["ambient_rate"].drop(bind=op.get_bind(), checkfirst=True)
