"""决策快照导出回放 JSONL。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dxkuma_agent.gating.export import export
from dxkuma_agent.storage.decision import SqlDecisions
from dxkuma_agent.storage.engine import Database


def _now() -> datetime:
    return datetime.now(UTC)


async def _seed(db: Database, kind: str, **kwargs) -> str:
    return await SqlDecisions(db).write("chat1", kind=kind, **kwargs)


async def test_export_skips_ungated_and_null_round_outcomes(db, tmp_path: Path) -> None:
    gate = {"trigger_kind": "ambient", "familiarity": 0.5, "score": 0.2}
    await _seed(db, "proceed", round_id="r1", payload=gate)
    await _seed(db, "proceed", payload={"gate": None, "affect": {}})
    await _seed(db, "silent", payload={"verdict": "silent"})
    await _seed(db, "outcome", round_id="r1", payload={"sends": 1, "addressed": ["a"]})
    await _seed(db, "outcome", payload={"sends": 0})
    counts = await export(
        db, out_dir=tmp_path, since=_now() - timedelta(days=1), until=_now()
    )
    assert counts == {
        "decisions": 2,
        "outcomes": 1,
        "skipped_ungated": 1,
        "without_round": 1,
    }
    decisions = [
        json.loads(x)
        for x in (tmp_path / "decisions.jsonl").read_text("utf-8").splitlines()
    ]
    assert sorted(r["kind"] for r in decisions) == ["proceed", "silent"]
    assert [r["round_id"] for r in decisions if r["kind"] == "proceed"] == ["r1"]


async def test_export_filters_chat_and_window(db, tmp_path: Path) -> None:
    await _seed(db, "silent", payload={})
    await SqlDecisions(db).write("chat2", kind="silent", payload={})
    counts = await export(
        db,
        out_dir=tmp_path,
        since=_now() - timedelta(days=1),
        until=_now(),
        chats=["chat2"],
    )
    assert counts["decisions"] == 1
    row = json.loads((tmp_path / "decisions.jsonl").read_text("utf-8"))
    assert row["chat_id"] == "chat2"
    future = await export(
        db,
        out_dir=tmp_path,
        since=_now() + timedelta(days=1),
        until=_now() + timedelta(days=2),
    )
    assert future["decisions"] == 0
    assert (tmp_path / "decisions.jsonl").read_text("utf-8") == ""


async def test_merge_payload_attaches_round(db) -> None:
    store = SqlDecisions(db)
    decision_id = await store.write("chat1", kind="proceed", payload={"score": 0.1})
    await store.merge_payload(decision_id, {"intents": []}, round_id="r9")
    row = await store.latest("chat1")
    assert row is not None and row["round_id"] == "r9"
    assert row["payload"] == {"score": 0.1, "intents": []}


def test_cli_exports_sqlite(tmp_path: Path) -> None:
    import asyncio

    from scripts.export_calibration import main

    dsn_file = tmp_path / "db.sqlite3"
    dsn = f"sqlite+aiosqlite:///{dsn_file}"

    async def seed() -> None:
        db = Database(dsn)
        await db.create_all()
        await SqlDecisions(db).write(
            "chat1", kind="proceed", round_id="r1", payload={"score": 0.4}
        )
        await db.dispose()

    asyncio.run(seed())
    out = tmp_path / "out"
    assert main([str(out), "--dsn", dsn]) == 0
    assert len((out / "decisions.jsonl").read_text("utf-8").splitlines()) == 1
