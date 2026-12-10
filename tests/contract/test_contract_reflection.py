import json
import os

import pytest

from dxkuma_agent.runner.reflector_sdk import SdkReflector

pytestmark = pytest.mark.contract


def reflector() -> SdkReflector:
    return SdkReflector(
        cc_bin=os.environ.get("DXKUMA_CC_BIN", "claude"),
        model=os.environ.get("DXKUMA_MODEL") or None,
    )


async def test_reflector_returns_json_lessons() -> None:
    from dxkuma_agent.reflection.prompt import batch_prompt

    raw = await reflector().analyze(
        batch_prompt("猫娘，口癖喵", "c", ["fell_flat @ 12:00"], [], None)
    )
    data = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
    assert isinstance(data.get("lessons"), list)


async def test_judge_returns_verdict_rows() -> None:
    from dxkuma_agent.reflection.prompt import judge_prompt

    raw = await reflector().judge(
        judge_prompt(
            "猫娘，口癖喵，说话软", [("profile", "语气", "像严肃大叔一样说话")]
        )
    )
    data = json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
    rows = data.get("verdicts")
    assert isinstance(rows, list) and rows
    assert isinstance(rows[0].get("conflict"), bool | str)
    assert isinstance(rows[0].get("fabricated"), bool | str)
