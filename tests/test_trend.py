"""真实语料检索趋势：抽样、度量、日志。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.trend import (
    TrendQuery,
    append_log,
    load_queries,
    measure,
    sample_queries,
)
from dxkuma_agent.memory.vectors import VectorHit
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.tables import event as event_t


def _id(n: int) -> str:
    return f"{n:032x}"


def _event(n: int, *, quotes: list[str], archived: bool = False) -> dict:
    now = datetime.now(UTC)
    return {
        "id": _id(n),
        "chat_id": "qq:group:1",
        "participants": ["u1"],
        "description": f"desc {n}",
        "quotes": quotes,
        "source_ctx": "qq:group:1",
        "occurred_at": now,
        "archived": archived,
        "created_at": now,
        "embedded": True,
        "embed_model": "",
        "importance": 5,
        "sensitivity": "normal",
    }


class FakeVectors:
    def __init__(self, by_vector: dict[float, dict[str, float]]) -> None:
        self._by_vector = by_vector

    async def search(self, collection: str, vector: list[float], *, limit: int = 10):
        scores = self._by_vector.get(vector[0], {})
        return [
            VectorHit(id_, score, {"id": id_})
            for id_, score in sorted(scores.items(), key=lambda x: -x[1])[:limit]
        ]

    async def upsert(self, *args, **kwargs) -> None: ...

    async def delete(self, *args, **kwargs) -> None: ...

    async def ensure_collections(self) -> None: ...


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        text = texts[0]
        if text == "boom":
            raise RuntimeError("embed down")
        return [[1.0 if text == "猫" else 0.0]]


async def test_sample_queries_prefers_quotes_and_skips_archived(db) -> None:
    now = datetime.now(UTC)
    async with db.session() as s:
        await s.execute(
            event_t.insert(),
            [
                _event(1, quotes=["喜欢猫"]),
                _event(2, quotes=[]),
                _event(3, quotes=["旧"], archived=True),
                _event(4, quotes=[], archived=False) | {"description": ""},
            ],
        )
    queries = await sample_queries(db, limit=10, now=now + timedelta(seconds=1))
    by_source = {q.source_event: q for q in queries}
    assert by_source[_id(1)].query == "喜欢猫"
    assert by_source[_id(2)].query == "desc 2"
    assert _id(3) not in by_source
    assert _id(4) not in by_source
    assert by_source[_id(1)].expected == (_id(1),)


async def test_measure_reports_proxies_and_errors(db) -> None:
    async with db.session() as s:
        await s.execute(
            event_t.insert(), [_event(1, quotes=["猫"]), _event(2, quotes=["狗"])]
        )
    memory = SqlMemory(db, FakeVectors({1.0: {_id(1): 0.9}}))
    queries = [
        TrendQuery("猫", "qq:group:1", "u1", expected=(_id(1),), source_event=_id(1)),
        TrendQuery("狗", "qq:group:1", "u1", expected=(_id(2),), source_event=_id(2)),
        TrendQuery("boom", "qq:group:1", "u1"),
    ]
    result = await measure(
        memory, FakeEmbedder(), queries, weights=RecallWeights(), top_k=5, pool=10
    )
    summary = result.summary(weights=RecallWeights(), top_k=5, pool=10)
    assert summary["n"] == 3 and summary["errors"] == 1
    assert summary["empty_rate"] == 0.5
    assert summary["self_hit_rate"] == 0.5
    assert summary["mean_surfaced"] == 0.5
    assert summary["labelled"] == {"n": 2, "recall": 0.5, "mrr": 0.5}
    assert summary["latency_ms"]["p50"] is not None
    assert len(result.details()) == 3


def test_load_queries_and_append_log(tmp_path: Path) -> None:
    path = tmp_path / "q.jsonl"
    path.write_text(
        json.dumps(
            {"query": "猫", "chat": "qq:group:1", "actor": "u1", "expected": ["e"]}
        )
        + "\n\n",
        encoding="utf-8",
    )
    queries = load_queries(path)
    assert queries == [TrendQuery("猫", "qq:group:1", "u1", ("e",))]
    log = tmp_path / "sub" / "log.jsonl"
    append_log(log, {"n": 1})
    append_log(log, {"n": 2})
    assert [json.loads(x) for x in log.read_text("utf-8").splitlines()] == [
        {"n": 1},
        {"n": 2},
    ]
