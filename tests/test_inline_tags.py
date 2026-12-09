import pytest

from dxkuma_agent.runner.inline_tags import TagRegistry


def text(value: str) -> dict:
    return {"type": "text", "data": {"text": value}}


def registry() -> TagRegistry:
    r = TagRegistry()
    r.register("all", "全体", lambda _p: {"type": "at", "data": {"qq": "all"}})
    r.register(
        "user",
        "某人",
        lambda p: {"type": "at", "data": {"qq": p}} if p else None,
    )
    return r


def test_hints_and_duplicate() -> None:
    r = registry()
    assert "@all：全体" in r.hints() and "@user：某人" in r.hints()
    with pytest.raises(ValueError, match="重复"):
        r.register("all", "x", lambda _p: None)


def test_segments_mixed_and_case() -> None:
    r = registry()
    assert r.segments("看 @User:42 和 @all") == [
        text("看 "),
        {"type": "at", "data": {"qq": "42"}},
        text(" 和 "),
        {"type": "at", "data": {"qq": "all"}},
    ]


def test_unknown_and_bad_param_dropped() -> None:
    r = registry()
    assert r.segments("a@nope b @user c") == [text("a b  c")]


def test_plain_at_kept() -> None:
    r = registry()
    assert r.segments("邮箱 a@") == [text("邮箱 a@")]
