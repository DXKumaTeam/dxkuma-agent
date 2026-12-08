from types import SimpleNamespace

from dxkuma_agent.runner.sdk_text import RunText, collect_text, usage_tokens


def msg(text: str | None = None, usage: dict | None = None):
    blocks = [SimpleNamespace(text=text)] if text else []
    return SimpleNamespace(content=blocks, usage=usage)


async def stream(items):
    for item in items:
        yield item


async def test_collects_text_and_tokens() -> None:
    items = [
        msg("你", {"input_tokens": 10, "output_tokens": 2}),
        msg("好", {"cache_read_input_tokens": 5}),
        msg(usage=None),
    ]
    text = await collect_text(stream(items))
    assert text == "你好" and text.tokens == 17
    assert str(text) == "你好"
    assert RunText("x", 3).tokens == 3


def test_usage_tokens_ignores_non_numeric() -> None:
    assert usage_tokens(msg(usage={"input_tokens": "7", "output_tokens": 3})) == 3
    assert usage_tokens(msg(usage=None)) == 0
