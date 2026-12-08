"""slow interrupt budget pool

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE silence_budget ADD COLUMN IF NOT EXISTS interrupt_tokens FLOAT"
    )
    op.execute(
        "ALTER TABLE silence_budget ADD COLUMN IF NOT EXISTS "
        "interrupt_updated_at TIMESTAMPTZ"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE silence_budget DROP COLUMN IF EXISTS interrupt_updated_at")
    op.execute("ALTER TABLE silence_budget DROP COLUMN IF EXISTS interrupt_tokens")
