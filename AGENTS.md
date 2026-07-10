# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## 项目

**PodTranscribe** 是一个 agent skill：给定播客链接（小宇宙 / Apple Podcasts），下载音频 -> 生成逐字稿（本地 + API 多种方案）-> 按类别用模板总结。还支持订阅某播客、定时自动处理新单集。

仓库根目录**就是** skill 根目录——安装方式 = clone 进 `~/.Codex/skills/`。skill 由 `SKILL.md`（薄指引）+ Python 脚本组成；运行时数据放在仓库外（见下文「skill 目录 vs. 数据目录」）。

**状态：实现前。** 权威设计见 [docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md](docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md)——动手实现前先读它。目前还没有 build/lint/test 工具。

## 通用编码规则

- **先思考，后编码**：需求模糊时列出所有合理理解，不擅自猜测；多种方案优先选择更简单的。
- **极简优先**：只用最少代码解决当前问题，不提前预留未来功能，不做多余抽象。
- **外科手术式修改**：只改必需的代码行，不顺手优化、不批量格式化、不重构正常代码。
- **项目规范优先**：严格跟随现有代码风格，禁止吞异常、静默失败、隐藏报错。
- **正确优先、简洁优先、可控优先**：不臆测、不冗余、不瞎改、不糊弄。

## 架构（全局）

**混合执行模型**——同一条流程以两种方式跑，这个拆分是基础：
- **交互式**（Codex 内的 agent）：agent 跑 `download` + `transcribe` 脚本，然后**自己套类别模板写总结**（无需额外 API key）。
- **后台/订阅**：`check` 脚本做 检测 + 下载 + 转写（不耗 LLM），然后调 `Codex` headless 写总结。由 launchd（macOS）/ cron（Linux）定时触发。

**可插拔 adapter**——两个扩展点；加平台或引擎 = 加一个 adapter，不动核心：
- `scripts/sources/`：下载 adapter——`rss`（主力）、`apple`（经 iTunes Lookup API 换成 RSS）、`xiaoyuzhou`（隔离、尽力而为——见「风险」）。
- `scripts/transcribers/`：转写 backend——faster-whisper、mlx-whisper、WhisperX、OpenAI API、阿里云 Paraformer。

**skill 目录 vs. 数据目录**——仓库只放代码、模板、配置*模板*。所有运行时输出（音频、逐字稿、总结、订阅、manifest）都进可配置的 `data_dir`（默认 `~/Podcasts/`），已 gitignore。不要把运行时数据写进仓库。

**`manifest.json` 是去重的唯一真相源。** key = `<平台>:<播客id>:<单集guid>`。每个单集记录阶段状态（`downloaded` / `transcribed` / `summarized`），`check` 从最后成功的阶段续跑、不重做。对已完成的单集再跑是无操作，除非 `--force`。

**模板是可编辑文件，不是代码。** `templates/_meta.yaml` 列出 10 个类别 + 字数 + 判类提示词；`templates/<类别>.md` 是每个类别的 prompt 模板（含「小说无剧透」这类约束）。用户改文件就能调类别/字数——绝不硬编码。

## CLI 命令面

入口 `scripts/podtranscribe.py`（子命令）：`process`、`download`、`transcribe`、`subscribe add|list|remove`、`check`、`install`、`install-scheduler`。完整命令表与参数见 spec §3。

`install` 是引导式首次安装：探测平台、推荐默认 backend（macOS->mlx-whisper，Linux->faster-whisper）、建独立 venv、pip 装选定 backend、下载模型带进度、对每个 backend 跑 smoke test。

## 关键约定/不变式

- **小宇宙 adapter 是最高风险组件。** 必须保持隔离：它挂了绝不能影响 Apple/RSS，且要可替换。实现第一任务是验证小宇宙是否提供公开 RSS（若有，走 RSS adapter 求稳）。
- 默认转写 backend 是本地的（faster-whisper / mlx-whisper）；API backend 需在 `config.yaml` 配 key，缺 key 时降级为明确的「请配置 key」提示。
- 通知默认开；订阅基线 = `subscribe add` 时的当前最新单集（之后只处理更新的）。
- 测试：adapter 层单测（RSS 解析、manifest 去重、slug 生成）+ 一个真实 RSS 集成测试；skill 行为测试按 `writing-skills` 的 TDD 做法（压力场景）。见 spec §7。

## 风险（spec §8）

- 小宇宙非官方 API 可能变 -> 用 adapter 隔离 + 降级缓解。
- pyannote（WhisperX 说话人分离）需要 HuggingFace token + 接受模型条款 -> installer 引导。
