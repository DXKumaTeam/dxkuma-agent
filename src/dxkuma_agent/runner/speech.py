"""人格侧文本格式化（确定性，不调模型）。

【…】心理独白与（…）动作表情都属于"没说出口"的内容：语音合成前整段剔除
（`render`），可选地也从显示文本剔除（`render_display`，默认关闭，见
`DXKUMA_SPEECH_DISPLAY`）。粗略配对的标记在兜底路径里只去掉括号、保留内容。
替换表修读音（mai→mai1）与错写（滴蜡熊→迪拉熊），ASCII 键按词边界匹配，
避免 mai 命中 maimai；替换只作用于语音合成文本。
"""

from __future__ import annotations

import re

_INNER = re.compile(r"【[^【】]*】")
_ACTION = re.compile(r"（[^（）]*）")
_MARKER = re.compile(r"[【】（）]")
_SPACES = re.compile(r"[ \t]{2,}")

DISPLAY_MODES = frozenset({"raw", "strip"})


def _unspoken(text: str) -> str:
    inner = _INNER.sub("", text)
    action = _ACTION.sub("", inner)
    return _SPACES.sub(" ", _MARKER.sub("", action)).strip()


class SpeechFormatter:
    """按人格配置改写语音输入；显示侧只用括号语义。"""

    def __init__(self, fixes: list[list[str]] | None = None) -> None:
        self._replacements: list[tuple[re.Pattern[str] | str, str]] = []
        for index, pair in enumerate(fixes or []):
            if not isinstance(pair, list | tuple) or len(pair) != 2:
                raise ValueError(f"DXKUMA_SPEECH_FIXES[{index}] 须是二元组")
            key, to = str(pair[0]), str(pair[1])
            if not key:
                raise ValueError(f"DXKUMA_SPEECH_FIXES[{index}] 原词为空")
            if key.isascii() and key.isalpha():
                pattern = rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])"
                self._replacements.append((re.compile(pattern), to))
            else:
                self._replacements.append((key, to))

    @staticmethod
    def _clean(text: str) -> str:
        spoken = _unspoken(text)
        if not spoken:
            spoken = _MARKER.sub("", text).strip()
        return spoken

    def render(self, text: str) -> str:
        """TTS 输入：剔除不朗读内容并应用读音/错写替换。"""
        spoken = self._clean(text)
        if not spoken:
            return text.strip()
        for pattern, to in self._replacements:
            if isinstance(pattern, re.Pattern):
                spoken = pattern.sub(to, spoken)
            else:
                spoken = spoken.replace(pattern, to)
        return spoken

    def render_display(self, text: str) -> str:
        """显示输入：只做括号语义，保留读音/口癖原样。"""
        return self._clean(text) or text.strip()
