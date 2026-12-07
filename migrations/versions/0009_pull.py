"""cross-platform pull consent

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["pull_consent"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["pull_consent"].drop(bind=op.get_bind(), checkfirst=True)
