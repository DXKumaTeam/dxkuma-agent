# 未实现留痕清单（2026-12-10 复核）

方法：全量 grep `docs/adr/` 里的"尚未实现/未实现/未做/未接"等标记，逐条对照当前代码核实。
历史更新节不重写，只在原处加一行指向本节；已落地的从"仍缺"移出，仍缺的在此列清。
本清单只记录事实与证据，不排期。

## 仍缺

1. **复合方程系数标定**（ADR-0005:445）——`DXKUMA_AFFECT_*` 静态 config 已就位、默认保守，
   [标定 playbook](calibration-playbook.md)、决策导出与回放工具链已建；缺真实部署数据与一次
   真实回放。
2. **真实语料检索质量趋势**（ADR-0009:457）——确定性回归样例集与趋势记录工具
   （`memory/trend.py`、`scripts/retrieval_trend.py`）已建，缺真实部署运行数据。

## 刻意未覆盖（非缺口，等待触发）

- **主回合 profile 写入不过漂移守护**（ADR-0021:91-102）——`update_profile` 与 commit 里的
  facts 都是"用户明确陈述/纠正"的直接转录，与反思产出的推理类候选不同风险层级；ADR 明确
  "不要凭直觉预先覆盖，等真实偏离案例"。现状与这条裁定一致。`screen` 的实际调用点：
  反思 profile/skill、commit Knowledge、习得贴纸、跨平台拉取。

## 已落地，历史"尚未实现"节已过时

| ADR | 事项 | 落地证据 |
| --- | --- | --- |
| 0003:81-94 | 文本格式化器 | `runner/speech.py`；2026-12-09 节 + 2026-12-10 显示模式 |
| 0007:43-45 | 冷启动门控收紧/自我介绍/召回解锁 | issue #112 更新节（紧随其后） |
| 0009:297-322 | occurred_at / 相对时间 / embedding 补扫 | 2026-12-08 节；`memory/relative_time.py`、`event.occurred_at` |
| 0009:348-360 | archive 接入召回 | 2026-12-08 节；`SqlMemory.archive_recall` |
| 0009:366-375 | tentative→confirmed 晋升通道 | 2026-12-08 节；`write_commit` 的 `promotion_count`/`auto_promoted` |
| 0005:390-398 | 资源态口径与 energy 数据源 | ADR-0005 2026-12-10 节；`presence/resource.py`、ambient beat 接线 |
| 0006:356 | 技能向量查重合并 | 2026-12-09 节；`reflection/skills.py::SkillWriter`、`_skill_candidates` |
| 0008:206-208 | tension 自然衰减读侧 | `memory/relationship.py::decayed_tension`、`SqlMemory.axes` |
| 0008:285-289 | 三轴衰减裁定 | ADR-0008 2026-12-10 节；`decayed_familiarity`（familiarity 折，trust/affinity 不折） |
| 0010:123-129 | 决策快照表、`/why`、`/why_query` | `ops/explain.py`、`ops/why_query.py`、`entry_commands.py` |
| 0010:391-394 | 健康度信号层 | `ops/health.py`（`Signal`、`/diagnose`） |
| 0010:395-399 | prompt cache 命中率遥测 | `runner/sdk_text.py::usage_split`（cache_read/cache_creation）、round 列 |
| 0011:288-294 | 同维度换模型滚动重嵌 | 2026-12-09 节（`embed_model`，迁移 0022） |
| 0012:204-210 | `self_recall`/`edit` 决策快照 | `executor_sdk.py` 两工具内的 `decision()` 调用 |
| 0013:101-104 | 请求级单一 DB 事务 | `service.py:818` 的 `db.transaction()` 包住整段写入 |
| 0015:173-181 | 日期临近触发 | `memory/trigger.py::_near`、`KnowledgeEntry.date` |

另：ADR-0004:76 的 `probe()` 是措辞问题（静态能力集，非缺口），已有订正节；ADR-0004:122-127
的"能力抽象从未被第二平台检验"是风险不是缺口。
