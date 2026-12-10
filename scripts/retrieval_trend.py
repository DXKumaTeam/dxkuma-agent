"""对现网记忆跑趋势查询并追加 JSONL（ADR-0009）。"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from dxkuma_agent.config import SETTINGS
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.trend import append_log, load_queries, measure, sample_queries
from dxkuma_agent.memory.vectors import QdrantStore
from dxkuma_agent.runner.side_llm import AnyLlmEmbedder
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory


async def _run(args: argparse.Namespace) -> dict:
    db = Database(args.dsn or SETTINGS.pg_dsn)
    vectors = QdrantStore(
        SETTINGS.qdrant_url,
        episodic=SETTINGS.episodic_collection,
        checkpoint=SETTINGS.checkpoint_collection,
        dim=SETTINGS.embedding_dim,
    )
    embedder = AnyLlmEmbedder(
        provider=SETTINGS.embedding_provider,
        model=SETTINGS.embedding_model,
        api_base=SETTINGS.embedding_url,
        api_key=SETTINGS.embedding_api_key,
    )
    memory = SqlMemory(
        db,
        vectors,
        episodic=SETTINGS.episodic_collection,
        checkpoint=SETTINGS.checkpoint_collection,
    )
    try:
        if args.queries:
            queries = load_queries(args.queries)
        else:
            queries = await sample_queries(db, limit=args.sample, days=args.days)
        weights = RecallWeights(
            recency=SETTINGS.recall_weight_recency,
            importance=SETTINGS.recall_weight_importance,
            relevance=SETTINGS.recall_weight_relevance,
            mood=SETTINGS.recall_weight_mood,
            mood_negative_scale=SETTINGS.recall_mood_negative_scale,
            half_life_seconds=SETTINGS.recall_half_life_seconds,
        )
        result = await measure(
            memory,
            embedder,
            queries,
            weights=weights,
            top_k=args.top_k,
            pool=SETTINGS.recall_candidate_pool,
        )
        summary = result.summary(
            weights=weights, top_k=args.top_k, pool=SETTINGS.recall_candidate_pool
        )
        append_log(args.log, summary)
        if args.details:
            for row in result.details():
                append_log(args.details, row)
        return summary
    finally:
        await db.dispose()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", type=Path, help="查询集 JSONL；缺省从近期事件抽样")
    ap.add_argument("--sample", type=int, default=50)
    ap.add_argument("--days", type=float, default=14.0)
    ap.add_argument("--top-k", type=int, default=SETTINGS.recall_top_k)
    ap.add_argument("--log", type=Path, default=Path("data/retrieval-trend.jsonl"))
    ap.add_argument("--details", type=Path)
    ap.add_argument("--dsn", default="")
    args = ap.parse_args(argv)
    if not SETTINGS.embedding_url:
        print(json.dumps({"error": "DXKUMA_EMBEDDING_URL 未配置"}, ensure_ascii=False))
        return 1
    summary = asyncio.run(_run(args))
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["n"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
