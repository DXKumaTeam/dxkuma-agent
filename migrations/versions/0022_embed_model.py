"""embedding model tracking for rolling re-embed

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE event ADD COLUMN IF NOT EXISTS embed_model "
        "VARCHAR(128) NOT NULL DEFAULT ''"
    )
    op.execute(
        "ALTER TABLE archive ADD COLUMN IF NOT EXISTS embed_model "
        "VARCHAR(128) NOT NULL DEFAULT ''"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_event_embed_model ON event (embed_model)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_archive_embed_model ON archive (embed_model)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_archive_embed_model")
    op.execute("DROP INDEX IF EXISTS ix_event_embed_model")
    op.execute("ALTER TABLE archive DROP COLUMN IF EXISTS embed_model")
    op.execute("ALTER TABLE event DROP COLUMN IF EXISTS embed_model")
