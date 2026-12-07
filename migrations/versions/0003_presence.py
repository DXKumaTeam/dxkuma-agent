"""presence schema

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from dxkuma_agent.storage.tables import metadata

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in inspect(op.get_bind()).get_columns(table)}


def _add(table: str, name: str, col: sa.Column) -> None:
    if name not in _cols(table):
        op.add_column(table, col)


def _drop(table: str, name: str) -> None:
    if name in _cols(table):
        with op.batch_alter_table(table) as batch:
            batch.drop_column(name)


def upgrade() -> None:
    metadata.create_all(bind=op.get_bind())
    _add(
        "affect_fast",
        "last_stimulus_label",
        sa.Column("last_stimulus_label", sa.String(32)),
    )
    _add(
        "affect_fast",
        "last_stimulus_at",
        sa.Column("last_stimulus_at", sa.DateTime(timezone=True)),
    )
    _add(
        "affect_fast",
        "last_outcome_label",
        sa.Column("last_outcome_label", sa.String(32)),
    )
    _add(
        "affect_fast",
        "last_outcome_at",
        sa.Column("last_outcome_at", sa.DateTime(timezone=True)),
    )
    with op.batch_alter_table("affect_slow") as batch:
        names = {
            c["name"]
            for c in inspect(op.get_bind()).get_unique_constraints("affect_slow")
        }
        if "uq_affect_slow_subject" not in names:
            batch.create_unique_constraint(
                "uq_affect_slow_subject", ["subject_kind", "subject_id"]
            )
    with op.batch_alter_table("round") as batch:
        batch.alter_column("trigger", type_=sa.String(32))
    _add("sent", "quote_message_id", sa.Column("quote_message_id", sa.String(128)))
    _add("decision", "trigger_path", sa.Column("trigger_path", sa.String(32)))
    _add("scheduled_job", "chat_id", sa.Column("chat_id", sa.String(128)))
    _add(
        "scheduled_job",
        "attempts",
        sa.Column("attempts", sa.Integer(), server_default="0"),
    )
    _add("scheduled_job", "last_error", sa.Column("last_error", sa.Text()))
    _add(
        "scheduled_job",
        "updated_at",
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    for name in ("silence_budget", "chat_unlock", "chat_activity", "unanswered"):
        metadata.tables[name].create(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    for name in ("unanswered", "chat_activity", "chat_unlock", "silence_budget"):
        metadata.tables[name].drop(bind=op.get_bind(), checkfirst=True)
    for name in ("updated_at", "last_error", "attempts", "chat_id"):
        _drop("scheduled_job", name)
    _drop("sent", "quote_message_id")
    _drop("decision", "trigger_path")
    with op.batch_alter_table("round") as batch:
        batch.alter_column("trigger", type_=sa.String(16))
    with op.batch_alter_table("affect_slow") as batch:
        names = {
            c["name"]
            for c in inspect(op.get_bind()).get_unique_constraints("affect_slow")
        }
        if "uq_affect_slow_subject" in names:
            batch.drop_constraint("uq_affect_slow_subject", type_="unique")
    for name in (
        "last_outcome_at",
        "last_outcome_label",
        "last_stimulus_at",
        "last_stimulus_label",
    ):
        _drop("affect_fast", name)
