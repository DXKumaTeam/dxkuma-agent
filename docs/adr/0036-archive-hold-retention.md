# ADR-0036 迁入历史按会话版本钉住回收

> **定性**：新增。
> **底物**：PG `archive` / `archive_hold`、每日清理、迁移脚本。

## 背景

旧库迁入的 5 万余条消息 `created_at` 取迁移时刻时，30 天保留期会在上线 30 天后把整批
历史一次性删掉；把全局 `DXKUMA_RETENTION_DAYS` 调大又会连带所有新记忆都不回收。
需要的是"只钉住迁入库存，且某个会话真正复活后允许它正常老化"。

## 决策

- `archive` 增 `hold_version`，`archive_hold` 存每个会话**当前**的保护版本。
- 迁入行写入时打上该会话当时版本的副本；清理只跳过
  `hold_version = archive_hold.version` 的过期行。
- 会话一旦重新活跃（有新轮次写入 archive），`write_archive` 换一个新版本；旧迁入行
  版本对不上，从此刻起按 `created_at`（迁移时刻）+ 保留期正常过期。
- `/forget` 一并删 `archive_hold`，清完再迁不会残留。

## 拒绝了的

- **全局调大保留期**：简单，但新记忆也一起变长期，磁盘与召回噪声都涨。
- **给迁入行永久豁免**：不活跃会话的表会无限长；而且无法回答"什么时候可以放"。
- **按会话打布尔 hold**：释放时得批量改行；版本比较只改一行，幂等且没有回填。
- **在清理时按会话最近消息时间判断**：需要额外聚合，且活跃会话的新消息会让旧行
  一直被动续命，与"正常老化"目标相反。

## 边界

- 只对迁入行生效：普通行 `hold_version` 为空，照旧按 `created_at` 回收。
- 保护不是无限：会话复活即解锁；从不复活的会话其迁入历史一直保留，由人工
  `/forget` 或后续迁移清理。
- 版本只用于回收，不参与召回、排序或上下文组装。

## 落点

- 模块：`storage/archive.py`（`bump_hold`、`write_archive`）、`storage/cleanup.py`、
  `scripts/migrate_old_context.py`
- 迁移：`0025_archive_hold`
- 测试：`tests/test_archive.py`（钉住、解锁、忘记）
- 校验：`scripts/verify_archive_hold.py`（只读）
- 文档：`docs/migrate-old-context.md`、`docs/deploy-production.md`
