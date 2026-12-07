from dxkuma_agent.presence.cold_start import (
    cold_start_notice,
    is_cold_start,
    level,
    recall_unlocked,
    relations_unlocked,
)


def test_monotone_and_cap() -> None:
    assert level(events=0, facts=0, senders=0) == 0.0
    mid = level(events=15, facts=6, senders=3)
    assert 0 < mid < 1
    assert round(level(events=30, facts=12, senders=6), 6) == 1.0
    assert level(events=0, facts=0, senders=0, previous=mid) == mid


def test_gates() -> None:
    assert is_cold_start(0.1)
    assert not recall_unlocked(0.2)
    assert recall_unlocked(0.25)
    assert not relations_unlocked(0.39)
    assert relations_unlocked(0.4)
    assert "新" in cold_start_notice()
