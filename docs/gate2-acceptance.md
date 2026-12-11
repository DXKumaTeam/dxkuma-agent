# 门 2 验收：记忆全量

日期：2026-12-07。范围与结果记录；未完成项列出。

## 范围

commit 事务落库（事件/画像/关系/知识/别名/intent/action、回指 fail-closed、敏感粘性）、
四因子召回与可见性、画像/关系/近期事件/sent/召回/触发注入快照、遗忘曲线、
`search_memory`、`lookup_relation`、`update_profile`、原文分条 archive、`/forget` 与 30 天清理。

## 证据

| 项                       | 命令                                                  | 结果                                                    |
| ------------------------ | ----------------------------------------------------- | ------------------------------------------------------- |
| 单测                     | `uv run pytest -m "not contract and not integration"` | 105 passed                                              |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration`                        | 6 passed（含 commit→向量→召回、敏感过滤、archive 落点） |
| 契约（真 claude）        | `uv run pytest -m contract`                           | 11 passed                                               |
| 迁移 0002 往返           | upgrade head → downgrade base                         | 通过（含旧库补列/回填）                                 |
| 静态                     | `uv run ruff check .`                                 | 通过                                                    |

## 已定行为

- `resolved_subject` 二元 fail-closed：fact/relation 任一侧未解析整条丢弃；event 部分填仍写。
  代词黑名单直接视为未解析；结构化 id 优先。
- 回指推断可带模型自评置信度 0-1；commit 时记 `anaphora_inferred` 审计，含 `unverified`
  （解析 id 不在本批发送人/mention 或近 1 天可见事件参与者里）与 `min_confidence`，
  只观测不拦写。覆盖：`tests/test_executor_relations.py::test_commit_audits_inferred_subjects`。
- 敏感 fail-closed：缺失 category 视为敏感、类目键硬覆盖、upsert 粘性；查询侧敏感事件只在本
  source chat 或该用户私聊可见。
- 四因子纯函数、默认权重 0.3/0.3/0.4/0.0、1 天半衰期、负 valence 时 mood 项 ×0.3；
  Qdrant 只作候选，PG 行与纯函数可见性复核后才计分。
- 画像自然遗忘曲线（`updated_at` 锚、加法、importance=None 恒保留、默认阈值 0 关闭）。
- Knowledge 关键词匹配、交集合并（并集/取大/敏感粘性）；lore 同引擎；每轮上限 5。
- Knowledge/lore 条目可选 `date`（ISO 日期）；命中窗口 `±DXKUMA_KNOWLEDGE_DATE_WINDOW_DAYS`
  （默认 3，0 关闭）内无需关键词也注入触发块；与关键词命中同条目去重，不驱动情感态。
- 别名来源：sender_name（chat scope；私聊另写 user scope）与“称呼/名字/昵称”类画像。
- 关系边带 `knowing` 与 sensitivity/category（类目硬覆盖），注入只取 `knowing=true` 且过
  知情-gate；`lookup_relation` 手查同 gate，但 `knowing=false` 边也返回供判断。
- `search_memory` 尾截断 200 字、pool 20，返回 content/time/importance；异常不抛穿。
- archive 一条一点、无 sensitive/source_ctx 字段；连续写失败 3 次后熔断并留 PG 原文。
- 按键 upsert 一律走 `storage.upsert`（affect/presence/archive/skills 的残留手写已收口）。
- 请求事务（ADR-0013 ①层）：`commit_memory` 负载与工具期 `update_profile` 队列共用同一 DB 事务，
  画像排在其后覆盖同轮派生事实；任一步失败整段回滚，回合转 degraded 且跳过 embedding/archive。
  事务只包持久写阶段，不跨模型往返。覆盖：`tests/test_request_transaction.py`。
- embedding 模型标记（ADR-0011 同维度换模型）：`event`/`archive` 存 `embed_model`，补扫把未嵌入或
  模型不符的行按批重嵌；维度变化仍须重建 collection。健康探针 `embedding_model_stale` 报警积压。
  覆盖：`tests/test_sweep.py::test_sweep_reembeds_old_model_but_skips_current`、`tests/test_health.py::test_embedding_model_stale_signal`。

## 未完成

- 真实 embedding 服务仍未接入（沿用门 1 开放项）。
- 冷启动渐进解锁属门 3，已接：`unlock < 0.25` 时 `search_memory` 不注册（复核见文末）。
- 相对时间（“上周三”）未解析，`occurred_at` 只看模型显式值。
- archive 产出方仅回合末，未接 SDK `PreCompact`；archive 未接入召回。
- embedding 积压只留 `embedded=false`，补扫作业未写。
- `update_profile` 的可变尾部只体现在工具结果，未单独插 system 消息。
- 真实 QQ 冒烟。

## 复核（2026-12-08）

- 撤回旧说法：`search_memory` 并非始终可见，`unlock < 0.25` 时不注册（见门 3 已定行为）。
- 当前证据：单测 264 passed、集成 7 passed、契约 15 passed（1 skip、1 xfail）；
  `ruff check`、`ruff format --check`、`ty check .` 全绿。
- 真实 embedding、archive 召回、embedding 补扫、相对时间仍未接；真实 QQ 仍开放。

## 复核（2026-12-09，日期临近触发）

- 落地 ADR-0015 2026-07-10 更新节：`trigger.match` 增 `now`/`window_days`，条目 `date` 落在
  窗口内即注入；`commit_parse` 解析 ISO `date`（坏值→None）；写入合并保留旧日期；
  commit 工具 schema 增可选 `date`。窗口归静态 config 层，默认 3 天。
- 新增覆盖：`tests/test_snapshot.py`（近/远/窗口关闭/关键词+日期去重）、
  `tests/test_context.py::test_parse_knowledge_date`。

## 复核（2026-12-09，检索 eval set）

- `tests/eval/retrieval_cases.json` 8 例确定性排序/可见性回归；`memory/eval.py` 用既有
  `score`/`visible` 跑 recall@3/MRR，`scripts/eval_retrieval.py` 可手动跑。
- 不含 embedding 语义质量（relevance 为常量），真实语料趋势仍开放。
