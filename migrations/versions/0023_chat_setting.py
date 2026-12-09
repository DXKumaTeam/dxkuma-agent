"""per-chat 运行时覆盖

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS chat_setting ("
        "chat_id VARCHAR(128) NOT NULL, "
        "key VARCHAR(32) NOT NULL, "
        "value TEXT NOT NULL DEFAULT '', "
        "updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
        "PRIMARY KEY (chat_id, key))"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_setting")
