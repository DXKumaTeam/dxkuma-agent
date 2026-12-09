"""可选 TTS：合成后可选转 silk（QQ 语音），引擎无关。"""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Protocol

import pilk
from any_llm import aspeech

MIME = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "opus": "audio/opus",
    "silk": "audio/silk",
}


def _encode_silk(pcm: bytes) -> bytes:
    """pilk 走文件；tencent 头供 QQ 兼容。"""
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp, "in.pcm")
        out = Path(tmp, "out.silk")
        raw.write_bytes(pcm)
        pilk.encode(str(raw), str(out), pcm_rate=24000, tencent=True)
        return out.read_bytes()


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
        audio_format: str = "silk",
        voices: list[dict[str, object]] | None = None,
        max_chars: int = 300,
    ) -> None:
        self._provider = provider
        self._model = model
        self._api_base = api_base
        self._api_key = api_key
        self._default = voice
        self._format = audio_format.lower()
        self._max = max_chars
        self._voices = [
            (str(v.get("id", "")), str(v.get("label", v.get("id", ""))))
            for v in voices or []
            if v.get("id")
        ] or [(voice, voice)]

    @property
    def mime(self) -> str:
        return MIME.get(self._format, "application/octet-stream")

    @property
    def ext(self) -> str:
        return "silk" if self._format == "silk" else self._format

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
        silk = self._format == "silk"
        audio = await aspeech(
            model=self._model,
            provider=self._provider,
            input=body,
            voice=self.resolve(voice_id),
            api_base=self._api_base,
            api_key=self._api_key,
            response_format="pcm" if silk else self._format,
        )
        if silk:
            audio = await asyncio.to_thread(_encode_silk, audio)
        return audio, len(body)
