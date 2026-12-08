"""媒体段提取（适配器已完成解析，此处只做形状判断）。"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

STICKER_TYPES = {"mface", "face"}


@dataclass(frozen=True, slots=True)
class StickerRef:
    key: str
    url: str | None = None
    data_base64: str | None = None
    mime_type: str = "image/png"


def sticker_refs(segments: list[dict[str, Any]]) -> list[StickerRef]:
    refs = []
    for seg in segments:
        if seg.get("type") not in STICKER_TYPES:
            continue
        data = seg.get("data") or {}
        url = data.get("url")
        file = str(data.get("file") or "")
        raw_b64 = data.get("base64")
        if not raw_b64 and file.startswith("base64://"):
            raw_b64 = file.removeprefix("base64://")
        b64 = str(raw_b64) if raw_b64 else None
        http = None
        if url and str(url).startswith(("http://", "https://")):
            http = str(url)
        key = http or (file or None) or (data.get("id") and str(data["id"]))
        if b64:
            key = key or "b64:" + hashlib.sha1(b64.encode()).hexdigest()[:16]
        if not key:
            continue
        refs.append(
            StickerRef(
                key=str(key),
                url=http,
                data_base64=b64,
                mime_type=str(data.get("mime_type") or "image/png"),
            )
        )
    return refs


def route(
    media: list,
    main_kinds: set[str],
    fallbacks: list[tuple[str, set[str]]],
) -> tuple[list, list[tuple[Any, str]], list]:
    """逐条 kind 路由：返回 (原生附带, [(需兜底描述, 模型)], 只能文本占位)。

    底物（Claude Code / Messages API）只吃文本与图像，因此只有 image 可能原生或描述，
    fallbacks 按声明顺序取第一个支持该 kind 的模型。
    """
    native: list = []
    describe: list[tuple[Any, str]] = []
    placeholder: list = []
    for m in media:
        if m.kind != "image":
            placeholder.append(m)
        elif m.kind in main_kinds:
            native.append(m)
        else:
            model = next((name for name, kinds in fallbacks if m.kind in kinds), None)
            if model:
                describe.append((m, model))
            else:
                placeholder.append(m)
    return native, describe, placeholder


def media_lines(segments: list[dict[str, Any]]) -> list[str]:
    lines = []
    for seg in segments:
        kind = seg.get("type")
        data = seg.get("data") or {}
        url = data.get("url") or data.get("file")
        if kind == "image" and url:
            lines.append(f"[图片] {url}")
        elif kind == "record" and url:
            lines.append(f"[语音] {url}")
        elif kind == "video" and url:
            lines.append(f"[视频] {url}")
        elif kind in STICKER_TYPES and data.get("summary"):
            lines.append(f"[贴纸] {data['summary']}")
    return lines
