"""delegate/callback retry columns

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE callback ADD COLUMN IF NOT EXISTS "
        "attempts INTEGER NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE delegate_task ADD COLUMN IF NOT EXISTS "
        "preemptible BOOLEAN NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE delegate_task DROP COLUMN IF EXISTS preemptible")
    op.execute("ALTER TABLE callback DROP COLUMN IF EXISTS attempts")
