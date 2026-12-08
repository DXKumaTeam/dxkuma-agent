"""媒体段提取（适配器已完成解析，此处只做形状判断）。"""

from __future__ import annotations

from typing import Any

STICKER_TYPES = {"mface", "face"}


def sticker_refs(segments: list[dict[str, Any]]) -> list[str]:
    refs = []
    for seg in segments:
        if seg.get("type") not in STICKER_TYPES:
            continue
        data = seg.get("data") or {}
        ref = data.get("url") or data.get("file") or data.get("id")
        if ref:
            refs.append(str(ref))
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
