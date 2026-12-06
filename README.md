# dxkuma-agent

以复生的行为规格重建的 nonebot2 harness，Claude Agent SDK 的回合为运行底物。

- **设计**：[`docs/design.md`](docs/design.md)（验收基准）
- **ADR**：[`docs/adr/README.md`](docs/adr/README.md)（保留 16／改形 13／重写 1／作废 2）
- **可执行契约（reef）**：[`docs/contract-cli.md`](docs/contract-cli.md)
- **状态**：v1 未完成；当前在门 0（骨架）

## 开发

```bash
uv sync
uv run pytest
uv run ruff check .
```

契约测试需要真实 `claude` 可执行文件：`uv run pytest -m contract`。

## 环境

- Python 3.15
- 外置 Postgres／Qdrant
- `DXKUMA_CC_BIN` 指向可执行文件（默认 `claude`）
- 运行时 `ANTHROPIC_BASE_URL`／`apiKeyHelper`

## 许可

AGPL-3.0-or-later。行为规格移植自复生（同许可）。
