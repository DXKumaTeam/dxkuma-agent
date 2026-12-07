"""反思与漂移判断提示词。"""

from __future__ import annotations


def batch_prompt(
    persona: str,
    chat_id: str,
    evidence: list[str],
    profiles: list[str],
    hit_rate: float | None,
) -> str:
    rate = "无数据" if hit_rate is None else f"{hit_rate:.2f}"
    return f"""你是离线反思器。根据弱反馈总结可执行教训，只输出 JSON。

人设：
{persona}

会话：{chat_id}
主动尝试命中率：{rate}
证据（结局与时间，旧→新）：
{chr(10).join(f"- {e}" for e in evidence) or "- 无"}

现有画像：
{chr(10).join(f"- {p}" for p in profiles) or "- 无"}

输出格式（最多 8 条，宁缺毋滥）：
{{"lessons":[
  {{"kind":"profile","key":"称呼","value":"这群人叫你老猫"}},
  {{"kind":"skill","name":"少用@全体","content":"这个群讨厌@全体，重要时才用"}},
  {{"kind":"offset","delta":0.02}}
]}}
只用 JSON，不要解释。"""


def judge_prompt(persona: str, kind: str, name: str, value: str) -> str:
    return f"""判断候选是否与人设基线冲突，只输出 JSON。

人设：
{persona}

候选（{kind}，{name or "offset"}）：
{value or "数值偏置"}

输出：{{"conflict": true|false, "reason": "一句话"}}
判断失败时宁可说冲突。"""
