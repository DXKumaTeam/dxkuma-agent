# 门 5 验收（进行中）：反思 offset 骨架

日期：2026-12-07。已交付切片与未完成项记录；本门其余能力（漂移守护/委托/跨平台/贴纸/多模态/
LLM 反思）尚未开始。

## 范围

proactivity offset 的有界容器（floor −0.2／ceiling +0.3）、不对称步长（落空 +0.04、landed
−0.02）、朝零衰减、hit-rate 纯函数、per-chat 持久化与驱逐、周期门注入、结局两路接线
（真人回复 = landed，跟进窗无回应 = fell_flat）、决策快照记录 offset、`/why` 私聊人话渲染
（最近一次决策快照与覆盖结果）。

## 证据

| 项 | 命令 | 结果 |
|---|---|---|
| 单测 | `uv run pytest -m "not contract and not integration"` | 166 passed |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration` | 7 passed（含迁移 0005 往返） |
| 契约（真 claude） | `uv run pytest -m contract` | 11 passed（本切片未改执行器） |
| 迁移 0005 往返 | upgrade head → downgrade base | 通过 |
| 静态 | `uv run ruff check .` | 通过 |

## 已定行为

- offset 只加在周期触发的阈值上（`base + offset`），事件触发仍走级一满分直通。
- landed 减小 offset（更敢说，步长小），落空/烦增大 offset（更安静，步长大）——噪声坍缩是主风险。
- offset 夹在静态 `[floor, ceiling]`；无信号时按每小时 0.01 向零松弛，衰减按 drive 循环间隔
  连续折算。
- 结局只在主动尝试上产生：真人发言把最近未结尝试记 landed；主动发送短窗无人应答记 fell_flat。
  fell_flat 同时施加 −0.05 快态 delta，landed 同时全量重置重连冷却。
- hit-rate 已提供纯函数（landed / 三类结局计数），供后续 LLM 反思与 `/why_query` 使用。
- `/why` 只读最近一条快照：静默/通过渲染 trigger_path、得分/阈值/offset、情感态；outcome 渲染
  发出数与 addressed/skipped；群聊不发（私聊专属），无记录如实说明。

## 未完成

- LLM 反思闭环本身：批量弱反馈、教训生成、写 profile/skill（含漂移守护否决）、可回溯可撤销。
- hit-rate 尚未参与除逐次 offset 外的聚合裁决（如把 rate 直接折算为批量步长）。
- 漂移守护、深挖委托、跨平台拉取、贴纸、多模态、`/cost`、`/why_query`。
- 真实 QQ 冒烟。
