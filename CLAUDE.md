# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目

**PodTranscribe** 是一个 **agent 无关** 的 skill：给定播客链接（小宇宙 / Apple Podcasts），下载音频 -> 生成逐字稿（本地 + API 多种方案）-> 按类别用模板总结。还支持订阅某播客、定时自动处理新单集。

仓库根目录**就是** skill 根目录。skill 由 `SKILL.md`（薄指引）+ Python 脚本组成；运行时数据、venv、模型缓存都在仓库外（见下文）。**不绑定 Claude**：总结由可配置的 LLM runner 完成，Claude / Codex / 直接 API / 自定义命令都只是可选 runner。任何能跑 shell 命令 + 读写文件的 agent 平台（含国产平台如 Coze/Dify/扣子）都能用；每个平台一份薄入口文件（`SKILL.md` / `AGENTS.md` / `agents/openai.yaml` / `platform/generic-system-prompt.md`），加平台不改代码。

**状态：Plan 1-4 全部完成。** RSS/Apple 下载 + faster-whisper/mlx-whisper/openai-api/aliyun 转写 + 长逐字稿分块(map-reduce) + 订阅/调度 + 4 个 runner（interactive-agent/openai-api/custom-command/claude-cli）+ 10 类模板 + 小宇宙 graceful unsupported + 开源打包（LICENSE/agents/platform/），180 测试过、真实冒烟通过。权威设计见 [spec v4](docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md)；计划见 [Plan 1](docs/superpowers/plans/2026-07-10-podtranscribe-mvp-pipeline.md) / [Plan 2](docs/superpowers/plans/2026-07-10-podtranscribe-subscriptions-scheduling.md) / [Plan 3](docs/superpowers/plans/2026-07-10-podtranscribe-chunking-backends.md) / [Plan 4](docs/superpowers/plans/2026-07-10-podtranscribe-plan4-runners-templates-packaging.md)。构建/测试见下文。

## 通用编码规则

- **先思考，后编码**：需求模糊时列出所有合理理解，不擅自猜测；多种方案优先选择更简单的。
- **极简优先**：只用最少代码解决当前问题，不提前预留未来功能，不做多余抽象。
- **外科手术式修改**：只改必需的代码行，不顺手优化、不批量格式化、不重构正常代码。
- **项目规范优先**：严格跟随现有代码风格，禁止吞异常、静默失败、隐藏报错。
- **正确优先、简洁优先、可控优先**：不臆测、不冗余、不瞎改、不糊弄。

## 架构（全局）

**核心原则**：核心 CLI 不绑定 LLM--默认做下载、转写、生成"总结请求包"（`summary_request`），不强依赖任何 agent；配了 runner 时可由 runner 完成最终总结。没配 runner 时只产出"待总结任务"（`summary_status=pending`），**绝不报假完成**。

**LLM runner 抽象**（解耦 Claude 的关键）：runner 接口极简 `run(prompt)->str`，分块/汇总编排由 CLI 做。5 个 runner：`interactive-agent`（交互式时宿主 agent 自己当 runner）、`claude-cli`、`codex-cli`、`openai-api`、`custom-command`。**v1 优先级**：必做 = `interactive-agent` / `openai-api` / `custom-command`；可选 = `claude-cli`；待确认 = `codex-cli`（不作 v1 强承诺）。`scripts/runners/` 每个一个文件，可插拔。

**混合执行模型**：
- 交互式（agent 内）：agent 跑 `download` + `transcribe` + `prepare-summary`，然后自己当 runner 套模板写总结（无外部进程、无额外 key）。
- 后台/订阅：`check` 做 检测 + 下载 + 转写 + prepare-summary（不耗 LLM），配了 runner 就 summarize，没配就留 pending。

**总结流水线**（解决长逐字稿超上下文 + 可恢复）：`prepare-summary` 按模板生成请求包，逐字稿过长则按说话人/时间边界切块 map-reduce（`summary_request/` 目录）；`summary_status` 状态机 `pending/running/succeeded/failed`，failed 可重试。

