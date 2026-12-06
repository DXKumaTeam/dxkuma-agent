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
