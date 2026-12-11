# 未实现留痕清单（2026-12-10 第二轮复核）

方法：分三段全量 grep `docs/adr/` 里的"尚未实现/未实现/未做/未接/未建/待建/待定/留给/留待"
标记，逐条对照当前代码核实。历史更新节不重写，只在原处加一行指向本节；已落地的从"仍缺"
移出，仍缺的在此列清。本清单只记录事实与证据，不排期。

## 仍缺

1. **复合方程系数标定**（ADR-0005:463）——`DXKUMA_AFFECT_*` 静态 config 已就位、默认保守，
   [标定 playbook](calibration-playbook.md)、决策导出与回放工具链已建；缺真实部署数据与一次
   真实回放。
2. **真实语料检索质量趋势**（ADR-0009:468）——确定性回归样例集与趋势记录工具
   （`memory/trend.py`、`scripts/retrieval_trend.py`）已建，缺真实部署运行数据。
3. **向量库降级路径**（ADR-0009:428）——"向量必备"决策不变，需不需要降级路径仍待评估。
4. **periodic/即刻追问的独立解锁门槛**（ADR-0011:269）——tier-2 有独立门槛，这两条没有；
   是否补门槛还是改缩放覆盖范围待 grill。
5. **回指消解自报置信度无独立校验**（ADR-0016:153）——2026-12-11 起有自评置信度与
   "id 是否出现在可见上下文"的结构性浅校验（只观测），仍缺阈值标定与真实数据；追踪 issue #187。

## 刻意未覆盖（非缺口，等待触发）

- **主回合 profile 写入不过漂移守护**（ADR-0021:91-102）——`update_profile` 与 commit 里的
  facts 都是"用户明确陈述/纠正"的直接转录，与反思产出的推理类候选不同风险层级；ADR 明确
  "不要凭直觉预先覆盖，等真实偏离案例"。现状与这条裁定一致。`screen` 的实际调用点：
  反思 profile/skill、commit Knowledge、习得贴纸、跨平台拉取。
- **DeltaCompressor 不接 `MediaRef`**（ADR-0015:171）——媒体路由边界在 ADR-0028，刻意不碰。
- **决策快照不带跳过原因**（ADR-0017:112）——ADR 明写"非本决策必需"，按需再加。
- **生成回复事实一致性核查**（ADR-0021:87-89）——已评估否决，等真实投诉再开离线校验。
- **按难度自动路由模型**（ADR-0020:74）——越出委托分支，另开 grill。
- **部署可选追加安全段**（ADR-0022:55）——无需求不预设。
- **`/why` 记录 `search_memory`**（ADR-0031:65）——明写"按需加"。
- **poke 不撤销沉默窗口**（ADR-0030:127）——行为已定，只是还没开跟踪票。
- **等真实数据标定**：延迟曲线/三档 ceiling（ADR-0017:108-110）、距上次交互低阈与时段粒度
  （ADR-0018:82-84）、跨平台拉取触发频率（ADR-0027:90）。

## 已落地，历史"尚未实现"节已过时

