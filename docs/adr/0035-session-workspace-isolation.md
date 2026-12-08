# ADR-0035 会话级工作目录隔离

> **定性**：新增（重建版）。
> **底物**：Claude Agent SDK 回合、nonebot、沙盒设置由 SDK 交给 Claude Code。

## 背景

所有回合此前都在进程 cwd 里跑。多个 chat 并发时共用同一目录：A 群让模型写的 `out.txt`、
克隆的仓库、临时脚本，B 群能原样看到甚至覆盖；`/forget` 只清库不碰文件。ADR-0001 已把
"场合＝chat，上下文彼此隔离"写进产品基线，文件系统却是唯一没被拉进这条边界的介质。
同时 ADR-0002/gate0 的沙盒只做配置 fail-closed，没有给沙盒一个稳定的写入边界：SDK 的
filesystem 沙盒以 cwd 为准，cwd 是进程目录时边界等于没有。

## 决策

- **一个 chat 一个工作目录**：`DXKUMA_WORKSPACE_ROOT`（默认 `data/workspaces`）下按
  `sha256(str(chat))[:24]` 建目录，目录内写 `chat` 标记文件便于排查。回合、深挖委托、
  跨平台拉取三处带文件工具的 SDK 调用，cwd 一律指向该 chat 的目录。
- **sha256 而不是可读名**：平台原生 id 可能含冒号、斜杠、Unicode 或超长；哈希定长、免转义、
  不会路径穿越。可读性由 `chat` 标记文件补。
- **沙盒边界跟随 cwd**：沙盒开启时写入被限制在 chat 目录，不同 chat 不再互相覆盖。
  `setting_sources=[]` 保持不读 `~/.claude`、项目 CLAUDE.md。
- **生命周期跟会话数据走**：`/forget` 删目录；30 天清理按目录 mtime 一并 prune。
- **可关闭**：`DXKUMA_WORKSPACE_ISOLATION=0` 回退进程 cwd（老部署/宿主已自行隔离时）。
  启用隔离但根为空视为配置错误。

## 拒绝了

- **可读目录名（`platform/scope/native`）**：调试直观，但要处理非法字符、长度与大小写
  冲突，收益不抵标记文件。
- **真 chroot / 容器 per chat**：隔离最彻底，但每 chat 起进程的启动成本、镜像与清理
  复杂度远超当前"防串写"需求；SDK 沙盒路径机制也不支持 per-chat 路径白名单。
- **复制仓库进每个 workspace**：模型通常只需要空目录写文件；需要读仓时仍可用绝对路径，
  复制会引入同步问题。
- **按 chat 隔离环境变量**：目前没有 per-chat 密钥需求，进程 env 全共享。

## 边界

- 不是 chroot：绝对路径读（含本仓源码）仍可达，目标是隔离**写入与相对路径**。
- 外部 MCP server、技能库是进程级共享，不随 chat 分目录。
- 无工具、无 cwd 依赖的反思/漂移调用（`tools=[]`）不切目录。

## 落点

- 模块：`runner/workspace.py`；接入 `executor_sdk`、`delegator.sdk_runner`、`puller`
- 测试：`tests/test_workspace.py`、`tests/test_config.py`
- 文档：`design.md` 沙盒条、`README`/`.env.example`
