"""trial period session whitelist

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

from dxkuma_agent.storage.tables import metadata

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["trial_whitelist"].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    metadata.tables["trial_whitelist"].drop(bind=op.get_bind(), checkfirst=True)
