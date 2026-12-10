from dxkuma_agent.presence.resource import (
    HostResourceProbe,
    ResourceSample,
    energy_delta,
    pressure,
)


def sample(cpu: float, memory: float) -> ResourceSample:
    return ResourceSample(pressure(cpu, memory), cpu, memory)


def test_pressure_weights_and_clamps() -> None:
    assert pressure(0.0, 0.0) == 0.0
    assert pressure(1.0, 1.0) == 1.0
    assert pressure(0.5, 0.5) == 0.5
    assert pressure(0.5, 0.0) == 0.3
    assert pressure(2.0, 0.0) == 1.0
    assert pressure(-1.0, 0.0) == 0.0


def test_energy_delta_only_pushes_down() -> None:
    assert energy_delta(sample(0.2, 0.2)) == 0.0
    assert energy_delta(sample(1.0, 1.0)) == -0.1
    assert energy_delta(sample(0.75, 0.75), baseline=0.5, scale=0.4) == -0.1


async def test_probe_caches_within_interval() -> None:
    ticks = [0.0]
    calls = []

    def reader() -> ResourceSample:
        calls.append(1)
        return sample(0.9, 0.9)

    probe = HostResourceProbe(
        interval_seconds=30, reader=reader, clock=lambda: ticks[0]
    )
    first = await probe.sample()
    assert first is not None and first.pressure > 0.8
    ticks[0] = 10.0
    assert await probe.sample() is first
    assert len(calls) == 1
    ticks[0] = 31.0
    await probe.sample()
    assert len(calls) == 2


async def test_probe_failure_is_cached_as_none() -> None:
    ticks = [0.0]
    calls = []

    def reader() -> ResourceSample:
        calls.append(1)
        raise RuntimeError("no psutil")

    probe = HostResourceProbe(
        interval_seconds=30, reader=reader, clock=lambda: ticks[0]
    )
    assert await probe.sample() is None
    assert await probe.sample() is None
    assert len(calls) == 1
