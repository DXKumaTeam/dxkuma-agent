"""人格侧语音文本格式化（确定性，不调模型）。

【…】心理独白与（…）动作表情都不说出口，合成前整段剔除；粗略配对的标记
在兜底路径里只去掉括号、保留内容。替换表修读音（mai→mai1）与错写
（滴蜡熊→迪拉熊），ASCII 键按词边界匹配，避免 mai 命中 maimai。
只作用于 TTS 输入，显示文本原样保留。
"""

from __future__ import annotations

import re

_INNER = re.compile(r"【[^【】]*】")
_ACTION = re.compile(r"（[^（）]*）")
_MARKER = re.compile(r"[【】（）]")
_SPACES = re.compile(r"[ \t]{2,}")


def _unspoken(text: str) -> str:
    inner = _INNER.sub("", text)
    action = _ACTION.sub("", inner)
    return _SPACES.sub(" ", _MARKER.sub("", action)).strip()


class SpeechFormatter:
    """按人格配置改写语音输入；无配置时只做括号剔除。"""

    def __init__(self, fixes: list[list[str]] | None = None) -> None:
        self._replacements: list[tuple[re.Pattern[str] | str, str]] = []
        for pair in fixes or []:
            if len(pair) != 2:
                continue
            key, to = str(pair[0]), str(pair[1])
            if not key:
                continue
            if key.isascii() and key.isalpha():
                pattern = rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])"
                self._replacements.append((re.compile(pattern), to))
            else:
                self._replacements.append((key, to))

    def render(self, text: str) -> str:
        spoken = _unspoken(text)
        if not spoken:
            spoken = _MARKER.sub("", text).strip()
        if not spoken:
            return text.strip()
        for pattern, to in self._replacements:
            if isinstance(pattern, re.Pattern):
                spoken = pattern.sub(to, spoken)
            else:
                spoken = spoken.replace(pattern, to)
        return spoken
