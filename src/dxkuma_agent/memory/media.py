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
) -> tuple[list, bool, bool]:
    """返回 (原生附带媒体, 是否改用兜底模型, 是否有原生能力)。"""
    needed = {m.kind for m in media}
    if not media:
        return [], False, True
    if needed <= main_kinds:
        return list(media), False, True
    if fallback_model and needed <= fallback_kinds:
        return list(media), True, True
    chosen = [m for m in media if m.kind in main_kinds]
    return chosen, False, bool(chosen)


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
