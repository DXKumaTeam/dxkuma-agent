"""出站交互目标校验：只能引用/回应本会话上下文里的消息。"""

from __future__ import annotations

from collections.abc import Sequence

from dxkuma_agent.domain import InboundEvent
from dxkuma_agent.memory.sent_log import SentLog


async def target_ok(
    events: Sequence[InboundEvent],
    sent_log: SentLog,
    chat_id: str,
    message_id: str,
) -> bool:
    if any(e.message_id == message_id for e in events):
        return True
    own = await sent_log.by_message(message_id)
    return own is not None and own.chat_id == chat_id
