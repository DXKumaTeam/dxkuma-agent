"""proactivity offset schema

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["proactivity_offset"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["proactivity_offset"].drop(bind=op.get_bind(), checkfirst=True)
