"""silence budget default pool starts from NULL (capacity)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE silence_budget ALTER COLUMN tokens DROP NOT NULL")


def downgrade() -> None:
    op.execute("UPDATE silence_budget SET tokens = 0 WHERE tokens IS NULL")
    op.execute("ALTER TABLE silence_budget ALTER COLUMN tokens SET NOT NULL")
