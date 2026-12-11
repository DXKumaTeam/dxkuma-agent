"""入站段文本/媒体行的唯一定义（未登记段丢弃，ADR-0030）。"""

from __future__ import annotations

from typing import Any

STICKER_TYPES = {"mface", "face"}

SEGMENT_TEXT: dict[str, str] = {
    "text": "",
    "mention": "@{name}",
    "face": "[表情]",
    "image": "[图片]",
    "voice": "[语音]",
    "file": "[文件]",
}


def _data(seg: dict[str, Any]) -> dict[str, Any]:
    return seg.get("data") or {}


def file_label(name: object) -> str:
    return f"[文件 {name}]" if name else "[文件]"


def text_of(seg: dict[str, Any]) -> str:
    kind = seg.get("type", "")
    template = SEGMENT_TEXT.get(kind)
    if template is None:
        return ""
    data = _data(seg)
    if kind == "text":
        return str(data.get("text", ""))
    if kind == "file" and data.get("name"):
        return file_label(data["name"])
    return template.format(name=data.get("name", data.get("id", "")))


def media_line(seg: dict[str, Any]) -> str | None:
    kind = seg.get("type")
    data = _data(seg)
    url = data.get("url") or data.get("file")
    if kind == "image" and url:
        return f"[图片] {url}"
    if kind == "record" and url:
        return f"[语音] {url}"
    if kind == "video" and url:
        return f"[视频] {url}"
    if kind in STICKER_TYPES and data.get("summary"):
        return f"[贴纸] {data['summary']}"
    if kind == "file" and url:
        return f"{file_label(data.get('name'))} {url}"
    return None
