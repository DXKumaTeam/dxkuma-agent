"""导出回放用决策快照（ADR-0011 §7）。

只导经过门控的样本（`proceed`/`silent`）；未过门控的 `proceed`（payload `gate` 为
null）在部署侧不参与级一标定，跳过并计数。`outcome` 按 `round_id` 单独导出，
由回放侧对齐。敏感 chat 可先用 `--chat` 过滤或只保留数值列。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import decision as decision_t

GATE_KINDS = ("proceed", "silent")


async def _fetch(
    db: Database,
    *,
    kinds: Iterable[str],
    since: datetime,
    until: datetime,
    chats: Iterable[str] | None,
) -> list[dict[str, Any]]:
    query = (
        select(decision_t)
        .where(
            decision_t.c.kind.in_(tuple(kinds)),
            decision_t.c.created_at >= since,
            decision_t.c.created_at <= until,
        )
        .order_by(decision_t.c.created_at)
    )
    if chats:
        query = query.where(decision_t.c.chat_id.in_(tuple(chats)))
    async with db.session() as s:
        return [dict(row) for row in (await s.execute(query)).mappings()]


def _line(row: dict[str, Any]) -> str:
    return json.dumps(
        {
            "round_id": row["round_id"],
            "chat_id": row["chat_id"],
            "kind": row["kind"],
            "created_at": row["created_at"].isoformat(),
            "payload": row["payload"],
        },
        ensure_ascii=False,
        default=str,
    )


def _write(
    out_dir: Path, gated: list[dict[str, Any]], outcomes: list[dict[str, Any]]
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "decisions.jsonl").write_text(
        "\n".join(_line(r) for r in gated) + ("\n" if gated else ""),
        encoding="utf-8",
    )
    (out_dir / "outcomes.jsonl").write_text(
        "\n".join(_line(r) for r in outcomes) + ("\n" if outcomes else ""),
        encoding="utf-8",
    )


async def export(
    db: Database,
    *,
    out_dir: Path,
    since: datetime,
    until: datetime,
    chats: Iterable[str] | None = None,
) -> dict[str, int]:
    """写 decisions.jsonl / outcomes.jsonl，返回各计数与跳过的未门控样本数。"""
    gates = await _fetch(db, kinds=GATE_KINDS, since=since, until=until, chats=chats)
    gated = [
        r
        for r in gates
        if r["kind"] == "silent" or r["payload"].get("gate", False) is not None
    ]
    outcomes = await _fetch(
        db, kinds=("outcome",), since=since, until=until, chats=chats
    )
    outcomes = [r for r in outcomes if r["round_id"]]

    await asyncio.to_thread(_write, out_dir, gated, outcomes)
    return {
        "decisions": len(gated),
        "outcomes": len(outcomes),
        "skipped_ungated": len(gates) - len(gated),
        "without_round": sum(1 for r in gated if not r["round_id"]),
    }
