"""SDK 子进程的公共 CLI 参数。

`no-session-persistence` 让 CLI 不往 `~/.claude/projects/*.jsonl` 落会话转录：
上下文靠 PG 里的 archive/audit 复盘，代码也从不 resume。
"""

from __future__ import annotations

BASE_EXTRA_ARGS: dict[str, str | None] = {
    "permission-prompts": "none",
    "no-session-persistence": None,
}
