"""drive schema

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for name in ("recall_state", "proactive_attempt"):
        metadata.tables[name].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    for name in ("proactive_attempt", "recall_state"):
        metadata.tables[name].drop(bind=op.get_bind(), checkfirst=True)
