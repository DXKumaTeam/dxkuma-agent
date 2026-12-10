# 门 3 验收：存在感

日期：2026-12-07。范围与结果记录；未完成项列出。

## 范围

三轴机械情感态（快 per-chat／慢 per-user+per-group、衰减、负性偏差、有界压缩、重复刺激衰减、
昼夜 nudge）、刺激极性与未回应升级写入、`/why` 决策快照、统一两级门（事件级一满分、周期评分、
情感调制阈值）、沉默预算（默认池与插嘴/环境信号低优先级池、渐进解锁缩放、冷启动事件下限）、已读延迟窗（scope 上限、
冷启动更紧上限）、打字节奏与 typing 能力门控、linger 延迟作业与发言撤销、冷启动（解锁单轴、
召回/关系注入与工具按阈值解锁、声明性提示）、覆盖判定与 unanswered 记录。

## 证据

| 项                       | 命令                                                  | 结果                                |
| ------------------------ | ----------------------------------------------------- | ----------------------------------- |
| 单测                     | `uv run pytest -m "not contract and not integration"` | 151 passed                          |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration`                        | 7 passed（含迁移往返、50 并发回合） |
| 契约（真 claude）        | `uv run pytest -m contract`                           | 11 passed                           |
| 迁移 0003 往返           | upgrade head → downgrade base                         | 通过（含旧库补列/唯一约束换名去重） |
| 压测                     | `test_fifty_concurrent_rounds`                        | 50 chat 全量 archived，无派发异常   |
| 静态                     | `uv run ruff check .`                                 | 通过                                |

## 已定行为

- 情感方程全部为无 IO 纯函数：负 valence 衰减慢于正、`(1-|x|)` 有界压缩（贴边保留 0.02 底线）、高位/低位反向冲击再乘锁定系数、重复标签同窗 ×0.3、
  快态向慢锚衰减、outcome 只动 dominance；群聊写群慢锚与发言者个人慢锚，私聊写对方个人慢锚。
- 未回应阶梯 1800/3600/7200 秒，到点施加负 delta 并推进 stage；任何人发言即清空该 chat 的
  unanswered（机械近似“有人应答”）。
- 统一门：事件级一恒过；周期分数 `0.6 + 0.1 followup + 0.3 familiarity`，阈值
  `0.5 − 0.2 dominance − 0.15 energy − 0.1 valence` 夹在 `[0.1, 0.9]`；预算容量/回填随
  `unlock_level` 从 0.3 连续放大；冷启动期事件预算不足时排空重试（floor），周期不设 floor。
- 已读延迟 `base*(1-energy)/2`，按 scope 封顶（私聊 6s／群聊 20s／冷启动 5s），批次就绪后、
  起回合前计时，期间新消息并入同一批次不重置倒计时。
- 打字：每段长度映射延迟（≥500ms 且能力可用时才发 typing），发送前执行；energy 由门控时的
  有效情感态透传。
- linger：发送成功且 `random < 0.15+0.35*(energy+1)/2` 时排一条可撤销延迟作业；同 chat 新发言
  先撤销；作业到点以 `periodic/slow_interrupt` 再走统一门，记录 `trigger_path`，走不到
  `dispatcher` 忙时留待下轮。窗口/概率随 energy 缩短/升高。
- 冷启动：`unlock < 0.25` 时快照挂声明性提示、召回不注入、`search_memory` 不注册；
  `unlock < 0.4` 时关系/边不注入；`lookup_relation` 恒注册（ADR-0008，不受解锁门控）。
- 紧张轴：`tension_updated_at` 存在时按 `DXKUMA_TENSION_HALF_LIFE_SECONDS`（默认 7 天）
  半衰惰性衰减后才渲染；无时间戳不衰减，写库仍是原值（ADR-0008）。
- 熟悉度：`last_familiarity_date` 存在时按 `DXKUMA_FAMILIARITY_HALF_LIFE_DAYS`（默认 90 天）
  半衰后再进门控/渲染；trust、affinity 不衰减（ADR-0008 2026-12-10 裁定）。
- 决策快照：门控结果（kind/path/affect/unlock/score/threshold/verdict/预算余量）与回合结果
  （addressed/skipped/sends/注入条目/命中意图）写 `decision`；敏感覆盖判定复用
  `quote_message_id`，无 quote 退化整批。
- 迁移 0003 为条件式加列/建表；0002 降级在重建 alias 唯一约束前去重旧跨 scope 同名行。

## 未完成

- linger 的“窗口内发言撤销”在本 harness 落为**发送后**撤销（回合内原子发送，无法在真正
  flush 前礼让）；与设计“发送前礼让”仍有语义差。
- linger 到点走全量快照，未实现 ADR-0029 的周期 light context。
- 决策快照与 `/why` 渲染已接（门 6 收尾：drift_veto／reflection_error／未知 kind 均有分支）。
- 情感态刺激极性消费方目前只有服务门控/延迟/打字；自我披露、兴趣门独立标量未接。
- 相对时间、真实 embedding、archive 召回、embedding 补扫仍未接（沿用门 1/2 开放项）。
- 真实 QQ 冒烟（typing/已读延迟窗无法在 nonebug 里验证真实平台时序）。

## 复核（2026-12-08）

- 沉默预算已分池：@/私聊走默认池，插句嘴与 tier-2 环境信号走 `interrupt` 池（ADR-0029/0032）。
- 当前证据：单测 264 passed、集成 7 passed、契约 15 passed（1 skip、1 xfail）；
  `ruff check`、`ruff format --check`、`ty check .` 全绿。
- linger 的发送前礼让语义差、linger 全量快照替代 light context、独立兴趣标量仍未接；
  其余开放项与真实 QQ 不变。

## 复核（2026-12-09，放行后异常/取消快照）

- `proceed` 快照在预算消费后、延迟/模型调用前写入：executor 异常照常收尾并写 `outcome`；
  取消时 `proceed` 留作最后一条，`/why` 不再指向上一次。去抖顶掉仍按预期取消由后次 flush 留痕。
- 覆盖：`tests/test_service.py::test_proceed_snapshot_survives_executor_crash`、
  `::test_proceed_snapshot_survives_cancelled_round`。
