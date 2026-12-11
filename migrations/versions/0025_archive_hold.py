"""会话回收保护版本（迁入历史用；活跃即换版本解锁）

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE archive ADD COLUMN IF NOT EXISTS hold_version VARCHAR(32)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_archive_hold ON archive (chat_id, hold_version)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS archive_hold (
            chat_id VARCHAR(128) PRIMARY KEY,
            version VARCHAR(32) NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS archive_hold")
    op.execute("DROP INDEX IF EXISTS ix_archive_hold")
    op.execute("ALTER TABLE archive DROP COLUMN IF EXISTS hold_version")
