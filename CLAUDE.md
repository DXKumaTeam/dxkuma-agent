# dxkuma-agent

以 arise 的行为规格重建的 nonebot2 harness；Claude Code 可执行文件为运行底物。

## Agent skills

### Issue tracker

Issues 走本仓 GitHub Issues，统一用 `gh` CLI。见 `docs/agents/issue-tracker.md`。

### Triage labels

沿用五个规范标签（needs-triage / needs-info / ready-for-agent / ready-for-human / wontfix）。见 `docs/agents/triage-labels.md`。

### Domain docs

单上下文：根 `GLOSSARY.md` 与 `docs/adr/`。见 `docs/agents/domain.md`。
