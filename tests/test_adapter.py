from dxkuma_agent.adapters.base import Scope
from dxkuma_agent.adapters.onebot12 import normalize


def test_private() -> None:
    ev = normalize(
        {
            "detail_type": "private",
            "message_id": "m1",
            "user_id": "u1",
            "sender": {"nickname": "阿一"},
            "message": [{"type": "text", "data": {"text": "你好"}}],
        }
    )
    assert ev is not None
    assert ev.chat.scope is Scope.PRIVATE
    assert ev.chat.native_id == "u1"
    assert ev.text == "你好"


def test_group_and_reply() -> None:
    ev = normalize(
        {
            "detail_type": "group",
            "group_id": "g1",
            "message_id": "m2",
            "user_id": "u1",
            "message": [
                {"type": "reply", "data": {"id": "m0"}},
                {"type": "text", "data": {"text": "看这个"}},
                {"type": "image", "data": {}},
                {"type": "unknown", "data": {}},
            ],
        }
    )
    assert ev is not None
    assert ev.chat.scope is Scope.GROUP
    assert ev.reply_to == "m0"
    assert ev.text == "看这个[图片]"


def test_bad_event_dropped() -> None:
    assert normalize({"detail_type": "channel"}) is None
    assert normalize({"detail_type": "group", "group_id": "g1"}) is None
