"""情感态快照文本。"""

from __future__ import annotations

from dxkuma_agent.memory.affect import AffectState


def _word(value: float, low: str, mid: str, high: str) -> str:
    return low if value <= -0.3 else high if value >= 0.3 else mid


def render_affective_state(st: AffectState) -> str:
    return (
        "当前心情："
        + _word(st.valence, "低落", "平静", "不错")
        + "，"
        + _word(st.energy, "懒", "一般", "有精神")
        + "，"
        + _word(st.dominance, "拘谨", "自然", "主动")
    )
