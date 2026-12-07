"""reflection loop schema

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from dxkuma_agent.storage.tables import metadata

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    metadata.tables["reflection_state"].create(bind=op.get_bind(), checkfirst=True)
    cols = {c["name"] for c in inspect(op.get_bind()).get_columns("proactive_attempt")}
    if "reflected" not in cols:
        op.add_column(
            "proactive_attempt",
            sa.Column("reflected", sa.Boolean(), server_default=sa.false()),
        )


def downgrade() -> None:
    cols = {c["name"] for c in inspect(op.get_bind()).get_columns("proactive_attempt")}
    if "reflected" in cols:
        with op.batch_alter_table("proactive_attempt") as batch:
            batch.drop_column("reflected")
    metadata.tables["reflection_state"].drop(bind=op.get_bind(), checkfirst=True)
