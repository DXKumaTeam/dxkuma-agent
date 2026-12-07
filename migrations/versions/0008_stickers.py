"""sticker schema

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for name in ("sticker_learning", "learned_sticker"):
        metadata.tables[name].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    for name in ("learned_sticker", "sticker_learning"):
        metadata.tables[name].drop(bind=op.get_bind(), checkfirst=True)
