"""guardian list

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["guardian"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["guardian"].drop(bind=op.get_bind(), checkfirst=True)
