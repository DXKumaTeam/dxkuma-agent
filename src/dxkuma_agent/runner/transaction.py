"""回合事务：ack、at-most-once 发送、commit 闸。"""

from __future__ import annotations

from dxkuma_agent.memory.commit import CommitPayload
from dxkuma_agent.memory.sent_log import InMemorySentLog, idempotency_key
from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.runner.state import Round, RoundState


class TransactionError(RuntimeError):
    pass


class RoundTransaction:
    def __init__(
        self,
        round: Round,
        sent_log: InMemorySentLog,
        audit: AuditSink,
        *,
        max_sends: int = 4,
    ) -> None:
        self.round = round
        self.sent_log = sent_log
        self.audit = audit
        self.max_sends = max_sends
        self._index = 0
        self._degraded = False

    def ack(self) -> None:
        self.audit.write(
            "round_ack", round_id=self.round.id, chat_id=self.round.chat_id
        )

    def send(self, content: str, *, expects_reply: bool = False) -> str:
        if self.round.sends >= self.max_sends:
            raise TransactionError("MAX_SENDS_PER_ROUND")
        key = idempotency_key(self.round.chat_id, self.round.id, self._index)
        self._index += 1
        self.sent_log.reserve(
            key,
            round_id=self.round.id,
            chat_id=self.round.chat_id,
            content=content,
            expects_reply=expects_reply,
        )
        self.round.sends += 1
        return key

    def sent(self, key: str, message_id: str) -> None:
        self.sent_log.commit(key, message_id)

    def send_failed(self, key: str) -> None:
        self.sent_log.release(key)
        self.round.sends -= 1
        self.audit.write("send_failed", round_id=self.round.id, key=key)

    def commit(self, payload: CommitPayload) -> None:
        ids = {
            r.message_id for r in self.sent_log.by_round(self.round.id) if r.message_id
        }
        payload.validate(ids)
        self.round.committed = True
        self.audit.write(
            "commit",
            round_id=self.round.id,
            entries=len(payload.events)
            + len(payload.facts)
            + len(payload.relations)
            + len(payload.knowledge),
        )

    def degrade(self, reason: str) -> None:
        self._degraded = True
        self.audit.write("ingest_degraded", round_id=self.round.id, reason=reason)

    def close(self, *, braked: bool = False) -> RoundState:
        if not self.round.committed:
            self.round.state = RoundState.FAILED
            self.audit.write("round_failed", round_id=self.round.id, reason="no_commit")
            return self.round.state
        self.round.braked = braked
        self.round.state = RoundState.ARCHIVED
        self.audit.write(
            "round_archived", round_id=self.round.id, degraded=self._degraded
        )
        return self.round.state
