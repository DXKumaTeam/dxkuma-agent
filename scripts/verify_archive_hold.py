"""只读校验迁入行的回收保护状态（ADR-0036）。

用法：
    uv run python scripts/verify_archive_hold.py --target postgresql://...

目标 DSN 写 postgresql:// 即可。退出码 1 表示存在未钉住/错配行。
"""

from __future__ import annotations

import argparse
import asyncio

import asyncpg


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    args = parser.parse_args()

    conn = await asyncpg.connect(args.target)
    try:
        total = await conn.fetchrow("select count(*) c from archive")
        holds = await conn.fetchrow("select count(*) c from archive_hold")
        nulls = await conn.fetchrow(
            "select count(*) c from archive where hold_version is null"
        )
        loose = await conn.fetchrow(
            """
            select count(*) c from archive a
            where not exists (
                select 1 from archive_hold h
                where h.chat_id = a.chat_id and h.version = a.hold_version
            )
            """
        )
        chats = await conn.fetchrow("select count(distinct chat_id) c from archive")
    finally:
        await conn.close()

    print(
        f"archive {total['c']} chats {chats['c']} holds {holds['c']} "
        f"null_hold {nulls['c']} unmatched {loose['c']}"
    )
    ok = nulls["c"] == 0 and loose["c"] == 0 and holds["c"] >= chats["c"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
