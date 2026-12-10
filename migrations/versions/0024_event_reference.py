"""event_id 旁挂引用（ADR-0016 event_id 半消解）

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE event ADD COLUMN IF NOT EXISTS event_id VARCHAR(32)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_event_event_id ON event (event_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_event_event_id")
    op.execute("ALTER TABLE event DROP COLUMN IF EXISTS event_id")
