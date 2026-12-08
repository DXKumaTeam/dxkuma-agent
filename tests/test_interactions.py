from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.runner.interactions import target_ok

CHAT = ChatKey("onebot11", Scope.GROUP, "g1")


def ev(message_id: str, chat: ChatKey = CHAT) -> InboundEvent:
    return InboundEvent(
        message_id=message_id, chat=chat, sender_id="u", sender_name="u", text="x"
    )


async def test_target_from_batch() -> None:
    assert await target_ok([ev("m1")], InMemorySentLog(), str(CHAT), "m1")
    assert not await target_ok([ev("m1")], InMemorySentLog(), str(CHAT), "m2")


async def test_target_from_own_sent_same_chat() -> None:
    log = InMemorySentLog()
    await log.reserve("k", round_id="r", chat_id=str(CHAT), content="x")
    await log.commit("k", "bot1")
    assert await target_ok([], log, str(CHAT), "bot1")
    assert not await target_ok([], log, "onebot11:group:g2", "bot1")
