import os
import shutil

import pytest

from dxkuma_agent.ops.model_probe import probe

BIN = os.environ.get("DXKUMA_CC_BIN") or shutil.which("claude")

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not BIN, reason="无可执行文件"),
]


async def test_main_model_up() -> None:
    state, ms = await probe(
        cc_bin=BIN or "claude",
        model=os.environ.get("DXKUMA_MODEL"),
        timeout_seconds=60.0,
    )
    assert state == "up"
    assert ms >= 0
