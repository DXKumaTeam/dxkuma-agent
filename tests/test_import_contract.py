"""ADR-0001：核心模块不得依赖 nonebot 或适配器层。"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "dxkuma_agent"
ALLOWED_DIRS = {"adapters"}


def core_files() -> list[Path]:
    return [
        p
        for p in ROOT.rglob("*.py")
        if p.relative_to(ROOT).parts[0] not in ALLOWED_DIRS
        and not p.name.startswith("entry_")
    ]


def resolve_relative(path: Path, level: int, module: str | None) -> str:
    pkg = path.relative_to(ROOT).parent
    for _ in range(level - 1):
        pkg = pkg.parent
    parts = [*pkg.parts, *(module.split(".") if module else [])]
    return "dxkuma_agent." + ".".join(parts)


def test_core_is_platform_independent() -> None:
    violations: list[str] = []
    for path in core_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    names = [resolve_relative(path, node.level, node.module)]
                else:
                    names = [node.module or ""]
            else:
                continue
            for name in names:
                if name.startswith("nonebot") or name.startswith(
                    "dxkuma_agent.adapters"
                ):
                    violations.append(f"{path.relative_to(ROOT)}: {name}")
    assert not violations, "\n".join(violations)
