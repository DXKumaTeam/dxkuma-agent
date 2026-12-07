"""delegate schema

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["delegate_task"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["delegate_task"].drop(bind=op.get_bind(), checkfirst=True)
