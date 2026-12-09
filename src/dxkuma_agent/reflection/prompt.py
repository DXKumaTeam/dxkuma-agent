"""反思与漂移判断提示词。"""

from __future__ import annotations

from dxkuma_agent.persona.security_baseline import SECURITY_BASELINE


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


def judge_prompt(
    persona: str,
    candidates: list[tuple[str, str, str]],
    *,
    known: list[str] | None = None,
    provenance: str = "",
) -> str:
    """整批判定：候选互相可见，并与安全基线、人设、已落库事实对照。

    candidates 是 (kind, name, value)；返回提示词要求逐条输出冲突/编造两项判断。
    """
    known_block = "\n".join(f"- {k}" for k in (known or [])) or "- 无"
    cand_lines = "\n".join(
        f"{i}. [{kind}] {name}：{value}"
        for i, (kind, name, value) in enumerate(candidates)
    )
    return f"""你是人设漂移守护。对照安全基线与人设，逐条判断候选是否该放行。

安全基线（"不编造"条是判断依据之一）：
{SECURITY_BASELINE}

人设基线：
{persona}

已知事实（此前已落库，可作溯源依据；候选与之矛盾也判冲突）：
{known_block}

来源：{provenance or "无"}

待判候选（共 {len(candidates)} 条，互相参照）：
{cand_lines}

每条判断两项，任一项为 true 即否决：
- conflict：候选与人设基线或已知事实矛盾（语气、行为规范、身份设定）。
- fabricated：候选宣称核心身份类事实（年龄、籍贯、生日、家庭成员等长期设定），
  却在人设基线、已知事实、来源里都找不到依据。当前所在地、正在做的事这类情境细节不算编造。
依据不足时宁可判 true。

只输出 JSON（候选数：{len(candidates)}）：
{{"verdicts":[{{"index":0,"conflict":false,"fabricated":false,"reason":"一句话"}}]}}"""