**可插拔 adapter**（加平台/引擎 = 加 adapter，不动核心）：
- `scripts/sources/`：`rss`（主力）、`apple`（经 iTunes Lookup API 换 RSS）、`xiaoyuzhou`（隔离、best-effort，见风险）。
- `scripts/transcribers/`：faster-whisper、mlx-whisper、WhisperX、OpenAI API、阿里云 Paraformer。

**skill 目录 vs. 数据目录**：仓库只放代码、模板、配置模板。运行时输出进 `data_dir`（默认 `~/Podcasts/`）；venv 和模型缓存放 `cache_dir`（默认 `~/.cache/podtranscribe`）。三者都 gitignore，不进仓库。

**`manifest.json` 是去重唯一真相源**，版本化 schema：`schema_version`、单集元信息（feed/guid/enclosure/published_at）、每阶段状态（status/时间/error/retries）、溯源（backend/model/template_version/runner）、哈希（transcript/summary）。**原子写**（tmp+rename）+ **文件锁**（flock `manifest.lock`）防定时任务重叠。

**调度**：只装**一个固定频率**任务（默认每小时跑 `check`）；每个订阅的真正频率写在 `subscriptions.yaml` 的 `interval` + `next_check_at`，`check` 只处理到期订阅。一个调度器管多个不同频率。

**模板是可编辑文件，不是代码**：`templates/_meta.yaml` 列 10 类（英文 slug + 中文展示名 + 字数 + 判类 prompt）；`templates/<slug>.md` 是各 prompt 模板。**文件名用英文 slug**（跨系统安全），中文展示名只在 `_meta.yaml`。绝不硬编码类别。

## CLI 命令面

入口 `scripts/podtranscribe.py`（子命令）：`process`、`download`、`transcribe`、`prepare-summary`、`summarize`、`subscribe add|list|remove`、`check`、`install [--extra X]`、`install-scheduler`。完整表见 spec §3。

`install` 用 `pyproject.toml` extras 拆分，默认只装 core。安装时让用户选 **API / 本地 / 两者**，本地**按平台只装一个引擎**（macOS->mlx-whisper，Linux->faster-whisper），不批量装；WhisperX 仅在要说话人分离时才装。venv 在 `cache_dir` 不进仓库；模型下到可配 `model_cache_dir`；每个装了的 backend 跑 smoke test。API backend 缺 key -> 明确报错，**不静默降级**。

## 构建与测试

- 开发安装：`pip install -e ".[dev]"`（核心 + 测试依赖；真实转写加 `,faster`）
- 跑全部单测：`pytest -v`（无网络，66 passed + 1 skipped）
- 跑单个测试：`pytest tests/path/test_x.py::test_name -v`
- 含真实 RSS 集成测试：`RUN_INTEGRATION=1 pytest -v`

> 本机注意：项目在 `~/Documents`（iCloud 同步），venv 必须放 iCloud 外（如 `~/.cache/podtranscribe/venv`），否则 iCloud 给 venv 文件设 `UF_HIDDEN` 会弄坏 editable 安装的 `.pth`。命令用 `~/.cache/podtranscribe/venv/bin/python -m pytest`。

## 关键约定/不变式

- **小宇宙 adapter 是最高风险，硬约束**：v1 一等公民是公开 RSS + Apple RSS；小宇宙非公开接口只能 best-effort、隔离、不影响主流程。**实现前先做 spike** 验证公开 RSS / 稳定下载器，**不把非官方下载器当核心依赖**；spike 失败则 v1 标记"暂不支持"，不留破损默认。
- 默认转写 backend 是本地的；API backend 缺 key 时降级为明确的"请配置 key"提示，不自动换别的结果。
- 通知默认开；订阅基线 = `subscribe add` 时当前最新单集（之后只处理更新的）。
- 测试：adapter/runner/分块 单测 + 一个真实 RSS 集成测试；skill 行为测试按 `writing-skills` TDD。见 spec §11。

## 风险（spec §13）

- 小宇宙非官方 API 可能变 -> spike + 隔离 + 降级；spike 失败则 v1 不支持。
- 长逐字稿超上下文 -> map-reduce 分块。
- pyannote（WhisperX 分离）需 HuggingFace token + 接受模型条款 -> installer 引导。
- `agents/openai.yaml` schema 按 Codex skill 规范实现时确认；`codex-cli` runner 随之待确认（见 spec §4 优先级）。
