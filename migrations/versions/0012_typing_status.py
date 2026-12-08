"""typing status schema

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["typing_status"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["typing_status"].drop(bind=op.get_bind(), checkfirst=True)
