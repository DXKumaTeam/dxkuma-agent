"""执行器实链：真 claude 走 reply→commit 并归档（-m contract）。"""

from __future__ import annotations

import os
import shutil
from typing import cast

import pytest

from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.runner.executor_sdk import ExecutorConfig, SdkRoundExecutor
from dxkuma_agent.runner.speech import SpeechFormatter
from dxkuma_agent.runner.state import Round, RoundState, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction

BIN = os.environ.get("DXKUMA_CC_BIN") or shutil.which("claude")
AUTH = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not BIN, reason="无可执行文件"),
    pytest.mark.skipif(not AUTH, reason="无鉴权"),
]

CHAT = ChatKey("onebot11", Scope.PRIVATE, "42")


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str | None]] = []
        self.deleted: list[str] = []
        self.files: list[tuple[str, str]] = []
        self.voices: list[bytes] = []

    async def send(
        self, chat: ChatKey, text: str, *, reply_to: str | None = None
    ) -> str:
        self.sent.append((text, reply_to))
        return f"m{len(self.sent)}"

    async def delete(self, message_id: str) -> None:
        self.deleted.append(message_id)

    async def send_file(self, chat: ChatKey, text: str, *, filename: str) -> None:
        self.files.append((filename, text))

    async def send_voice(self, chat: ChatKey, audio: bytes, *, ext: str = "mp3") -> str:
        self.voices.append(audio)
        return f"v{len(self.voices)}"


class FakeTts:
    ext = "silk"

    def __init__(self) -> None:
        self.texts: list[str] = []

    def voices(self) -> list[tuple[str, str]]:
        return [("alloy", "中性")]

    async def synthesize(
        self, text: str, voice_id: str | None = None
    ) -> tuple[bytes, int]:
        self.texts.append(text)
        return b"\x02#!SILK_V3" + b"\x00" * 8, len(text)


async def test_reply_then_commit_archives() -> None:
    sender = FakeSender()
    log = InMemorySentLog()
    audit = MemoryAudit()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, log, audit)
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
        ),
    )
    event = InboundEvent(
        message_id="in1",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="只回一句“在呢”，然后立刻 commit_memory。",
        transport=object(),
    )
    await executor.execute(r, [event], tx, None)
    assert sender.sent, "模型没有发送"
    assert r.committed, "模型没有 commit"
    assert (await tx.close()) is RoundState.ARCHIVED
    assert not r.degraded
    records = await log.by_round(r.id)
    assert records and all(rec.message_id for rec in records)


async def test_reply_then_self_recall() -> None:
    sender = FakeSender()
    audit = MemoryAudit()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), audit)
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
        ),
    )
    event = InboundEvent(
        message_id="in3",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="先用 reply 回一句“在呢”，再调用 self_recall 撤回它，然后 commit_memory。",
        transport=object(),
    )
    await executor.execute(r, [event], tx, None)
    assert sender.deleted == ["m1"]
    assert r.committed, "撤回后仍须 commit"
    records = await tx.sent_log.by_round(r.id)
    assert records and records[0].recalled


async def test_reply_then_edit_resends() -> None:
    sender = FakeSender()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), MemoryAudit())
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
        ),
    )
    event = InboundEvent(
        message_id="in4",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="先引用 in4 那条回“在呢”，再用 edit 改成“在呢在呢”，然后 commit_memory。",
        transport=object(),
    )
    await executor.execute(r, [event], tx, None)
    assert [text for text, _ in sender.sent] == ["在呢", "在呢在呢"]
    # 显式引用有效信源：首发送和撤回重发都要保住 quote。
    assert [quote for _, quote in sender.sent] == ["in4", "in4"]
    assert sender.deleted == ["m1"]
    records = await tx.sent_log.by_round(r.id)
    assert len(records) == 2 and records[0].recalled and records[0].edit_count == 1


async def test_reply_quoting_batch_message() -> None:
    sender = FakeSender()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), MemoryAudit())
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
        ),
    )
    events = [
        InboundEvent(
            message_id="in6",
            chat=CHAT,
            sender_id="u1",
            sender_name="甲",
            text="今晚吃火锅吗？",
            transport=object(),
        ),
        InboundEvent(
            message_id="in7",
            chat=CHAT,
            sender_id="u2",
            sender_name="乙",
            text="随便。",
            transport=object(),
        ),
    ]
    await executor.execute(
        r,
        events,
        tx,
        None,
        "引用 in6 那条回一句“收到”，然后 commit_memory。",
    )
    assert sender.sent == [("收到", "in6")]
    records = await tx.sent_log.by_round(r.id)
    assert records[0].quote_message_id == "in6"


