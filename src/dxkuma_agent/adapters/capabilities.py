"""适配器能力声明与降级。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CapabilitySet:
    typing: bool = False
    recall: bool = False
    self_recall: bool = False
    edit: bool = False
    sticker: bool = False
    voice: bool = False
    quote: bool = False
    profile_like: bool = False
    read_online_status: bool = False
    read_typing_status: bool = False
    file: bool = False

    def edit_or_resend(self) -> bool:
        """有原生 edit 才走 edit；否则撤回重发。"""
        return self.edit


# 逐能力降级：能力为假时的替代动作。
FALLBACK = {
    "typing": "省略",
    "recall": "不联动",
    "self_recall": "不撤回",
    "edit": "撤回重发",
    "sticker": "文本",
    "voice": "文本",
    "quote": "裸发",
    "profile_like": "不点赞",
    "read_online_status": "不感知",
    "read_typing_status": "不感知",
    "file": "截断+提示",
}
