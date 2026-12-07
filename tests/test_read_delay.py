import ast
from pathlib import Path

from dxkuma_agent.presence.read_delay import delay_for_energy, read_delay


def test_formula() -> None:
    assert delay_for_energy(-1, 30) == 30
    assert delay_for_energy(0, 30) == 15
    assert delay_for_energy(1, 30) == 0


def test_ceiling() -> None:
    assert read_delay(-1, base_seconds=30, ceiling_seconds=6) == 6
    assert read_delay(1, base_seconds=30, ceiling_seconds=6) == 0


def test_module_reads_no_clock() -> None:
    src = Path("src/dxkuma_agent/presence/read_delay.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    assert not any(
        isinstance(n, ast.Import) and any(a.name == "datetime" for a in n.names)
        for n in tree.body
    )
    assert ".now(" not in src and ".utcnow(" not in src
