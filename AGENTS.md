# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## 项目

**PodTranscribe** 是一个 agent 无关的播客转写 + 总结 skill：给定播客链接（RSS / Apple Podcasts；小宇宙后续隔离支持），下载音频 -> 生成逐字稿 -> 按类别模板生成总结请求，由宿主 agent 或 runner 完成最终总结。最终目标还包括订阅某播客、定时自动处理新单集。

仓库根目录**就是** skill 根目录。skill 由 `SKILL.md`（薄指引）+ Python 包组成；运行时数据、venv、模型缓存都必须放在仓库外（默认 `~/Podcasts/` 与 `~/.cache/podtranscribe/`）。

**当前状态：Plan 1 MVP 已实现。** 已有 RSS/Apple 下载、faster-whisper 转写、`interactive-agent` 总结请求包、`complete-summary` 标记完成，当前单测基线为 66 passed + 1 skipped。Plan 2-4（订阅调度 / 长逐字稿分块 + 多 backend / 小宇宙 + runners + 开源包装）尚未完成。权威设计见 [docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md](docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md)；Plan 2 当前计划见 [docs/superpowers/plans/2026-07-10-podtranscribe-subscriptions-scheduling.md](docs/superpowers/plans/2026-07-10-podtranscribe-subscriptions-scheduling.md)。动手实现前先读相关设计/计划。

## 通用编码规则

- **先思考，后编码**：需求模糊时列出所有合理理解，不擅自猜测；多种方案优先选择更简单的。
- **极简优先**：只用最少代码解决当前问题，不提前预留未来功能，不做多余抽象。
- **外科手术式修改**：只改必需的代码行，不顺手优化、不批量格式化、不重构正常代码。
- **项目规范优先**：严格跟随现有代码风格，禁止吞异常、静默失败、隐藏报错。
- **正确优先、简洁优先、可控优先**：不臆测、不冗余、不瞎改、不糊弄。

## 架构（全局）

**混合执行模型**：
- **交互式**：agent 跑 CLI 的 `process` 或分步命令，读取生成的 `summary_request.md`，自己写 `summary.md`，再跑 `complete-summary`。
- **后台/订阅**：后续由 `check` 做检测 + 下载 + 转写 + prepare-summary；配 runner 时自动总结，没配 runner 时留下 pending 任务。不要把后台总结硬绑定到 Codex 或 Claude。

**可插拔 adapter**——两个扩展点；加平台或引擎 = 加一个 adapter，不动核心：
- `src/podtranscribe/sources/`：下载 adapter。当前已实现 `rss`、`apple`；`xiaoyuzhou` 必须隔离、尽力而为。
- `src/podtranscribe/transcribers/`：转写 backend。当前仅实现 `faster-whisper`；mlx-whisper、WhisperX、OpenAI API、阿里云 Paraformer 后续补。
- `src/podtranscribe/runners/`：LLM runner。当前只有 `interactive-agent` 行为；`openai-api`、`custom-command`、`claude-cli` 后续补，`codex-cli` 不作 v1 强承诺。

**skill 目录 vs. 数据目录**——仓库只放代码、模板、配置*模板*。所有运行时输出（音频、逐字稿、总结、订阅、manifest）都进可配置的 `data_dir`（默认 `~/Podcasts/`），不要把运行时数据写进仓库。venv 放 `~/.cache/podtranscribe/venv`，不要放在 iCloud 同步目录里的仓库内。

**`manifest.json` 是去重的唯一真相源。** key = `<平台>:<播客id>:<单集guid>`。当前 Plan 1 只记录阶段 `status/error`；Plan 2 必须补 `started_at/finished_at/retries`，并支撑订阅失败重试、排查和续跑。对已完成总结的单集再跑应跳过，除非后续显式实现 `--force`。

**模板是可编辑文件，不是代码。** 当前模板位于 `src/podtranscribe/templates/`，Plan 1 只有 `investment-finance` / `novel` / `general`。最终版本需要补齐设计文档中的 10 类；不要把类别和字数硬编码进业务逻辑。

## CLI 命令面

入口是 console script `podtranscribe = podtranscribe.cli:main`，实现文件是 `src/podtranscribe/cli.py`。

当前已实现命令：`process`、`download`、`transcribe`、`prepare-summary`、`summarize`、`complete-summary`。

Plan 2 待实现命令：`subscribe add|list|remove`、`check`、`install-scheduler`。Plan 3/4 再补 `install`、更多 backend、更多 runner、小宇宙、完整开源包装。

交互式标准流程：
1. `podtranscribe process <url> --config <cfg>`
2. 读取输出目录里的 `summary_request.md`
3. 写入同目录 `summary.md`
4. `podtranscribe complete-summary <episode_dir> --config <cfg>`

## 构建与测试

- 开发安装：`python -m pip install -e ".[dev]"`；真实本地转写再加 `.[faster]` 或 `.[dev,faster]`。
- 推荐 venv：`~/.cache/podtranscribe/venv`，不要在仓库内创建或依赖 `.venv`。
- 跑单测：`python -m pytest -q`
- 含真实 RSS 集成测试：`RUN_INTEGRATION=1 python -m pytest -q`
- 当前已验证基线：66 passed + 1 skipped。

## 关键约定/不变式

- **小宇宙 adapter 是最高风险组件。** 必须保持隔离：它挂了绝不能影响 Apple/RSS，且要可替换。实现第一任务是验证小宇宙是否提供公开 RSS（若有，走 RSS adapter 求稳）。
- 当前代码只真正支持 faster-whisper。`config.default_backend` 暂时不能假装支持其它 backend；要么实现 registry，要么明确拒绝未实现 backend。
- API backend 缺 key 时必须明确报错指向 config，不要静默降级成其它结果。
- 订阅基线 = `subscribe add` 时当前最新单集；之后只处理更新的。空基线、last_seen 丢失、失败短 retry、并发写 subscriptions 都要按 Plan 2 处理。
- `subscriptions.yaml` 和 `manifest.json` 都需要原子写；涉及 read-modify-write 时必须把完整 RMW 包进锁。
- `SKILL.md` 要保持薄，只放 agent 执行流程；README 面向人类和 GitHub。
- 用户当前分工：Cloud Code 负责实施，Codex 负责审核。除非用户明确要求修改，否则 Codex 应以审查、验证、指出问题为主。

## 风险与待办

- Plan 2：订阅与调度、manifest 时间/重试字段、scheduler 安装/卸载。
- Plan 3：长逐字稿 map-reduce 分块、多 backend registry、安装器。
- Plan 4：小宇宙 spike/adapter、OpenAI/custom-command/Claude runner、`agents/openai.yaml`、`platform/generic-system-prompt.md`、`LICENSE`、10 类模板。
- 小宇宙非官方 API 可能变 -> 用 adapter 隔离 + 降级，spike 失败则明确标记暂不支持。
- WhisperX 说话人分离依赖 pyannote，需 HuggingFace token + 接受模型条款，安装器必须引导。
