"""cost cache token columns

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE cost ADD COLUMN IF NOT EXISTS input_tokens "
        "INTEGER NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE cost ADD COLUMN IF NOT EXISTS cache_read_tokens "
        "INTEGER NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE cost ADD COLUMN IF NOT EXISTS cache_creation_tokens "
        "INTEGER NOT NULL DEFAULT 0"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE cost DROP COLUMN IF EXISTS cache_creation_tokens")
    op.execute("ALTER TABLE cost DROP COLUMN IF EXISTS cache_read_tokens")
    op.execute("ALTER TABLE cost DROP COLUMN IF EXISTS input_tokens")
