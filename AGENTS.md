# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## 项目

**PodTranscribe** 是一个 agent 无关的播客转写 + 总结 skill：给定播客链接（RSS / Apple Podcasts；小宇宙当前 graceful unsupported），下载音频 -> 生成逐字稿 -> 按类别模板生成总结请求，由宿主 agent 或 runner 完成最终总结。项目也支持订阅某播客、定时自动处理新单集。

仓库根目录**就是** skill 根目录。skill 由 `SKILL.md`（薄指引）+ Python 包组成；运行时数据、venv、模型缓存都必须放在仓库外（默认 `~/Podcasts/` 与 `~/.cache/podtranscribe/`）。

**当前状态：Plan 1-4 基本实现。** 已有 RSS/Apple 下载、faster-whisper + mlx-whisper + OpenAI API 转写、长逐字稿 map-reduce 分块、订阅与定时调度、`interactive-agent` / `openai-api` / `custom-command` / `claude-cli` 四类 summary runner、11 类模板、小宇宙明确不支持提示、开源打包文件（LICENSE / agents / platform）。当前本地验证基线为 187 passed + 2 skipped，skill 校验通过。权威设计见 [docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md](docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md)。动手实现前先读相关设计/计划和当前代码，避免沿用过期计划状态。

## 通用编码规则

- **先思考，后编码**：需求模糊时列出所有合理理解，不擅自猜测；多种方案优先选择更简单的。
- **极简优先**：只用最少代码解决当前问题，不提前预留未来功能，不做多余抽象。
- **外科手术式修改**：只改必需的代码行，不顺手优化、不批量格式化、不重构正常代码。
- **项目规范优先**：严格跟随现有代码风格，禁止吞异常、静默失败、隐藏报错。
- **正确优先、简洁优先、可控优先**：不臆测、不冗余、不瞎改、不糊弄。

## 架构（全局）

**混合执行模型**：
- **交互式**：agent 跑 CLI 的 `process` 或分步命令，读取生成的 `summary_request.md`，自己写 `summary.md`，再跑 `complete-summary`。
- **后台/订阅**：`check` 做检测 + 下载 + 转写 + prepare-summary；配 runner 时自动总结，没配 runner 时留下 pending 任务。不要把后台总结硬绑定到 Codex 或 Claude。

**可插拔 adapter**——两个扩展点；加平台或引擎 = 加一个 adapter，不动核心：
- `src/podtranscribe/sources/`：下载 adapter。当前已实现 `rss`、`apple`；`xiaoyuzhou` 已隔离为明确 unsupported adapter，不能影响 RSS/Apple。
- `src/podtranscribe/transcribers/`：转写 backend。当前 registry 已注册 `faster-whisper`、`mlx-whisper`、`openai-api`。`aliyun` 类保留为实验性实现，但因普通 CLI 流程传本地文件、DashScope 需要公开 HTTPS URL，当前不注册进 `TRANSCRIBERS`。
- `src/podtranscribe/runners/`：LLM runner。当前 registry 已注册 `interactive-agent`、`openai-api`、`custom-command`、`claude-cli`。`codex-cli` 不作 v1 强承诺。

**skill 目录 vs. 数据目录**——仓库只放代码、模板、配置*模板*。所有运行时输出（音频、逐字稿、总结、订阅、manifest）都进可配置的 `data_dir`（默认 `~/Podcasts/`），不要把运行时数据写进仓库。venv 放 `~/.cache/podtranscribe/venv`，不要放在 iCloud 同步目录里的仓库内。

**`manifest.json` 是去重的唯一真相源。** key = `<平台>:<播客id>:<单集guid>`。阶段状态记录 `status/error/started_at/finished_at/retries`，支撑订阅失败重试、排查和续跑。对已完成总结的单集再跑应跳过，除非后续显式实现 `--force`。auto-runner 生成 `summary.md` 后必须把 `summary` 阶段标记为 `succeeded`。

