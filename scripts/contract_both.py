"""对 claude 与 reef 各跑一遍契约套件；二进制缺失则跳过并如实报告。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys


def run(binary: str) -> int:
    env = {**os.environ, "DXKUMA_CC_BIN": binary}
    print(f"== contract: {binary} ==")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-m", "contract"], env=env
    )
    return result.returncode


def main() -> int:
    candidates = [p for p in ("claude", "reef") if shutil.which(p)]
    if not candidates:
        print("claude / reef 都不在 PATH")
        return 1
    failed = [p for p in candidates if run(p) != 0]
    if failed:
        print("失败：", ", ".join(failed))
        return 1
    print("通过：", ", ".join(candidates))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