async def test_inject_skill_then_commit() -> None:
    from dxkuma_agent.storage.engine import Database
    from dxkuma_agent.storage.skills import SqlSkills

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    skills = SqlSkills(db)
    await skills.upsert("长技能", "一步一步来。" * 200)
    sender = FakeSender()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), MemoryAudit())
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
            skill_full_text_max_chars=50,
        ),
        skills=skills,
    )
    event = InboundEvent(
        message_id="in5",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="先调用 inject_skills（name 传“长技能”），再 reply 一句“看到”，"
        "最后 commit_memory。",
        transport=object(),
    )
    try:
        await executor.execute(r, [event], tx, None)
    finally:
        await db.dispose()
    assert sender.files and sender.files[0][0] == "长技能.md"
    assert [text for text, _ in sender.sent] == ["看到"]
    assert sender.sent[0][1] in (None, "in5")
    assert r.committed


async def test_external_tool_port() -> None:
    from dxkuma_agent.tools.port import ToolRegistry

    calls = []

    async def echo(args):
        calls.append(args.get("word"))
        return {"content": [{"type": "text", "text": "回显：" + str(args.get("word"))}]}

    registry = ToolRegistry()
    registry.register(
        name="ext_echo",
        description="回显一个词",
        parameters={
            "type": "object",
            "properties": {"word": {"type": "string"}},
            "required": ["word"],
        },
        handler=echo,
    )
    sender = FakeSender()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), MemoryAudit())
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=120,
            max_turns=12,
            tool_timeout_seconds=10,
        ),
        tool_registry=registry,
    )
    event = InboundEvent(
        message_id="in6",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="调用 ext_echo，word 传“猫”，然后 reply 说一下结果，最后 commit_memory。",
        transport=object(),
    )
    await executor.execute(r, [event], tx, None)
    assert calls == ["猫"]
    assert r.committed


async def test_send_voice_then_commit() -> None:
    from dxkuma_agent.storage.cost import SqlCost
    from dxkuma_agent.storage.engine import Database

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    cost = SqlCost(db)
    sender = FakeSender()
    audit = MemoryAudit()
    try:
        r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
        tx = RoundTransaction(r, InMemorySentLog(), audit)
        tts = FakeTts()
        executor = SdkRoundExecutor(
            lambda _t: sender,
            config=ExecutorConfig(
                cc_bin=cast(str, BIN),
                model=os.environ.get("DXKUMA_MODEL") or None,
                wall_seconds=120,
                max_turns=12,
                speech=SpeechFormatter([["在", "⟦在⟧"]]),
            ),
            tts=tts,
            cost=cost,
            audit=audit,
        )
        event = InboundEvent(
            message_id="in7",
            chat=CHAT,
            sender_id="u1",
            sender_name="甲",
            text="用 send_voice 说“在呢”，然后立刻 commit_memory，不要再 reply。",
            transport=object(),
        )
        await executor.execute(r, [event], tx, None)
        assert sender.voices == [b"\x02#!SILK_V3" + b"\x00" * 8]
        assert tts.texts and "⟦在⟧" in tts.texts[0]
        assert r.committed
        assert await cost.used_tokens("tts") > 0
        assert any(row["kind"] == "tts_sent" for row in audit.rows)
    finally:
        await db.dispose()


async def test_wall_clock_degrades() -> None:
    sender = FakeSender()
    r = Round(chat_id=str(CHAT), trigger=TriggerKind.MESSAGE)
    tx = RoundTransaction(r, InMemorySentLog(), MemoryAudit())
    executor = SdkRoundExecutor(
        lambda _t: sender,
        config=ExecutorConfig(
            cc_bin=cast(str, BIN),
            model=os.environ.get("DXKUMA_MODEL") or None,
            wall_seconds=2,
            max_turns=12,
        ),
    )
    event = InboundEvent(
        message_id="in2",
        chat=CHAT,
        sender_id="u1",
        sender_name="甲",
        text="先用 reply 回一句在呢，再写三段长分析，最后 commit。",
        transport=object(),
    )
    await executor.execute(r, [event], tx, None)
    assert r.degraded
