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
        presence = None

        async def submit(self, inbound) -> None:
            got.append(inbound)

    monkeypatch.setattr("dxkuma_agent.entry_reactive._service", Service())
    async with app.test_matcher(matcher) as ctx:
        bot = ctx.create_bot(base=Bot)
        ctx.receive_event(bot, event())
    assert got and got[0].text == "hi"


from nonebot.adapters.onebot.v11 import GroupMessageEvent  # noqa: E402

from dxkuma_agent.entry_commands import forget_cmd  # noqa: E402


def group_event() -> GroupMessageEvent:
    return GroupMessageEvent(
        time=0,
        self_id="10000",
        post_type="message",
        sub_type="normal",
        user_id=1,
        message_type="group",
        message_id=2,
        message=Message("/forget"),
        original_message=Message("/forget"),
        raw_message="/forget",
        font=0,
        sender=Sender(user_id=1, nickname="u"),
        group_id=9,
    )


async def test_forget_group_refused(app: App) -> None:
    async with app.test_matcher(forget_cmd) as ctx:
        bot = ctx.create_bot(base=Bot)
        ctx.receive_event(bot, group_event())
        ctx.should_call_send(
            group_event(), "私聊里发 /forget 才有效。", result={"message_id": 1}
        )
        ctx.should_finished()


async def test_forget_private_calls_storage(app: App, monkeypatch) -> None:
    calls = []

    async def fake_forget(db, vectors, chat_id):
        calls.append(chat_id)

    monkeypatch.setattr("dxkuma_agent.entry_reactive._db", object())
    monkeypatch.setattr("dxkuma_agent.entry_reactive._vectors", object())
    monkeypatch.setattr("dxkuma_agent.entry_reactive.forget_chat", fake_forget)
    ev = event()
    ev.message = Message("/forget")
    ev.original_message = Message("/forget")
    ev.raw_message = "/forget"
    async with app.test_matcher(forget_cmd) as ctx:
        bot = ctx.create_bot(base=Bot)
        ctx.receive_event(bot, ev)
        ctx.should_call_send(
            ev,
            "清掉了本会话的短期上下文；画像和长期记忆只是降权，不物理删除。",
            result={"message_id": 1},
        )
        ctx.should_finished()
    assert calls == ["onebot12:private:1"]
