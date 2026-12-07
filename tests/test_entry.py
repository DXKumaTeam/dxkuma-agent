from typing import Any

import nonebot

nonebot.init(driver="~none")

from dxkuma_agent.entry_reactive import _on_message, to_onebot12  # noqa: E402


class FakeBot:
    self_id = "10000"


class FakeEvent:
    def __init__(self, raw: dict[str, Any]) -> None:
        self._raw = raw

    def model_dump(self) -> dict[str, Any]:
        return dict(self._raw)

    def get_plaintext(self) -> str:
        return "".join(
            str(s.get("data", {}).get("text", ""))
            for s in self._raw.get("message", [])
            if s.get("type") == "text"
        )


def event() -> dict[str, Any]:
    return {
        "message_id": "m1",
        "user_id": "u1",
        "group_id": "g1",
        "sender": {"nickname": "阿一"},
        "message": [
            {"type": "mention", "data": {"id": "10000", "name": "bot"}},
            {"type": "text", "data": {"text": "hi"}},
        ],
    }


def test_private_and_group_detail() -> None:
    assert to_onebot12(FakeEvent(event()))["detail_type"] == "group"
    raw = event()
    raw.pop("group_id")
    assert to_onebot12(FakeEvent(raw))["detail_type"] == "private"


async def test_handler_submits(monkeypatch) -> None:
    got = []

    class Service:
        sent_log = None
        presence = None

        async def submit(self, inbound) -> None:
            got.append(inbound)

    monkeypatch.setattr("dxkuma_agent.entry_reactive._service", Service())
    await _on_message(FakeBot(), FakeEvent(event()))
    assert got and got[0].text.endswith("hi")
    assert got[0].chat.scope.value == "group"


async def test_handler_resets_drive_state() -> None:
    import dxkuma_agent.entry_reactive as er

    if er._drive is None:
        return

    class Service:
        sent_log = None
        presence = None

        async def submit(self, inbound) -> None:
            return None

    import pytest

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("dxkuma_agent.entry_reactive._service", Service())
    try:
        await _on_message(FakeBot(), FakeEvent(event()))
        from datetime import UTC, datetime, timedelta

        day_later = datetime.now(UTC) + timedelta(days=1)
        rows = await er._drive.due(day_later)
    finally:
        monkeypatch.undo()
    assert any(r["chat_id"] == "onebot12:group:g1" for r in rows)
