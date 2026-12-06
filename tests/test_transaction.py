from datetime import datetime

import pytest

from dxkuma_agent.memory.commit import CommitPayload, SentEntry
from dxkuma_agent.memory.sent_log import DuplicateSend, InMemorySentLog
from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.runner.state import Round, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction, TransactionError


def make() -> tuple[RoundTransaction, Round]:
    r = Round(chat_id="g:1", trigger=TriggerKind.MESSAGE)
    return RoundTransaction(r, InMemorySentLog(), MemoryAudit(), max_sends=2), r


def test_send_cap() -> None:
    tx, _ = make()
    tx.send("a")
    tx.send("b")
    with pytest.raises(TransactionError):
        tx.send("c")


def test_duplicate_reservation() -> None:
    tx, _ = make()
    key = tx.send("a")
    with pytest.raises(DuplicateSend):
        tx.sent_log.reserve(key, round_id=tx.round.id, chat_id="g:1", content="x")


def test_commit_requires_sent_coverage() -> None:
    tx, _ = make()
    key = tx.send("a")
    tx.sent(key, "m1")
    other = SentEntry(
        message_id="m2",
        content="a",
        chat_id="g:1",
        sent_at=datetime.now(),
    )
    with pytest.raises(ValueError, match="未覆盖"):
        tx.commit(CommitPayload(sent=[other]))


def test_close_without_commit_fails() -> None:
    tx, r = make()
    assert tx.close().value == "failed"
    assert r.state.value == "failed"


def test_full_flow() -> None:
    tx, r = make()
    key = tx.send("a")
    tx.sent(key, "m1")
    tx.commit(
        CommitPayload(
            sent=[
                SentEntry(
                    message_id="m1",
                    content="a",
                    chat_id="g:1",
                    sent_at=datetime.now(),
                )
            ]
        )
    )
    assert tx.close().value == "archived"
    assert r.committed
