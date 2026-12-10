"""漂移守护整批判定与留痕（ADR-0021/0022）。"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.reflection.drift import DriftCandidate, DriftGuard
from dxkuma_agent.storage.decision import SqlDecisions
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import decision


class Fake:
    def __init__(self, verdicts=None, fail=False, tokens=7):
        self.verdicts = verdicts or {}
        self.fail = fail
        self.tokens = tokens
        self.prompts: list[str] = []

    async def judge(self, prompt: str) -> object:
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("down")

        class Raw(str):
            tokens = self.tokens

        count = len(self.verdicts.get("count", []))
        rows = [
            {
                "index": i,
                "conflict": self.verdicts.get(("conflict", i), False),
                "fabricated": self.verdicts.get(("fabricated", i), False),
                "reason": f"r{i}",
            }
            for i in range(count)
        ]
        return Raw(json.dumps({"verdicts": rows}))


class Costs:
    def __init__(self):
        self.rows = []

    async def add(self, pool: str, **kw) -> None:
        self.rows.append((pool, kw))


@pytest.fixture
async def env(db: Database):
    return SqlDecisions(db)


def guard(env, reflector, audit=None, cost=None) -> DriftGuard:
    return DriftGuard(reflector, "猫娘", decisions=env, audit=audit, cost=cost)


CANDIDATES = [
    DriftCandidate("profile", "称呼", "老猫"),
    DriftCandidate("skill", "少@", "重要才用"),
    DriftCandidate("knowledge", "生日", "3月1日"),
]


async def test_batch_verdicts_are_per_index(db: Database, env: SqlDecisions) -> None:
    fake = Fake({("conflict", 1): True, "count": CANDIDATES})
    audit = MemoryAudit()
    assert await guard(env, fake, audit).screen("c", CANDIDATES) == [
        True,
        False,
        True,
    ]
    assert len(fake.prompts) == 1
    assert "候选数：3" in fake.prompts[0]
    async with db.session() as s:
        rows = [dict(r) for r in (await s.execute(select(decision))).mappings()]
    assert len(rows) == 1 and rows[0]["payload"]["name"] == "少@"
    assert audit.rows[0]["lesson"] == "skill" and audit.rows[0]["judge_failed"] is False


async def test_fabricated_vetoes(db: Database, env: SqlDecisions) -> None:
    fake = Fake({("fabricated", 2): True, "count": CANDIDATES})
    assert await guard(env, fake).screen("c", CANDIDATES) == [True, True, False]


async def test_missing_index_is_fail_closed(db: Database, env: SqlDecisions) -> None:
    class Partial(Fake):
        async def judge(self, prompt: str) -> object:
            return json.dumps({"verdicts": [{"index": 0, "reason": "ok"}]})

    assert await guard(env, Partial()).screen("c", CANDIDATES) == [
        True,
        False,
        False,
    ]
    async with db.session() as s:
        rows = [dict(r) for r in (await s.execute(select(decision))).mappings()]
    assert len(rows) == 2
    assert all(r["payload"]["judge_failed"] for r in rows)


async def test_judge_failure_denies_all_and_records(
    db: Database, env: SqlDecisions
) -> None:
    assert await guard(env, Fake(fail=True)).screen("c", CANDIDATES) == [
        False,
        False,
        False,
    ]
    async with db.session() as s:
        rows = [dict(r) for r in (await s.execute(select(decision))).mappings()]
    assert len(rows) == 3
    assert all(r["payload"]["judge_failed"] for r in rows)


async def test_string_booleans_are_parsed(env: SqlDecisions) -> None:
    class Strings(Fake):
        async def judge(self, prompt: str) -> object:
            return json.dumps(
                {
                    "verdicts": [
                        {"index": 0, "conflict": "false", "fabricated": "false"},
                        {"index": 1, "conflict": "false", "fabricated": "false"},
                        {"index": 2, "conflict": "false", "fabricated": "true"},
                    ]
                }
            )

    assert await guard(env, Strings()).screen("c", CANDIDATES) == [
        True,
        True,
        False,
    ]


async def test_tokens_charged(env: SqlDecisions) -> None:
    costs = Costs()
    await guard(env, Fake({"count": CANDIDATES}), cost=costs).screen("c", CANDIDATES)
    assert costs.rows == [("reflection", {"amount": 0.0, "tokens": 7, "chat_id": "c"})]


async def test_empty_candidates_skip_call(env: SqlDecisions) -> None:
    fake = Fake()
    assert await guard(env, fake).screen("c", []) == []
    assert fake.prompts == []


async def test_no_reflector_is_fail_closed(db: Database, env: SqlDecisions) -> None:
    assert await guard(env, None).screen("c", CANDIDATES) == [False, False, False]
    async with db.session() as s:
        rows = [dict(r) for r in (await s.execute(select(decision))).mappings()]
    assert all(r["payload"]["judge_failed"] for r in rows)
