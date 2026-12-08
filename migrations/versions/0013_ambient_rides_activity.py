"""ambient rate rides chat_activity

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 新库由 0003 的 metadata 建表时已带此列；老库才需要补。
    op.execute(
        "ALTER TABLE chat_activity ADD COLUMN IF NOT EXISTS "
        "ambient_rate FLOAT NOT NULL DEFAULT 0"
    )
    op.execute(
        """
        INSERT INTO chat_activity (chat_id, last_activity_at, ambient_rate, updated_at)
        SELECT chat_id, COALESCE(last_at, now()), rate, now() FROM ambient_rate
        ON CONFLICT (chat_id) DO UPDATE SET ambient_rate = EXCLUDED.ambient_rate
        """
    )
    op.drop_table("ambient_rate")


def downgrade() -> None:
    op.create_table(
        "ambient_rate",
        sa.Column("chat_id", sa.String(128), primary_key=True),
        sa.Column("rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("last_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.execute(
        """
        INSERT INTO ambient_rate (chat_id, rate, last_at, updated_at)
        SELECT chat_id, ambient_rate, last_activity_at, now() FROM chat_activity
        """
    )
    op.drop_column("chat_activity", "ambient_rate")
