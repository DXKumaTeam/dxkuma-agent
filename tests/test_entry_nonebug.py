import nonebot
from nonebot.adapters.onebot.v11 import Bot, Message, PrivateMessageEvent
from nonebot.adapters.onebot.v11.event import Sender
from nonebug import App

nonebot.init(driver="~none")

from dxkuma_agent.entry_reactive import matcher  # noqa: E402


def event() -> PrivateMessageEvent:
    return PrivateMessageEvent(
        time=0,
        self_id="10000",
        post_type="message",
        sub_type="friend",
        user_id=1,
        message_type="private",
        message_id=1,
        message=Message("hi"),
        original_message=Message("hi"),
        raw_message="hi",
        font=0,
        sender=Sender(user_id=1, nickname="u"),
    )


async def test_matcher_receives(app: App, monkeypatch) -> None:
    got = []

    class Service:
        sent_log = None

        async def submit(self, inbound) -> None:
            got.append(inbound)

    monkeypatch.setattr("dxkuma_agent.entry_reactive._service", Service())
    async with app.test_matcher(matcher) as ctx:
        bot = ctx.create_bot(base=Bot)
        ctx.receive_event(bot, event())
    assert got and got[0].text == "hi"
