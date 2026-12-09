"""可选 TTS：引擎无关合成出口，经 any-llm 直连 provider。"""

from __future__ import annotations

from typing import Protocol

from any_llm import aspeech


class TtsEngine(Protocol):
    @property
    def ext(self) -> str: ...

    def voices(self) -> list[tuple[str, str]]: ...

    async def synthesize(
        self, text: str, voice_id: str | None = None
    ) -> tuple[bytes, int]:
        """返回 (音频字节, 计费字符数)。"""
        ...


class AnyLlmTts:
    """不打包引擎：模型/音色全由配置给，未配置即不使用。"""

    def __init__(
        self,
        *,
        provider: str,
        model: str,
        api_base: str | None,
        api_key: str | None,
        voice: str,
        audio_format: str = "mp3",
        voices: list[dict[str, object]] | None = None,
        max_chars: int = 300,
    ) -> None:
        self._provider = provider
        self._model = model
        self._api_base = api_base
        self._api_key = api_key
        self._default = voice
        self._format = audio_format
        self._max = max_chars
        self._voices = [
            (str(v.get("id", "")), str(v.get("label", v.get("id", ""))))
            for v in voices or []
            if v.get("id")
        ] or [(voice, voice)]

    @property
    def mime(self) -> str:
        return "audio/mpeg" if self._format == "mp3" else f"audio/{self._format}"

    @property
    def ext(self) -> str:
        return self._format

    def voices(self) -> list[tuple[str, str]]:
        return list(self._voices)

    def resolve(self, voice_id: str | None) -> str:
        voice = (voice_id or "").strip() or self._default
        if voice not in {v[0] for v in self._voices}:
            return self._default
        return voice

    async def synthesize(
        self, text: str, voice_id: str | None = None
    ) -> tuple[bytes, int]:
        body = text.strip()[: self._max]
        if not body:
            raise ValueError("空文本")
        audio = await aspeech(
            model=self._model,
            provider=self._provider,
            input=body,
            voice=self.resolve(voice_id),
            api_base=self._api_base,
            api_key=self._api_key,
            response_format=self._format,
        )
        return audio, len(body)