**模板是可编辑文件，不是代码。** 当前模板位于 `src/podtranscribe/templates/`，包含 11 类：investment-finance / novel / business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle / general。不要把类别和字数硬编码进业务逻辑。

## CLI 命令面

入口是 console script `podtranscribe = podtranscribe.cli:main`，实现文件是 `src/podtranscribe/cli.py`。

当前已实现命令：`process`、`download`、`transcribe`、`prepare-summary`、`summarize`、`complete-summary`、`subscribe add|list|remove`、`check`、`install-scheduler`、`uninstall-scheduler`、`install`。

交互式标准流程：
1. `podtranscribe process <url> --config <cfg>`
2. 读取输出目录里的 `summary_request.md`
3. 写入同目录 `summary.md`
4. `podtranscribe complete-summary <episode_dir> --config <cfg>`

auto-runner 标准流程：
1. 在 config 中设置 `runner: openai-api`、`custom-command` 或 `claude-cli`
2. `podtranscribe process <url> --config <cfg>`
3. CLI 自动调用 runner 写入 `summary.md`，并更新 manifest summary 阶段为 `succeeded`

## 构建与测试

- 开发安装：`python -m pip install -e ".[dev]"`；真实本地转写再加 `.[faster]` 或 `.[dev,faster]`。
- 推荐 venv：`~/.cache/podtranscribe/venv`，不要在仓库内创建或依赖 `.venv`。
- 跑单测：`python -m pytest -q`
- 含真实 RSS 集成测试：`RUN_INTEGRATION=1 python -m pytest -q`
- 当前已验证基线：187 passed + 2 skipped。
- skill 校验：`python /Users/vincent/.codex/skills/.system/skill-creator/scripts/quick_validate.py /Users/vincent/Documents/PodTranscribe`

## 关键约定/不变式

- **小宇宙 adapter 是最高风险组件。** 目前 spike 结论是本次测试环境未发现公开可用 RSS；当前实现必须保持 graceful unsupported，且它挂了绝不能影响 Apple/RSS。
- 当前代码支持 `faster-whisper`、`mlx-whisper`、`openai-api` 三个已注册 backend。`config.default_backend` 必须是已注册的 backend 名。阿里云 Paraformer 类保留但不注册；除非补上公开 HTTPS URL / 上传链路，否则不要把 `aliyun` 暴露为普通 CLI backend。
- API backend 缺 key 时必须明确报错指向 config，不要静默降级成其它结果。
- 订阅基线 = `subscribe add` 时当前最新单集；之后只处理更新的。空基线、last_seen 丢失、失败短 retry、并发写 subscriptions 都要按 Plan 2 处理。
- `subscriptions.yaml` 和 `manifest.json` 都需要原子写；涉及 read-modify-write 时必须把完整 RMW 包进锁。
- `SKILL.md` 要保持薄，只放 agent 执行流程；README 面向人类和 GitHub。
- 用户当前分工：Cloud Code 负责实施，Codex 负责审核。除非用户明确要求修改，否则 Codex 应以审查、验证、指出问题为主。`AGENTS.md` 是 Codex 侧指导文件，由 Codex 负责维护。

## 风险与待办

- `platform/generic-system-prompt.md` 仍需和 `SKILL.md` 同步首次安装指引，避免 command not found 后继续提示运行 `podtranscribe install`。
- `CLAUDE.md` 是 Cloud Code 侧指导文件；若与当前代码不一致，应让 Cloud Code 同步，Codex 不默认维护。
- `src/podtranscribe/sources/xiaoyuzhou.py` 的注释和错误文案应与 spike 文档保持同样谨慎口径：本次测试环境未发现公开可用 RSS，当前暂不支持小宇宙原生链接。
- 阿里云 Paraformer 若要成为正式 backend，需先实现或明确配置公开 HTTPS URL / OSS 上传链路，再注册进 `TRANSCRIBERS`。
- WhisperX 说话人分离依赖 pyannote，需 HuggingFace token + 接受模型条款，安装器必须引导。
