import pytest

from dxkuma_agent.runner import tts as tts_mod
from dxkuma_agent.runner.tts import AnyLlmTts


def engine(**kw) -> AnyLlmTts:
    return AnyLlmTts(
        provider="openai",
        model="tts-1",
        api_base=None,
        api_key=None,
        voice="alloy",
        audio_format="mp3",
        voices=[{"id": "alloy", "label": "中性"}, {"id": "shimmer", "label": "柔和"}],
        max_chars=5,
        **kw,
    )


def test_voices_and_resolve() -> None:
    e = engine()
    assert e.voices() == [("alloy", "中性"), ("shimmer", "柔和")]
    assert e.resolve(None) == "alloy"
    assert e.resolve("shimmer") == "shimmer"
    assert e.resolve("不存在") == "alloy"
    assert e.ext == "mp3" and e.mime == "audio/mpeg"


def test_default_voice_when_directory_empty() -> None:
    assert AnyLlmTts(
        provider="p", model="m", api_base=None, api_key=None, voice="zen"
    ).voices() == [("zen", "zen")]


async def test_synthesize_truncates_and_counts(monkeypatch) -> None:
    captured = {}

    async def fake(**kwargs):
        captured.update(kwargs)
        return b"MP3"

    monkeypatch.setattr(tts_mod, "aspeech", fake)
    e = engine()
    audio, chars = await e.synthesize("  你好世界呀啊  ", "shimmer")
    assert audio == b"MP3" and chars == 5
    assert captured["input"] == "你好世界呀"
    assert captured["voice"] == "shimmer"
    assert captured["response_format"] == "mp3"


async def test_synthesize_empty_rejected() -> None:
    with pytest.raises(ValueError, match="空文本"):
        await engine().synthesize("   ")


async def test_synthesize_silk(monkeypatch) -> None:
    captured = {}

    async def fake(**kwargs):
        captured.update(kwargs)
        return b"\x00" * 9600  # 0.2s 24k 单声道 16bit

    monkeypatch.setattr(tts_mod, "aspeech", fake)
    e = AnyLlmTts(
        provider="openai",
        model="tts-1",
        api_base=None,
        api_key=None,
        voice="alloy",
        audio_format="silk",
    )
    audio, chars = await e.synthesize("你好")
    assert captured["response_format"] == "pcm"
    assert audio[:1] == b"\x02"  # tencent silk 头
    assert e.ext == "silk" and e.mime == "audio/silk"
    assert chars == 2
