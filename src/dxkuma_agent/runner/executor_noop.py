"""门 0 占位执行器：只落 event 记忆，不发消息。"""

from __future__ import annotations

from datetime import UTC, datetime

from dxkuma_agent.domain import InboundEvent
from dxkuma_agent.memory.commit import CommitPayload, EventEntry
from dxkuma_agent.runner.state import Round
from dxkuma_agent.runner.transaction import RoundTransaction


class EventOnlyExecutor:
    async def execute(
        self, round: Round, events: list[InboundEvent], tx: RoundTransaction
    ) -> None:
        text = " ".join(e.text for e in events).strip()
        await tx.commit(
            CommitPayload(
                events=[
                    EventEntry(
                        participants=[e.sender_id for e in events],
                        description=text[:500] or "非文本消息",
                        occurred_at=datetime.now(UTC),
                        quotes=[text[:500]] if text else [],
                        importance=3,
                        source_chat_id=round.chat_id,
                    )
                ]
            )
        )
