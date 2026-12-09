from types import SimpleNamespace

from dxkuma_agent.runner.sdk_text import (
    RunText,
    collect_text,
    usage_split,
    usage_tokens,
)


def msg(text: str | None = None, usage: dict | None = None):
    blocks = [SimpleNamespace(text=text)] if text else []
    return SimpleNamespace(content=blocks, usage=usage)


async def stream(items):
    for item in items:
        yield item


async def test_collects_text_and_tokens() -> None:
    items = [
        msg("你", {"input_tokens": 10, "output_tokens": 2}),
        msg("好", {"cache_read_input_tokens": 5, "cache_creation_input_tokens": 3}),
        msg(usage=None),
    ]
    text = await collect_text(stream(items))
    assert text == "你好" and text.tokens == 20
    assert text.cache_read == 5 and text.cache_creation == 3
    assert str(text) == "你好"
    assert RunText("x", 3).tokens == 3


def test_usage_split() -> None:
    used = usage_split(
        msg(
            usage={
                "input_tokens": 10,
                "output_tokens": 2,
                "cache_read_input_tokens": 5,
                "cache_creation_input_tokens": 3,
            }
        )
    )
    assert (used.input, used.output, used.cache_read, used.cache_creation) == (
        10,
        2,
        5,
        3,
    )
    assert used.total == 20
    assert usage_tokens(msg(usage={"input_tokens": "7", "output_tokens": 3})) == 3
    assert usage_tokens(msg(usage=None)) == 0
