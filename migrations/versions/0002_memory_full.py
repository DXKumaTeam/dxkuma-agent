"""memory full schema

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-07

0001 用活 metadata.create_all；本迁移对已有库补列/回填/换约束，
对新库（0001 已建全）逐项跳过。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

from dxkuma_agent.storage.tables import metadata

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _inspector():
    return inspect(op.get_bind())


def _columns(table: str) -> set[str]:
    return {c["name"] for c in _inspector().get_columns(table)}


def _add(table: str, name: str, column: sa.Column) -> None:
    if name not in _columns(table):
        op.add_column(table, column)


def _drop(table: str, name: str) -> None:
    if name in _columns(table):
        with op.batch_alter_table(table) as batch:
            batch.drop_column(name)


def _drop_constraint(table: str, name: str) -> None:
    names = {c["name"] for c in _inspector().get_unique_constraints(table)}
    if name in names:
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")


def _add_constraint(table: str, name: str, cols: list[str]) -> None:
    names = {c["name"] for c in _inspector().get_unique_constraints(table)}
    if name not in names:
        with op.batch_alter_table(table) as batch:
            batch.create_unique_constraint(name, cols)


def upgrade() -> None:
    metadata.create_all(bind=op.get_bind())

    _add("event", "sensitive_category", sa.Column("sensitive_category", sa.String(32)))
    _add("event", "source_ctx", sa.Column("source_ctx", sa.String(128)))
    _add("event", "round_id", sa.Column("round_id", sa.String(32)))
    _add("event", "embedded", sa.Column("embedded", sa.Boolean()))
    if "source_ctx" in _columns("event"):
        op.execute("UPDATE event SET source_ctx = chat_id WHERE source_ctx IS NULL")
    op.execute("UPDATE event SET embedded = false WHERE embedded IS NULL")
    _add("event", "sensitive_category", sa.Column("sensitive_category", sa.String(32)))

    _add("fact", "scope", sa.Column("scope", sa.String(16), server_default="user"))
    _add("fact", "scope_id", sa.Column("scope_id", sa.String(128)))
    _add(
        "fact", "status", sa.Column("status", sa.String(16), server_default="tentative")
    )
    _add("fact", "source", sa.Column("source", sa.String(32)))
    _add("fact", "sensitive_category", sa.Column("sensitive_category", sa.String(32)))
    _add("fact", "source_ctx", sa.Column("source_ctx", sa.String(128)))
    _add("fact", "round_id", sa.Column("round_id", sa.String(32)))
    _add("fact", "promotion_count", sa.Column("promotion_count", sa.Integer()))
    _add("fact", "promotion_last_date", sa.Column("promotion_last_date", sa.Date()))
    if "user_id" in _columns("fact") and "source_chat_id" in _columns("fact"):
        op.execute(
            "UPDATE fact SET scope='user', scope_id=user_id, "
            "source_ctx=coalesce(source_ctx, source_chat_id) "
            "WHERE scope_id IS NULL"
        )
    _drop_constraint("fact", "uq_fact_user_key")
    _add_constraint("fact", "uq_fact_scope_key", ["scope", "scope_id", "key", "status"])

    _add("relation", "label", sa.Column("label", sa.String(64), server_default=""))
    _add("relation", "sensitivity", sa.Column("sensitivity", sa.String(16)))
    _add(
        "relation", "sensitive_category", sa.Column("sensitive_category", sa.String(32))
    )
    _add("relation", "source_ctx", sa.Column("source_ctx", sa.String(128)))
    _add("relation", "round_id", sa.Column("round_id", sa.String(32)))
    op.execute("UPDATE relation SET sensitivity='normal' WHERE sensitivity IS NULL")
    _drop_constraint("relation", "uq_relation_pair")
    _add_constraint("relation", "uq_relation_pair_label", ["user_a", "user_b", "label"])

    _add("alias", "scope", sa.Column("scope", sa.String(16), server_default="chat"))
    _add("alias", "scope_id", sa.Column("scope_id", sa.String(128)))
    _add("alias", "round_id", sa.Column("round_id", sa.String(32)))
    if "chat_id" in _columns("alias"):
        op.execute(
            "UPDATE alias SET scope='chat', scope_id=chat_id WHERE scope_id IS NULL"
        )
    _drop_constraint("alias", "uq_alias_chat_alias")
    _add_constraint("alias", "uq_alias_scope_alias", ["scope", "scope_id", "alias"])

    _add(
        "knowledge",
        "canonical_meaning",
        sa.Column("canonical_meaning", sa.Text()),
    )
    _add(
        "knowledge",
        "sensitive_category",
        sa.Column("sensitive_category", sa.String(32)),
    )
    _add("knowledge", "source_ctx", sa.Column("source_ctx", sa.String(128)))
    _add("knowledge", "round_id", sa.Column("round_id", sa.String(32)))
    _add("knowledge", "date", sa.Column("date", sa.Date()))
    if "content" in _columns("knowledge"):
        op.execute(
            "UPDATE knowledge SET canonical_meaning=content, "
            "source_ctx=coalesce(source_ctx, chat_id) WHERE canonical_meaning IS NULL"
        )
    _drop("knowledge", "content")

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

    _add("audit", "chat_id", sa.Column("chat_id", sa.String(128)))

    # 旧行 source_ctx 兜底
    if "source_ctx" not in _columns("event"):
        pass


def downgrade() -> None:
    _drop("affect_fast", "last_stimulus_at")
    _drop("affect_fast", "last_stimulus_label")
    _drop("audit", "chat_id")

    _add("knowledge", "content", sa.Column("content", sa.Text()))
    if "canonical_meaning" in _columns("knowledge"):
        op.execute(
            "UPDATE knowledge SET content=canonical_meaning WHERE content IS NULL"
        )
    _drop("knowledge", "date")
    _drop("knowledge", "round_id")
    _drop("knowledge", "source_ctx")
    _drop("knowledge", "sensitive_category")
    _drop("knowledge", "canonical_meaning")

    _drop_constraint("alias", "uq_alias_scope_alias")
    op.execute(
        "DELETE FROM alias WHERE id NOT IN "
        "(SELECT MIN(id) FROM alias GROUP BY chat_id, alias)"
    )
    _add_constraint("alias", "uq_alias_chat_alias", ["chat_id", "alias"])
    _drop("alias", "round_id")
    _drop("alias", "scope_id")
    _drop("alias", "scope")

    _drop_constraint("relation", "uq_relation_pair_label")
    _add_constraint("relation", "uq_relation_pair", ["user_a", "user_b"])
    _drop("relation", "round_id")
    _drop("relation", "source_ctx")
    _drop("relation", "sensitive_category")
    _drop("relation", "sensitivity")
    _drop("relation", "label")

    _drop_constraint("fact", "uq_fact_scope_key")
    _add_constraint("fact", "uq_fact_user_key", ["user_id", "key"])
    _drop("fact", "promotion_last_date")
    _drop("fact", "promotion_count")
    _drop("fact", "round_id")
    _drop("fact", "source_ctx")
    _drop("fact", "sensitive_category")
    _drop("fact", "source")
    _drop("fact", "status")
    _drop("fact", "scope_id")
    _drop("fact", "scope")

    _drop("event", "sensitive_category")
    _drop("event", "embedded")
    _drop("event", "round_id")
    _drop("event", "source_ctx")

    for name in (
        "archive_failure",
        "archive",
        "action",
        "relationship_axes",
        "event_participants",
    ):
        metadata.tables[name].drop(bind=op.get_bind(), checkfirst=True)
