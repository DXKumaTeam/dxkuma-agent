"""sent self-control columns

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE sent ADD COLUMN IF NOT EXISTS recalled "
        "BOOLEAN NOT NULL DEFAULT FALSE"
    )
    op.execute(
        "ALTER TABLE sent ADD COLUMN IF NOT EXISTS edit_count "
        "INTEGER NOT NULL DEFAULT 0"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE sent DROP COLUMN IF EXISTS edit_count")
    op.execute("ALTER TABLE sent DROP COLUMN IF EXISTS recalled")
