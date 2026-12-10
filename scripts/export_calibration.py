"""从决策快照导出回放 JSONL（ADR-0011 §7）。"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dxkuma_agent.config import SETTINGS
from dxkuma_agent.gating.export import export
from dxkuma_agent.storage.engine import Database


async def _run(args: argparse.Namespace) -> dict[str, int]:
    until = (
        datetime.fromisoformat(args.until).astimezone(UTC)
        if args.until
        else datetime.now(UTC)
    )
    since = until - timedelta(days=args.days)
    db = Database(args.dsn or SETTINGS.pg_dsn)
    try:
        return await export(
            db,
            out_dir=args.out_dir,
            since=since,
            until=until,
            chats=args.chat or None,
        )
    finally:
        await db.dispose()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--dsn", default="")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--until", help="ISO 时间上界，默认现在")
    ap.add_argument("--chat", action="append", help="只导这些 chat，可重复")
    args = ap.parse_args(argv)
    counts = asyncio.run(_run(args))
    print(json.dumps(counts, ensure_ascii=False))
    return 0 if counts["decisions"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
