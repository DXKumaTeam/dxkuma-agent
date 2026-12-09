from datetime import datetime

import pytest

from dxkuma_agent.config import Settings
from dxkuma_agent.ops.health import Signal
from dxkuma_agent.ops.health_digest import digest, render

NOW = datetime(2026, 12, 9, 9, 30)


def sig(name: str, value: float, *, on: bool) -> Signal:
    return Signal(name, value, 5, on, "说明")


def test_no_triggered_means_no_digest() -> None:
    assert digest([sig("a", 1, on=False)], NOW) is None


def test_only_triggered_kept_with_local_date() -> None:
    body = digest(
        [sig("a", 1, on=False), sig("b", 7, on=True), sig("c", 0.8, on=True)], NOW
    )
    assert body is not None
    assert body["date"] == "2026-12-09"
    assert [s["name"] for s in body["signals"]] == ["b", "c"]


def test_render_empty_and_rows() -> None:
    assert "还没有" in render([])
    text = render(
        [
            {
                "ts": NOW,
                "payload": {
                    "date": "2026-12-09",
                    "signals": [{"name": "b", "value": 7}],
                },
            }
        ]
    )
    assert "2026-12-09：b=7" in text


def test_render_tolerates_missing_value() -> None:
    text = render([{"payload": {"date": "x", "signals": [{"name": "b"}]}}])
    assert "b=0" in text


@pytest.mark.parametrize("hour", [-1, 24])
def test_digest_hour_validated(hour: int) -> None:
    with pytest.raises(ValueError, match="DIGEST_HOUR"):
        Settings(health_digest_hour=hour).validate()


def test_digest_interval_validated() -> None:
    with pytest.raises(ValueError, match="INTERVAL"):
        Settings(health_digest_interval_seconds=0).validate()
