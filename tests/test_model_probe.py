from dxkuma_agent.ops.model_probe import probe


async def test_skipped_without_model() -> None:
    assert await probe(cc_bin="claude", model=None) == ("skipped", 0)


async def test_down_with_bad_binary(tmp_path) -> None:
    state, ms = await probe(
        cc_bin=str(tmp_path / "nope"), model="m", timeout_seconds=5.0
    )
    assert state == "down"
    assert ms >= 0
