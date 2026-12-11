from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from dxkuma_agent.memory.commit import (
    CommitPayload,
    EventEntry,
    FactEntry,
    RelationEntry,
    Sensitivity,
    SpeakerPolarity,
)
from dxkuma_agent.memory.write import write_commit
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import (
    event_participants as part_t,
)
from dxkuma_agent.storage.tables import (
    fact as fact_t,
)
from dxkuma_agent.storage.tables import (
    relationship_axes as axes_t,
)


async def test_pronoun_subject_dropped_fact(db: Database) -> None:
    rep = await write_commit(
        db,
        CommitPayload(
            facts=[FactEntry(user_id=None, resolved_subject="他", key="k", value="v")]
        ),
        "c",
    )
    assert (rep.facts, rep.dropped) == (0, 1)


async def test_pronoun_participant_filtered_event_kept(db: Database) -> None:
    rep = await write_commit(
        db,
        CommitPayload(
            events=[
                EventEntry(
                    participants=["他", "u1"],
                    description="d",
                    occurred_at=datetime.now(UTC),
                    resolved_subjects=["她"],
                )
            ]
        ),
        "c",
    )
    assert rep.events == 1
    async with db.session() as s:
        rows = (await s.execute(select(part_t.c.user_id))).all()
    assert [r[0] for r in rows] == ["u1"]


async def test_relation_same_after_fallback_dropped(db: Database) -> None:
    rep = await write_commit(
        db,
        CommitPayload(
            relations=[
                RelationEntry(user_a_id="u1", user_b_id="u1"),
                RelationEntry(user_a_id="u1", resolved_subject_b="u2"),
            ]
        ),
        "c",
    )
    assert (rep.relations, rep.dropped) == (1, 1)


async def test_sensitive_sticky_and_key_override(db: Database) -> None:
    await write_commit(
        db,
        CommitPayload(
            facts=[
                FactEntry(
                    user_id="u", key="k", value="a", sensitivity=Sensitivity.SENSITIVE
                )
            ]
        ),
        "c",
    )
    await write_commit(
        db,
        CommitPayload(facts=[FactEntry(user_id="u", key="k", value="b")]),
        "c2",
    )
    async with db.session() as s:
        row = (await s.execute(select(fact_t))).mappings().one()
    assert row["value"] == "b"
    assert row["sensitivity"] == "sensitive"

    await write_commit(
        db, CommitPayload(facts=[FactEntry(user_id="u", key="住址", value="x")]), "c"
    )
    async with db.session() as s:
        row = (
            (await s.execute(select(fact_t).where(fact_t.c.key == "住址")))
            .mappings()
            .one()
        )
    assert row["sensitivity"] == "sensitive"


async def test_alias_sender_scopes(db: Database) -> None:
    await write_commit(
        db, CommitPayload(events=[]), "test:private:c1", senders=[("u1", "小甲")]
    )
    await write_commit(
        db, CommitPayload(events=[]), "test:group:g1", senders=[("u1", "小甲")]
    )
    from dxkuma_agent.storage.tables import alias as alias_t

    async with db.session() as s:
        rows = (await s.execute(select(alias_t.c.scope, alias_t.c.scope_id))).all()
    assert sorted(rows) == [
        ("chat", "test:group:g1"),
        ("chat", "test:private:c1"),
        ("user", "u1"),
    ]


async def test_familiarity_daily_bucket_and_trust(db: Database) -> None:
    for _ in range(3):
        await write_commit(
            db, CommitPayload(events=[]), "test:group:g", senders=[("u1", "甲")]
        )
    async with db.session() as s:
        row = (await s.execute(select(axes_t))).mappings().one()
    assert row["familiarity"] == pytest.approx(0.05 + 0.025 + 0.0125)
    assert row["familiarity_day_count"] == 3
    assert row["last_familiarity_date"] == date.today()
    assert row["trust"] == 0.0

    await write_commit(
        db,
        CommitPayload(
            facts=[
                FactEntry(
                    user_id="u1", key="k", value="v", sensitivity=Sensitivity.SENSITIVE
                )
            ]
        ),
        "test:group:g",
    )
    async with db.session() as s:
        row = (await s.execute(select(axes_t))).mappings().one()
    assert row["trust"] == pytest.approx(0.02)


async def test_trust_credits_speaker_not_subject(db: Database) -> None:
    await write_commit(
        db,
        CommitPayload(
            facts=[
                FactEntry(
                    user_id="u2",
                    speaker_id="u1",
                    key="病情",
                    value="感冒",
                    sensitivity=Sensitivity.SENSITIVE,
                )
            ]
        ),
        "test:group:g",
    )
    async with db.session() as s:
        rows = {
            r["user_id"]: dict(r) for r in (await s.execute(select(axes_t))).mappings()
        }
    assert rows["u1"]["trust"] == pytest.approx(0.02)
    assert rows["u2"]["trust"] == 0.0
    assert rows["u2"]["familiarity"] == pytest.approx(0.05)


async def test_affinity_and_tension_clamped(db: Database) -> None:
    await write_commit(
        db,
        CommitPayload(
            speaker_polarity=[SpeakerPolarity("u1", 1.0)],
            speaker_conflict=[SpeakerPolarity("u1", 1.0)],
        ),
        "c",
        senders=[("u1", "甲")],
    )
    async with db.session() as s:
        row = (await s.execute(select(axes_t))).mappings().one()
    assert row["affinity"] == pytest.approx(0.05)
    assert row["tension"] == pytest.approx(0.3)
    assert row["tension_updated_at"] is not None


async def test_update_profile_confirmed_and_sticky(db: Database) -> None:
    from dxkuma_agent.memory.write import write_profile

    await write_profile(
        db,
        user_id="u1",
        key="名",
        value="甲",
        chat_id="c",
        round_id="r",
        sensitivity=Sensitivity.SENSITIVE,
    )
    await write_profile(
        db, user_id="u1", key="名", value="乙", chat_id="c", round_id="r"
    )
    async with db.session() as s:
        row = (await s.execute(select(fact_t))).mappings().one()
    assert row["status"] == "confirmed"
    assert row["source"] == "user_confirmed"
    assert row["importance"] == 10
    assert row["sensitivity"] == "sensitive"
