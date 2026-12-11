from datetime import datetime

import pytest

from dxkuma_agent.memory.commit import CommitPayload, EventEntry, SentEntry


def payload(*, sent: list[SentEntry] | None = None) -> CommitPayload:
    return CommitPayload(
        events=[
            EventEntry(
                participants=["u1"],
                description="聊了天气",
                occurred_at=datetime.now(),
                quotes=["今天好热"],
                importance=5,
            )
        ],
        sent=sent or [],
    )


def test_commit_requires_sent_coverage() -> None:
    p = payload()
    with pytest.raises(ValueError, match="未覆盖"):
        p.validate({"m1"})


def test_valid_payload() -> None:
    p = payload(
        sent=[
            SentEntry(
                message_id="m1",
                content="是呀",
                chat_id="g:1",
                sent_at=datetime.now(),
            )
        ]
    )
    p.validate({"m1"})


def test_importance_bounds() -> None:
    p = payload()
    p.events[0].importance = 11
    with pytest.raises(ValueError, match="importance"):
        p.validate(set())


def test_empty_rejected() -> None:
    with pytest.raises(ValueError, match="为空"):
        CommitPayload().validate(set())


def test_event_resolved_subject_suffices() -> None:
    p = CommitPayload(
        events=[
            EventEntry(
                participants=[],
                description="d",
                occurred_at=datetime.now(),
                resolved_subjects=["u1"],
            )
        ]
    )
    p.validate(set())


def test_fact_requires_subject() -> None:
    from dxkuma_agent.memory.commit import FactEntry

    p = CommitPayload(facts=[FactEntry(user_id=None, key="k", value="v")])
    with pytest.raises(ValueError, match="主体"):
        p.validate(set())
    p.facts[0].resolved_subject = "u1"
    p.validate(set())


def test_relation_fallback_and_same_end_rejected() -> None:
    from dxkuma_agent.memory.commit import RelationEntry

    p = CommitPayload(relations=[RelationEntry(resolved_subject_a="a", user_b_id="b")])
    p.validate(set())
    p.relations[0].user_b_id = "a"
    with pytest.raises(ValueError, match="相同"):
        p.validate(set())


def test_relation_missing_end_rejected() -> None:
    from dxkuma_agent.memory.commit import RelationEntry

    p = CommitPayload(relations=[RelationEntry(user_a_id="a")])
    with pytest.raises(ValueError, match="主体"):
        p.validate(set())


def test_aliases_required_fields() -> None:
    from dxkuma_agent.memory.commit import AliasEntry

    p = CommitPayload(aliases=[AliasEntry(alias="", user_id="u")])
    with pytest.raises(ValueError, match="alias"):
        p.validate(set())
