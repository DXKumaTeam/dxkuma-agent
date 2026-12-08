# ADR-0033 非生产环境默认 SQLite + sqlite-vec

> **本仓新增**（2026-12-08）。
> **定性**：新增；生产栈不变，只改非生产默认值。

## 背景

开发、单测、演示都要先起 Postgres 与 Qdrant：单测的 nonebug 会话 fixture 会跑完整 startup，
因此 CI 的普通单测 job 也被迫起两个服务、等健康、先跑迁移。多数单测根本不验证外部服务的
语义（各自用 SQLite 内存库或内存假件），只为 startup 能走通付出容器成本。

## 决策

`DXKUMA_ENV` 区分环境，默认 `dev`：

- **dev**：结构化库默认 `sqlite+aiosqlite:///data/dxkuma.db`，向量默认 sqlite-vec 的
  `data/dxkuma-vec.db`（`vec0` 虚表，cosine；payload 存旁表）。启动时自动 `create_all`
  与建虚表，无需 Alembic。SQLite 连接统一开 WAL、`busy_timeout`、`foreign_keys`。
  仍可显式设 `DXKUMA_PG_DSN`／`DXKUMA_QDRANT_URL` 单独切回某个外部服务。
- **prod**：`DXKUMA_ENV=prod` 时校验 `DXKUMA_PG_DSN` 必须是 PostgreSQL、且必须设
  `DXKUMA_QDRANT_URL`；缺一即启动失败，不做静默降级。迁移仍只走 Alembic（迁移链是 PG 方言）。

SQLite 与 sqlite-vec 依赖放在 dev 组；生产安装不带也无需它们（模块内延迟导入）。

## 拒绝了

- **所有环境统一 SQLite**：生产要跨进程并发、备份与迁移治理，PG/Qdrant 的既有投入和迁移链
  仍然值得保留。
- **dev 也强制外部服务**：正确但启动成本高，违背本地开箱即用；CI 单测也会继续为容器付费。
- **按连接可用性自动降级**：`DXKUMA_PG_DSN` 连不上就偷偷换 SQLite，排查时后端不确定；
  显式环境变量更可预期。
- **为 SQLite 维护第二套 Alembic 迁移**：非生产靠 `create_all` 就够，避免方言分支的迁移维护。

## 关系

- **更新** [ADR-0011](0011-technology-selection.md)：后端选型（PG+Qdrant）保留为生产默认，
  非生产默认改为 SQLite + sqlite-vec。
- 集成测试继续只跑 PG/Qdrant，并以 `DXKUMA_ENV=prod` 验证生产校验分支。

## 落点

- 模块：`config.py`, `storage/engine.py`, `memory/vectors.py`, `entry_reactive.py`
- 测试：`tests/test_vec_sqlite.py`
- 迁移门：0
