# 门 0 验收记录

> 2026-12-07。环境：Windows Server 2025、Python 3.15.2、PostgreSQL 19.0、Qdrant 1.20.3。

## 结果

| 项                     | 命令                                                      | 结果                            |
| ---------------------- | --------------------------------------------------------- | ------------------------------- |
| 单测                   | `pytest -m "not contract and not integration"`            | 35 passed                       |
| 集成（真实 PG/Qdrant） | `pytest -m integration`                                   | 2 passed                        |
| 契约（真实 claude）    | `pytest -m contract`                                      | 9 passed                        |
| lint/format            | `ruff check .` / `ruff format --check .`                  | 干净                            |
| 迁移                   | `alembic upgrade head` → `\dt` → `alembic downgrade base` | 当时 18 表建立/拆除（现 38 表） |
| 入口                   | nonebug 投递 `PrivateMessageEvent`                        | matcher 收到并归一化            |
| import-contract        | `tests/test_import_contract.py`                           | 核心零 nonebot/适配器 import    |

## 门 0 清单对照

- [x] 仓与 CI（单测、集成服务、手动契约 job）
- [x] Alembic schema（当时 18 表，现 38 表）与真实 Postgres 往返
- [x] OneBot 12 归一化适配器边界
- [x] 回合状态机、两层刹车、commit 校验、sent log、审计
- [x] 分发器单飞/防抖/并发/队列与墙钟收尾
- [x] reef 契约 §7 九项（权限拆两条）
- [x] Qdrant 两 collection、维度冻结

## 未覆盖

- **真实 QQ 冒烟**：无机器人账号，暂以 nonebug 入口冒烟替代；清单已备
  [`smoke-real-platform.md`](smoke-real-platform.md)，首个接入时按清单执行并回填。
- **reef 本体**：尚无可执行文件，契约只对 `claude` 跑过；reef 实现后必须双跑。
- **沙盒 fail-closed**：Windows 上只验证状态上报；Linux 容器内需复验 `failIfUnavailable`。

门 0 结论：骨架验收通过，可进反应式链路；上述三项在进入生产前关闭。

## 复核（2026-12-08）

- 当前证据：`uv run python -m pytest -m "not contract and not integration"` 264 passed；
  集成 7 passed；契约 15 passed、1 skipped、1 xfail（视觉网关超时记录）；`ruff check`、
  `ruff format --check`、`ty check .` 全绿。
- CI 单测 job 已不再起 PG/Qdrant：开发与单测后端默认 SQLite + sqlite-vec（ADR-0033）；
  集成 job 仍用真实 PG/Qdrant 并以 `DXKUMA_ENV=prod` 校验生产分支。
- 未覆盖三项不变：真实 QQ、reef 本体、Linux 沙盒实测。
