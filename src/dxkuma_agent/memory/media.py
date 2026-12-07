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
    fallback_model: str | None,
    fallback_kinds: set[str],
) -> tuple[list, list, list]:
    """逐条 kind 路由：返回 (原生附带, 需兜底描述, 只能文本占位)。"""
    native: list = []
    describe: list = []
    placeholder: list = []
    for m in media:
        if m.kind in main_kinds:
            native.append(m)
        elif fallback_model and m.kind in fallback_kinds:
            describe.append(m)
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
