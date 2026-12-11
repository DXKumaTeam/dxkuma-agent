from datetime import UTC, date, datetime

from dxkuma_agent.memory.snapshot import SnapshotData, render_snapshot
from dxkuma_agent.memory.trigger import match, sanitize_query
from dxkuma_agent.storage.memory_read import ArchiveRow, EventRow, FactRow


def test_sanitize() -> None:
    assert sanitize_query("  你好  ") == "你好"
    assert sanitize_query("x" * 300) == "x" * 200
    assert sanitize_query(None) == ""


def test_match_casefold_and_limit() -> None:
    entries = [
        (8, "黑话A", ["Doge"], None),
        (5, "黑话B", ["doge", "梗"], None),
        (9, "无关", ["zzz"], None),
    ]
    assert match(entries, "今天 doge 好可爱", limit=5) == [(8, "黑话A"), (5, "黑话B")]
    assert match(entries, "doge", limit=1) == [(8, "黑话A")]
    assert match(entries, "没有", limit=5) == []


def test_match_empty_keyword_ignored() -> None:
    assert match([(1, "x", ["", " "], None)], "abc") == []


def test_match_date_near_triggers_without_keyword() -> None:
    now = datetime(2026, 12, 9, tzinfo=UTC)
    entries = [
        (5, "生日是 12-11", ["生日"], date(2026, 12, 11)),
        (5, "远事", ["远"], date(2027, 6, 1)),
        (5, "无日期", ["无"], None),
    ]
    hits = match(entries, "随便聊聊", now=now, window_days=3)
    assert hits == [(5, "生日是 12-11")]


def test_match_date_outside_window_ignored() -> None:
    now = datetime(2026, 12, 9, tzinfo=UTC)
    entries = [(5, "生日", ["生日"], date(2026, 12, 15))]
    assert match(entries, "随便聊聊", now=now, window_days=3) == []
    assert match(entries, "随便聊聊", now=now) == []


def test_match_keyword_and_date_combined_dedup() -> None:
    now = datetime(2026, 12, 9, tzinfo=UTC)
    entries = [(5, "生日", ["生日"], date(2026, 12, 10))]
    assert match(entries, "生日要到啦", now=now, window_days=3) == [(5, "生日")]


def fact(key: str, value: str, status: str = "confirmed") -> FactRow:
    return FactRow(
        key=key,
        value=value,
        status=status,
        importance=5,
        sensitivity="normal",
        source_ctx=None,
        scope_id="u1",
        updated_at=datetime.now(UTC),
    )


def event(desc: str, event_id: str | None = None) -> EventRow:
    return EventRow(
        id="e1",
        chat_id="g:1",
        participants=["u1"],
        description=desc,
        quotes=["原话"],
        importance=5,
        sensitivity="normal",
        mood=None,
        occurred_at=datetime.now(UTC),
        event_id=event_id,
    )


def archived(content: str, role: str = "user") -> ArchiveRow:
    return ArchiveRow(
        id="a1",
        chat_id="g:1",
        role=role,
        content=content,
        sender_id="u1",
        occurred_at=datetime.now(UTC),
    )


def test_snapshot_sections_order_and_tentative() -> None:
    out = render_snapshot(
        SnapshotData(
            profiles=[fact("名", "甲"), fact("住", "x", "tentative")],
            axes=[],
            intents=[{"content": "问作业"}],
            recent_sent=["在吗"],
            recent_events=[event("聊了天")],
            recalled=[event("旧事")],
            archived=[archived("更早的原话"), archived("我发过", "assistant")],
            triggers=[(5, "黑话")],
        )
    )
    assert out.index("已知画像") < out.index("未结事项") < out.index("近期事件")
    assert out.index("近期事件") < out.index("你最近发过的话") < out.index("想起")
    assert "（id=e1）" in out
    assert out.index("想起") < out.index("更早的对话原文") < out.index("触发注入")
    assert "住: x（待确认）" in out
    assert "引用：原话" in out
    assert "对方：更早的原话" in out
    assert "我：我发过" in out


def test_snapshot_event_reference_marker() -> None:
    out = render_snapshot(
        SnapshotData(recent_events=[event("续上次", "e0")], recalled=[event("旧事")])
    )
    assert "id=e1，续 e0" in out
    recalled_line = out.split("想起的相关事情：\n", 1)[1]
    assert recalled_line.startswith("-（id=e1）")


def test_snapshot_budget_truncates() -> None:
    out = render_snapshot(
        SnapshotData(profiles=[fact(f"k{i}", "v" * 500) for i in range(10)]),
        max_chars=300,
    )
    assert len(out) <= 400
    assert "已知画像" in out
