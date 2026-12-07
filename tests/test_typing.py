from dxkuma_agent.presence.typing import segment_delay_ms, split_text


def test_split_sentence_and_hard() -> None:
    assert split_text("你好。在吗！") == ["你好。", "在吗！"]
    parts = split_text("x" * 130)
    assert [len(p) for p in parts] == [60, 60, 10]
    assert split_text("") == []


def test_delay_bounds_and_energy() -> None:
    fast = segment_delay_ms(10, energy=1, rng=lambda: 0.5)
    slow = segment_delay_ms(10, energy=-1, rng=lambda: 0.5)
    assert slow > fast
    assert segment_delay_ms(10_000, energy=1) <= 6000
    assert segment_delay_ms(0, energy=0, rng=lambda: 0) == 312
