import pytest

from dxkuma_agent.runner.pipeline import Phase, Pipeline


def test_fixed_order() -> None:
    p = Pipeline()
    for phase in [Phase.ASSEMBLE, Phase.SDK, Phase.TOOLS, Phase.SENDS]:
        p.enter(phase)
    assert p.phase is Phase.SENDS


def test_no_rollback() -> None:
    p = Pipeline()
    p.enter(Phase.COMMIT)
    with pytest.raises(ValueError, match="回退"):
        p.enter(Phase.TOOLS)
