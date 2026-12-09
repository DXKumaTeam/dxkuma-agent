"""ADR-0022：安全基线的反虚构语义与最前位置。"""

from dxkuma_agent.persona.security_baseline import SECURITY_BASELINE
from dxkuma_agent.reflection.prompt import judge_prompt
from dxkuma_agent.runner.context import build_system_prompt


def test_baseline_forbids_fabricated_identity_facts() -> None:
    assert "不编造" in SECURITY_BASELINE
    assert "年龄" in SECURITY_BASELINE and "生日" in SECURITY_BASELINE
    assert "当前所在地" in SECURITY_BASELINE and "正在做的事" in SECURITY_BASELINE


def test_baseline_is_assembled_first() -> None:
    prompt = build_system_prompt("猫娘")
    assert prompt.startswith("【安全基线】")
    assert prompt.index(SECURITY_BASELINE) < prompt.index("猫娘")


def test_judge_prompt_carries_baseline_and_batch() -> None:
    prompt = judge_prompt(
        "猫娘",
        [("profile", "称呼", "老猫"), ("knowledge", "生日", "3月1日")],
        known=["称呼：老猫"],
        provenance="用户发言",
    )
    assert SECURITY_BASELINE in prompt
    assert "候选数：2" in prompt
    assert "称呼：老猫" in prompt and "生日" in prompt
    assert "fabricated" in prompt and "当前所在地" in prompt