| ADR | 事项 | 落地证据 |
| --- | --- | --- |
| 0003:81-94 | 文本格式化器 | `runner/speech.py`；2026-12-09 节 + 2026-12-10 显示模式 |
| 0005:319 | per-user 慢层 energy 有产出方 | `storage/affect.py:199,212` 传 `energy_delta` |
| 0007:43-45 | 冷启动门控收紧/自我介绍/召回解锁 | issue #112 更新节（紧随其后） |
| 0009:297-322 | occurred_at / 相对时间 / embedding 补扫 | 2026-12-08 节；`memory/relative_time.py`、`event.occurred_at` |
| 0009:348-360 | archive 接入召回 | 2026-12-08 节；`SqlMemory.archive_recall` |
| 0009:366-375 | tentative→confirmed 晋升通道 | 2026-12-08 节；`write_commit` 的 `promotion_count`/`auto_promoted` |
| 0012:174 | outcome 快照带 `send_failed` | `transaction.py` 的 `failed_keys` 集；`service.py` outcome payload |
| 0013:56 | `economic_hook` | `executor_sdk.py:151,1335`；`test_executor_relations.py:274` |
| 0014:145 | `InteractionEvent.is_bot` | `domain.py:51`；`adapters/interactions.py:70,85` |
| 0014:283-285 | 遥测分型有真实入口与消费 | `adapters/onebot12.py` `ambient_telemetry`；`entry_reactive._telemetry_tick`、`service.telemetry_tick` |
| 0015:173-181 | 日期临近触发 | `commit.py:81`、`trigger.py:21,46` |
| 0016:85-90 | 多指代列表化 | `EventEntry.resolved_subjects`、`_subjects`、`test_event_merges_multiple_resolved_subjects` |
| 0016:126 | relations 同类代词兜底 | `executor_sdk.py:891-893`、`commit_parse.py:104` |
| 0016:107-115 | event_id 旁挂引用 | 迁移 0024、`commit_memory` schema、快照 `（id=…）`；`test_event_stores_reference` |
| 0018:10,55 | 成长感（技能自改进复用查重合并） | `docs/adr/0006:108`、`reflection/skills.py` |
| 0019:66-71 | 工具调用超时上界 | `executor_sdk.py:119`、`wrap_tool(timeout_seconds=...)` |
| 0019:73-75 | 副作用工具 cancel 保护 | `executor_sdk.shielded` + `tests/test_side_effect_shield.py` |
| 0020:88-90 | 六成本池 | `storage/cost.py:13-21`（含 `delegate`） |
| 0020:113-114 | 委托任务落库 | `delegator.py:98`；`recovery.py:32` |
| 0020:123-125 | Callback 完成/取消竞态 | `Delegator` per-chat 锁；`test_cancel_during_completion_keeps_done` |
| 0025:67 | 即刻追问无 sleep 可测入口 | `_tick_path` + `test_entry.py::test_tick_path_selects_followup_and_skips_group_drive` |
| 0027:98 | 撤销同意不清理 `last_pulled_at` 的回归测试 | `test_pull.py::test_revoking_keeps_the_last_pull_time` |
| 0022:100-102 | facts 来源角色限定 | `executor_sdk.py:793` commit 指令 |
| 0023:13 | 交互注册表取代固定 kind | `adapters/interactions.py:16-45` |
| 0024:95 | 贴纸习得处置（issue #180） | `config.py:356-357`、`runner/sticker_learner.py:45-51` |
| 0026:30 | 输入状态消费点 | `service.py:209-217,325-332`、`memory/snapshot.py:95` |
| 0026:31-33 | presence 能力位接线 | `entry_reactive.py` `_on_notice` 按位拦截；`test_status_notices_honor_capability_bits` |
| 0028:142-145 | `MediaKind.file` 三处空白定案 | ADR-0028 2026-12-10 节；`MediaRef.name`、`media_line`、`test_route_media` |
| 0029:128 | `/why` 按 quote 归属渲染逐条结果 | `service.py:786-796`、`ops/explain.py:31-38` |
| 0030:44 | 交互出口不再另开 egress registry | `executor_sdk.py:728-783` |
| 0032:67-71 | 未接话内容过后即焚 | `service.py:805-810` ephemeral |
| 0034:29 | 测试白名单存储未就绪时 fail-closed | `entry_commands.py:59-67` |
| 0035:23 | `/forget` 删目录、30 天 prune | `entry_commands.py:115-116`、`runner/workspace.py:33-46` |

路径漂移：旧 ADR 引用的 `gating.py` 现为 `gating/pipeline.py`（另见 0016:160、0029:93、
0032:11,111）；0028:107-110 引用的 `multimodal.py`/`runtime_loop.py` 现为 `memory/media.py`、
`executor_sdk.py`。ADR-0004:122-127"能力抽象从未被第二平台检验"是风险不是缺口；
ADR-0006:275 所指 `gating.py:144` 的模块文档不实已随重写消失。
