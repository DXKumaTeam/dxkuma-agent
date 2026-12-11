# 迁旧 langgraph 上下文库（一次性）

旧实现（`other/agent_impl_old`）把对话历史存在 LangGraph checkpoint 库里，
只有 `checkpoints` / `checkpoint_blobs` / `checkpoint_writes` 和一格 store 画像。
本仓的迁移工具只搬**对话历史**进当前的 `archive` / `sent` / `alias`：

- 旧 XML 消息一律转成当前合法文本格式（纯文本、`[图片]`、`[贴纸] 描述`、`[表情]`、
  `@名字`、`[文件 x]`、`[语音]`、`[视频]`、`（引用 某人：…）`），不保留 XML。
- 一条 HumanMessage 里压了多条 `<message>` 的，按条拆成多条 archive 行。
- 摘要消息（`lc_source=summarization` 或正文以「以下是截至目前的对话摘要」开头）丢弃。
- 只有 `<message/>` 没有正文的心跳事件丢弃。
- 那一格 store 画像（`user_profiles.*`）**不迁**，事实交给现有记忆流程。
- 线程 id `123.g` / `123.p` 映射为 `onebot12:group:123` / `onebot12:private:123`；
  其它形态跳过并计入 `bad_thread`。
- 消息内时间转 UTC（旧库是 Asia/Shanghai），缺失时退回 checkpoint 时间，写进 `occurred_at`。
- 迁入行打 `hold_version`，并在 `archive_hold` 记下该会话的当前版本；清理跳过版本
  仍相等的过期行，所以未活跃会话的迁入历史不会被 30 天回收（ADR-0036）。
- 会话一旦有新的轮次归档，版本被换掉，旧迁入行从那时起按 `created_at`（迁移时刻）
  + 保留期正常过期；即"复活后再保留一个保留期"。
- 迁入行 `embedded=false`、`embed_model=''`，交给现有 embedding 补扫。

## 前置

1. 源库以 custom 格式 dump，恢复到一个独立库：

   ```sh
   createdb dxkuma_oldctx
   pg_restore --no-owner --no-privileges -j 4 -d dxkuma_oldctx db_dxkuma_context_*.sql
   ```

2. 目标库已迁到最新 schema（`alembic upgrade head`）。脚本只写表，不建表。

## 运行

默认 dry-run，只打印统计：

```sh
OLD_PG_DSN='postgresql://user:pass@host/dxkuma_oldctx' \
DXKUMA_PG_DSN='postgresql://user:pass@host/dxkuma' \
uv run python scripts/migrate_old_context.py
```

确认统计后加 `--apply` 真写；`--since` / `--until`（ISO 时间）可截取区间。
目标 DSN 写 `postgresql://` 即可，脚本自动换成 asyncpg 驱动。

幂等：archive/sent 的主键由旧消息 id 派生 uuid5，重复运行 `on conflict do nothing`；
alias 按 `(scope, scope_id, alias)` upsert。同一批数据重跑不会翻倍。

## 校验

```sql
select role, count(*) from archive group by role;
-- 不应再有旧标签；正文里合法的 <（markdown/比较符）不算
select count(*) from archive
 where content like '%<message%' or content like '%<image%' or content like '%<callback%';
-- 只应剩 json 卡片 URL 里的 &# 参数
select count(*) from archive where content like '%&#%';
select count(*) from archive where chat_id !~ '^onebot12:(group|private):[0-9]+$'; -- 应为 0
select count(*) from archive where hold_version is null;   -- 应为 0（迁入行都该钉住）
select count(*) from archive_hold;                          -- 应等于涉及的会话数
select count(*) from sent;
```

或跑只读检查（退出码非 0 即异常）：

```sh
uv run python scripts/verify_archive_hold.py --target "$DXKUMA_PG_DSN"
```

统计里的 `empty` 是心跳/无正文消息，`summary` 是摘要，`bad_blob` 是解码失败，
都不入库。
