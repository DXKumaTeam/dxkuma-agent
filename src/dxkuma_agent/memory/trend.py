"""真实语料检索趋势（ADR-0009）：对现网记忆跑查询集，按次追加指标。

没有人工标注时用代理指标：自命中率（源事件能否被自己的引文召回）、空结果率、
存活条数；`queries.jsonl` 带 `expected` 时另算 recall@k / MRR。记录只存
id/数值，不存记忆原文。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select

from dxkuma_agent.domain import ChatKey
from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.eval import recall_at, reciprocal_rank
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.tables import event as event_t


@dataclass(frozen=True, slots=True)
class TrendQuery:
    query: str
    chat: str
    actor: str
    expected: tuple[str, ...] = ()
    source_event: str | None = None


@dataclass(frozen=True, slots=True)
class QueryResult:
    results: tuple[str, ...]
    latency_ms: float
    error: str | None = None


@dataclass(slots=True)
class Measurement:
    at: datetime
    records: list[TrendQuery] = field(default_factory=list)
    results: list[QueryResult] = field(default_factory=list)

    def summary(
        self, *, weights: RecallWeights, top_k: int, pool: int
    ) -> dict[str, Any]:
        ok = [
            (q, r)
            for q, r in zip(self.records, self.results, strict=True)
            if not r.error
        ]
        labelled = [(q, r) for q, r in ok if q.expected]
        latencies = sorted(r.latency_ms for _, r in ok)
        return {
            "at": self.at.isoformat(),
            "n": len(self.records),
            "errors": len(self.records) - len(ok),
            "empty_rate": (sum(1 for _, r in ok if not r.results) / len(ok))
            if ok
            else None,
            "self_hit_rate": (
                sum(1 for q, r in ok if q.source_event and q.source_event in r.results)
                / sum(1 for q, _ in ok if q.source_event)
                if any(q.source_event for q, _ in ok)
                else None
            ),
            "mean_surfaced": (sum(len(r.results) for _, r in ok) / len(ok))
            if ok
            else None,
            "labelled": {
                "n": len(labelled),
                "recall": (
                    sum(
                        recall_at(list(r.results), q.expected, top_k)
                        for q, r in labelled
                    )
                    / len(labelled)
                    if labelled
                    else None
                ),
                "mrr": (
                    sum(
                        reciprocal_rank(list(r.results), q.expected)
                        for q, r in labelled
                    )
                    / len(labelled)
                    if labelled
                    else None
                ),
            },
            "latency_ms": {
                "p50": _pct(latencies, 0.5),
                "p95": _pct(latencies, 0.95),
            },
            "weights": {
                "recency": weights.recency,
                "importance": weights.importance,
                "relevance": weights.relevance,
                "mood": weights.mood,
                "half_life_seconds": weights.half_life_seconds,
            },
            "top_k": top_k,
            "pool": pool,
        }

    def details(self) -> list[dict[str, Any]]:
        return [
            {
                "at": self.at.isoformat(),
                "chat": q.chat,
                "source_event": q.source_event,
                "expected": list(q.expected),
                "results": list(r.results),
                "latency_ms": round(r.latency_ms, 2),
                "error": r.error,
            }
            for q, r in zip(self.records, self.results, strict=True)
        ]


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    return round(values[min(len(values) - 1, int(q * len(values)))], 2)


def load_queries(path: Path) -> list[TrendQuery]:
    rows = path.read_text(encoding="utf-8").splitlines()
    return [
        TrendQuery(
            query=str(x["query"]),
            chat=str(x["chat"]),
            actor=str(x["actor"]),
            expected=tuple(str(i) for i in x.get("expected", ())),
            source_event=str(x["source_event"]) if x.get("source_event") else None,
        )
        for line in rows
        if line.strip()
        for x in [json.loads(line)]
        if x.get("query")
    ]


async def sample_queries(
    db: Database, *, limit: int, days: float = 14.0, now: datetime | None = None
) -> list[TrendQuery]:
    """从近期事件抽样：引文优先，回退描述；源事件即自命中标签。"""
    now = now or datetime.now(UTC)
    async with db.session() as s:
        rows = (
            (
                await s.execute(
                    select(event_t)
                    .where(event_t.c.occurred_at >= now - timedelta(days=days))
                    .where(event_t.c.archived.is_(False))
                    .order_by(event_t.c.occurred_at.desc())
                    .limit(limit)
                )
            )
            .mappings()
            .all()
        )
    out: list[TrendQuery] = []
    for row in rows:
        quotes = row["quotes"] or []
        text = str(quotes[0]).strip() if quotes else ""
        if not text:
            text = str(row["description"]).strip()[:120]
        if not text:
            continue
        out.append(
            TrendQuery(
                query=text,
                chat=str(row["chat_id"]),
                actor=str((row["participants"] or ["unknown"])[0]),
                expected=(str(row["id"]),),
                source_event=str(row["id"]),
            )
        )
    return out


async def measure(
    memory: SqlMemory,
    embedder: Embedder,
    queries: list[TrendQuery],
    *,
    weights: RecallWeights,
    top_k: int,
    pool: int,
    now: datetime | None = None,
) -> Measurement:
    at = now or datetime.now(UTC)
    out = Measurement(at=at, records=queries)
    for q in queries:
        started = time.perf_counter()
        results: tuple[str, ...] = ()
        error: str | None = None
        try:
            vector = (await embedder.embed([q.query]))[0]
            hits = await memory.recall(
                ChatKey.parse(q.chat),
                q.actor,
                vector,
                limit=top_k,
                pool=pool,
                weights=weights,
                now=at,
            )
            results = tuple(h.id for h in hits)
        except Exception as exc:
            error = type(exc).__name__
        out.results.append(
            QueryResult(results, (time.perf_counter() - started) * 1000, error)
        )
    return out


def append_log(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
