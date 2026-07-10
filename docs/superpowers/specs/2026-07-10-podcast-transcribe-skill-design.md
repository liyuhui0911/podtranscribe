# 播客转写 Skill 设计文档

- **日期：** 2026-07-10（v4，按 Codex 复核：Codex 侧文件名 / CLI 职责表述 / README 边界 / runner 优先级）
- **状态：** 头脑风暴已确认 -> 待写实现计划
- **平台：** macOS（主）+ Linux
- **agent 无关性：** 不绑定 Claude；核心是 CLI + runner 抽象，任何能跑命令+读写文件的 agent 平台都能用

## 1. 概述

一个 **agent 无关** 的 skill（`SKILL.md` + 配套 Python 脚本），开源到 GitHub。功能：

1. **按需**：识别播客链接（小宇宙 / Apple Podcasts）-> 下载音频 -> 生成逐字稿（本地 + API 多种方案）-> 按类别用模板总结。
2. **订阅**：订阅某播客，定时监测是否有新单集，有则自动跑流程 1。

**核心原则**：核心 CLI 不绑定 LLM--默认做下载、转写、生成"总结请求包"（`summary_request`），不强依赖任何特定 agent；配了 runner 时可由 runner 完成最终总结。没配 runner 时只产出"待总结任务"，不报假完成。

## 2. 范围与关键决策

- **平台**：macOS（主）+ Linux。调度用 launchd（macOS）/ cron（Linux）。本地转写 macOS 用 mlx-whisper 提速，Linux 用 faster-whisper。
- **转写 backend**：faster-whisper、mlx-whisper、WhisperX、OpenAI API、阿里云 Paraformer（后两者 + WhisperX 提供说话人分离）。
- **LLM runner 抽象**（取代"绑定 claude headless"）：见 §4。总结可由 `interactive-agent` / `claude-cli` / `codex-cli` / `openai-api` / `custom-command` 任一 runner 完成；默认不强依赖某一个（v1 优先级见 §4）。
- **agent 平台无关**：核心是 CLI + runner 抽象 + 纯文件模板/manifest。任何能跑 shell 命令 + 读写文件的 agent（Claude Code / Codex / 国产平台如 Coze/Dify/扣子等）都能用；**加一个平台 = 加一份薄"入口"说明文件，不改代码**（见 §12）。
- **执行模型（混合）**：
  - 交互式（任一 agent 内）：agent 跑 download + transcribe + prepare-summary，**自己作为 runner 套模板写总结**（无需外部进程、无需额外 API key）。
  - 后台/订阅：`check` 脚本做 检测 + 下载 + 转写 + prepare-summary（不耗 LLM），若配了 runner 则调 runner 总结；没配则留 `pending`。
- **总结**：10 个类别，每类一个可编辑模板文件（**英文 slug 命名**，中文展示名放 `_meta.yaml`）+ 字数范围。默认 LLM 自动判类，`--category` 可覆盖。
- **产品行为**：订阅基线 = `subscribe add` 时当前最新一集（之后只处理更新的）；音频默认保留；通知默认开可关。

## 3. 架构：模块化 CLI + 薄 skill + runner 抽象（方案 A）

能力拆成**独立可用的 CLI 子命令**；`SKILL.md` 是薄指引，只放 agent 执行流程。下载和转写是**可插拔 adapter**，总结是**可插拔 runner**。加平台/引擎/runner 都不动核心。

### 项目结构

```
podcast-transcribe/                 # 仓库根 = skill 根
├── SKILL.md                        # frontmatter(name/description) + agent 执行流程（薄）
├── README.md                       # 安装、使用、配置（GitHub 门面）
├── LICENSE
├── pyproject.toml                  # 依赖 + optional extras([faster]/[mlx]/[whisperx]/[api])
├── .gitignore                      # 忽略 data_dir、venv、模型缓存、.DS_Store
├── AGENTS.md                       # Codex 项目说明（Codex 自管，不归 skill 控制）
├── agents/                         # 各 agent 平台 skill 元数据
│   └── openai.yaml                 # Codex/OpenAI 侧 skill 元数据（按 Codex skill 规范）
├── CLAUDE.md                       # Claude 侧指引（本仓库已有）
├── platform/                       # 通用 / 其它 agent 平台入口模板
│   └── generic-system-prompt.md    # 国产及其它平台（Coze/Dify/扣子等）改编用
├── config/
│   ├── config.example.yaml
│   └── subscriptions.example.yaml
├── templates/                      # 总结模板，每类一个文件，英文 slug 命名
│   ├── _meta.yaml                   # 10 类 slug+中文展示名+字数+判类 prompt
│   ├── novel.md  business-management.md  philosophy.md
│   ├── psychology-growth.md  history-biography.md  social-science.md
│   ├── science-tech.md  investment-finance.md  education-learning.md  health-lifestyle.md
├── scripts/
│   ├── podtranscribe.py             # CLI 入口（argparse 子命令）
│   ├── sources/                     # 下载 adapter（可插拔）
│   │   ├── base.py  rss.py  apple.py  xiaoyuzhou.py
│   ├── transcribers/               # 转写 backend adapter（可插拔）
│   │   ├── base.py  faster_whisper.py  mlx_whisper.py
│   │   ├── whisperx.py  openai_api.py  aliyun_paraformer.py
│   ├── runners/                    # LLM runner（可插拔，见 §4）
│   │   ├── base.py  interactive_agent.py  claude_cli.py  codex_cli.py
│   │   ├── openai_api.py  custom_command.py
│   ├── summary.py                   # prepare-summary + 长逐字稿分块/汇总 + status
│   ├── subscribe.py  installer.py  manifest.py  utils.py
├── scheduler/                       # 定时任务模板 + 安装脚本
│   ├── com.podtranscribe.checker.plist   # macOS launchd（固定频率）
│   ├── podtranscribe.cron            # Linux cron（固定频率）
│   └── install_scheduler.sh
└── tests/
```

运行时数据放可配置 `data_dir`（默认 `~/Podcasts/`），gitignore；venv 和模型缓存放用户缓存目录（见 §9b），不进仓库。

### CLI 命令面

| 命令 | 作用 |
|---|---|
| `process <url> [--category X] [--runner R] [--force]` | 全流程：识别来源 -> 下载 -> 转写 -> prepare-summary ->（配了 runner 则）summarize |
| `download <url>` | 仅下载 |
| `transcribe <episode>` | 仅转写（可选 `--backend`） |
| `prepare-summary <episode> [--category X]` | 按模板生成总结请求包（长逐字稿自动分块） |
| `summarize <episode> [--runner R]` | 用 runner 跑总结请求包 -> summary.md；没 runner 则提示待办、不假完成 |
| `subscribe add/list/remove` | 管理订阅（url、类别、检查间隔） |
| `check` | 检查到期订阅是否有新单集，有则处理 |
| `install [--extra X]... [--scheduler]` | 引导安装（核心 + 选定 extras） |
| `install-scheduler` | 装一个固定频率的 launchd/cron 任务 |

### 数据布局（`data_dir`，默认 `~/Podcasts/`）

```
~/Podcasts/
├── config.yaml              # 用户实际配置
├── subscriptions.yaml       # 用户订阅（含 next_check_at）
├── manifest.json            # 已处理单集（版本化 schema，见 §7）
├── manifest.lock            # 文件锁，防定时任务重叠
├── updates.log             # 新单集通知日志
└── <播客slug>/<单集slug>/
    ├── audio.<ext>
    ├── transcript.md        # 人读（diarization 带 [说话人1]）
    ├── transcript.json      # 原始片段+时间戳（backend 支持时）
    ├── summary_request.md   # 总结请求包（单段时）
    ├── summary_request/      # 长逐字稿时：00_aggregate.md + chunk_N.md
    └── summary.md
```

### 配置项（`config.yaml`）

- API key：OpenAI、阿里云
- 默认转写 backend
- `data_dir`、`cache_dir`（venv + 模型缓存，默认 `~/.cache/podtranscribe`）、`model_cache_dir`
- `runner`：总结用的 runner（`interactive-agent` / `claude-cli` / `codex-cli` / `openai-api` / `custom-command`）及 runner 子配置（如 claude/codex 可执行路径、openai 模型、custom-command 模板）
- `delete_audio_after`（默认 false）、`notify`（默认 true）

## 4. LLM Runner 抽象

把"总结"从绑定 Claude 解耦。runner 接口极简：`run(prompt: str, opts) -> str`（文本进、文本出）。**分块/汇总编排由 CLI 做**，runner 只负责把一段 prompt 变成输出文本。

可选 runner（config `runner` 字段）：

| runner | 说明 | 适用 | v1 优先级 |
|---|---|---|---|
| `interactive-agent` | 仅标记，不调子进程。宿主 agent 自己当 runner（读 summary_request、写 summary） | 交互式 | 必做 |
| `openai-api` | 直接 HTTP 调 OpenAI（自管上下文） | 后台/无 agent | 必做 |
| `custom-command` | 用户自定义命令（stdin/临时文件收 prompt，stdout 出总结） | 任意 | 必做 |
| `claude-cli` | 子进程调 `claude -p '<prompt>'` | 后台 | 可选 |
| `codex-cli` | 子进程调 codex headless | 后台 | 待确认（格式未定，不作 v1 强承诺） |

**v1 优先级**：必做 = `interactive-agent` / `openai-api` / `custom-command`；可选 = `claude-cli`；待确认 = `codex-cli`。

**默认不强依赖任一 runner**：后台没配 runner 时，`check` 只产出 `summary_request` + `summary_status=pending`，明确提示"待总结任务在 <path>"，**绝不报假完成**。交互式天然用 `interactive-agent`。

`interactive-agent` runner 对任何宿主 agent 通用（Claude / Codex / 国产 agent 平台）--只要它能跑 shell 命令 + 读写文件，就能驱动 CLI 并自己当 runner 写总结。这正是"跨 agent 平台复用"的关键：核心逻辑在 CLI，agent 只负责按入口说明调命令 + 写总结。

## 5. 总结流水线

解决长逐字稿超上下文 + 失败可恢复：

1. **`prepare-summary`**：读逐字稿 + 选定模板（自动判类或 `--category`）-> 估算长度对比 runner 的上下文预算：
   - 放得下：写单个 `summary_request.md`（模板指令 + 字数 + 逐字稿）
   - 放不下：写 `summary_request/`：`00_aggregate_prompt.md` + `chunk_01.md…chunk_N.md`（按说话人/时间边界切块，保留 diarization 连贯），map-reduce
2. **`summarize`**：按请求包执行（单段直接跑；分块则 map 各 chunk -> reduce 汇总）-> `summary.md`。无 runner 时只提示待办。
3. **`summary_status` 状态机**（写入 manifest）：`pending` -> `running` -> `succeeded` / `failed`（带 error + 重试次数）。`failed` 可重试，`check` 下轮自动续。

## 6. 数据流

### 流程 1 · 按需

**交互式（agent 内）**：用户给链接 -> agent 读入口说明 -> `download` -> `transcribe` -> `prepare-summary` -> agent 自己当 runner 套模板写 `summary.md` -> 记 manifest。

**单条脱离 agent**：`process <url>` -> download + transcribe + prepare-summary +（配了 runner）summarize；没配 runner 则停在 pending 并提示。

### 流程 2 · 订阅

1. `subscribe add <url> --category investment-finance --interval 1d` -> 解析播客、写 `subscriptions.yaml`（含 `next_check_at`）、把当前最新单集记进 manifest 作基线
2. **固定频率调度器**（见 §8）定时跑 `check`
3. `check` 对每个**到期**订阅：拉最新单集 -> 与 manifest 比对 -> 有新单集就 download + transcribe + prepare-summary +（配了 runner）summarize -> 更新 manifest + `next_check_at`
4. 没更新或订阅未到期 -> 跳过

## 7. 去重与 manifest schema（版本化）

`manifest.json` 是唯一真相源。**版本化 schema + 原子写 + 文件锁**：

- `schema_version`（当前 1）
- 每单集 key = `<平台>:<播客id>:<单集guid>`
- 单集字段：播客元信息（platform / podcast_id / title / feed_url）、单集元信息（guid / title / enclosure_url / published_at / url）
- 每阶段（download/transcribe/summary）：`status` / `started_at` / `finished_at` / `error` / `retries`
- 溯源：`backend` / `model` / `template_version` / `runner`
- 完整性：`transcript_hash` / `summary_hash`
- **原子写**：写 `manifest.json.tmp` 再 rename
- **文件锁**：`check` 期间 flock `manifest.lock`，防定时任务重叠执行

## 8. 调度设计（固定频率 + per-subscription 间隔）

- `install-scheduler` 只装**一个**固定频率任务（默认每小时跑一次 `check`，可配）。
- 真正的每个订阅检查频率写在 `subscriptions.yaml` 的 `interval` + `next_check_at`。
- `check` 只处理 `next_check_at <= now` 的订阅，处理完更新 `next_check_at = now + interval`。
- -> 一个定时任务管理不同频率的播客（每天 / 每 2 天 / 每周都行）。

`subscriptions.yaml` 条目示例：
```yaml
- url: https://...
  platform: xiaoyuzhou
  podcast_id: "..."
  category: investment-finance
  interval: 1d
  next_check_at: "2026-07-11T09:00:00Z"
```

## 9. 子系统

### 9a. 下载 adapter（可插拔）

- `base.py`：接口 `detect(url)` / `fetch_podcast_meta()` / `list_episodes(since?)` / `download_episode(episode) -> path`
- `rss.py`：通用 RSS 解析，主力
- `apple.py`：苹果链接 -> iTunes Lookup API 换 RSS -> 交给 `rss.py`。**稳**
- `xiaoyuzhou.py`：小宇宙，**最高风险，硬约束**：
  - **v1 一等公民是公开 RSS + Apple RSS**；小宇宙非公开接口只能是 best-effort adapter，**不能影响主流程**。
  - 实现前先做 **spike**：验证小宇宙是否提供公开 RSS，或有无稳定开源下载器。**不把非官方下载器当核心依赖**。
  - spike 失败 -> 小宇宙在 v1 标记"暂不支持"并优雅返回，**不留破损默认**。
  - adapter 单独隔离，可替换，挂了不影响苹果/RSS。

### 9b. 转写 backend + 引导安装（extras 拆分）

- 接口：`transcribe(audio_path, opts) -> transcript (+ segments/diarization)`
- 5 个 backend：faster-whisper（默认本地）、mlx-whisper（macOS）、WhisperX（分离，需 HF token for pyannote）、OpenAI API、阿里云 Paraformer（中文最佳）
- **`pyproject.toml` extras**（不一次装全）：默认 core（CLI + rss/apple + base + manifest + scheduler 模板）；`[faster]` / `[mlx]` / `[whisperx]` / `[api]`（api 含 openai+阿里云 client）
- **安装 UX（硬约束：不让用户一次性装多个本地转写工具）**：`install` 交互式让用户在高层次选 **(A) API 方案 / (B) 本地方案 / (C) 两者都要**：
  - 选 API：引导配 OpenAI 或 阿里云 key
  - 选本地：**按平台只装一个本地引擎**（macOS->mlx-whisper，Linux->faster-whisper）作默认；WhisperX 仅在用户明确要"说话人分离"时才装（更重，需 HF token）。**绝不默认装多个本地引擎**
  - 选两者：API key + 一个本地引擎
  - extras 仍保留给进阶用户后续追加引擎，但引导式安装只指向单一本地引擎
- venv 在 `cache_dir`（默认 `~/.cache/podtranscribe/venv`，**不进 skill 仓库**）；模型下到可配 `model_cache_dir`（默认 `~/.cache/...`）；每个装了的 backend 跑 smoke test
- **API backend 缺 key -> 明确报错指向 config，不自动降级成别的结果**

### 9c. 总结系统

- `templates/_meta.yaml`：10 类清单，每项 `{slug, display_name(中文), word_range, classifier_hint, template_file}`
- `templates/<slug>.md`：每类一个 prompt 模板（含"小说无剧透"这类约束），**英文 slug 文件名**（跨系统路径安全），中文展示名只在 `_meta.yaml`
- 判类：默认 LLM 自动判，`--category <slug>` 覆盖
- 总结由 runner（交互式=agent，后台=配的 runner）按模板 + 字数写

### 类别表

| slug | 中文展示名 | 侧重 | 字数 |
|---|---|---|---|
| novel | 小说 | 无剧透：主题、人物关系、阅读价值 | 500–800 |
| business-management | 商业/管理 | 分析拆解：逻辑、案例、方法论 | 700–1000 |
| philosophy | 哲学/思想 | 思辨：观点碰撞、概念辨析、宏观反思 | 800–1200 |
| psychology-growth | 心理学/个人成长 | 共情解读：底层逻辑+生活化实操、情绪疏导 | 700–1000 |
| history-biography | 历史/传记 | 叙事还原：时代背景、人物、事件、因果 | 800–1100 |
| social-science | 社会科学 | 结构化分析：现象、制度、群体行为、现实问题 | 600–900 |
| science-tech | 科普/科技 | 通俗解释：概念、原理、应用、类比 | 600–900 |
| investment-finance | 投资/理财 | 风险提示+框架：逻辑、资产认知、误区、边界 | 600–900 |
| education-learning | 教育/学习 | 方法论：路径、步骤、可执行训练 | 500–800 |
| health-lifestyle | 健康/生活方式 | 实用建议：科学依据、场景、习惯、风险边界 | 500–800 |

（大方谈钱 -> investment-finance。）

## 10. 错误处理

- 每单集阶段状态入 manifest -> 从最后成功阶段续跑
- 下载失败：退避重试；小宇宙 adapter 失效 -> 明确报错 + 标记下轮重试（不无限循环）
- 转写失败：key 无效 / 模型缺失 -> 指向 config 或 `install`；**不静默降级**
- 总结失败：runner 缺失/报错 -> `summary_status=failed` 带 error，可重试；无 runner -> `pending` 提示待办
- 幂等：对已 succeeded 的单集再跑 -> 跳过，`--force` 重做

## 11. 测试

- **代码层**：adapter 单测（RSS 解析、manifest schema 读写、原子写+锁、slug 生成）带 fixture；runner 单测（mock 子进程/API）；一个真实公开播客 RSS 集成测试
- **长逐字稿**：分块/汇总逻辑单测（mock runner）
- **skill 行为层**：按 writing-skills TDD，设压力场景（给链接 agent 是否走对流程、是否套对模板、无 runner 时是否正确留 pending），验证 agent 合规

## 12. 仓库文件与开源

- `README.md`：安装、使用、配置、测试说明。**README/SKILL.md 边界**：README.md 面向人类和 GitHub；agent 执行**只读 SKILL.md**，SKILL.md 不默认要求读 README（避免 runtime 加载辅助文档）。
- `LICENSE`、`pyproject.toml`、`.gitignore`（忽略 data_dir / venv / 模型缓存 / .DS_Store）
- **平台入口（agent 无关的关键）**：agent 无关核心 = CLI + runner 抽象 + 纯文件模板/manifest。任何能 (a) 跑 shell 命令 (b) 读写文件的 agent 平台都能用。每个平台只需一份**薄"入口"说明**告诉该 agent 怎么驱动 CLI + 自己当 `interactive-agent` runner。仓库内带：
  - `SKILL.md`（Claude Code 入口，frontmatter `name`/`description` + 执行流程，保持薄；description 写清触发场景，如"用户给播客链接要逐字稿/总结，或要订阅播客自动处理"）
  - `AGENTS.md`（Codex 项目说明，Codex 自管，不动）
  - `agents/openai.yaml`（Codex/OpenAI 侧 skill 元数据，按 Codex skill 规范）
  - `platform/generic-system-prompt.md`（通用入口模板，给国产/其它平台如 Coze/Dify/扣子等粘贴改编）
  - 加一个新平台 = 加一份入口文件，**不改代码**
- `CLAUDE.md`（Claude 侧详细指引，本仓库已有）
- runner `custom-command` 覆盖"只想调外部 LLM、不让宿主当 runner"的平台
- Codex/其它平台入口格式实现时按各平台约定确认

## 13. 风险与待办

- **小宇宙**（最高风险）：非官方 API 可能变；v1 先 spike，不进核心依赖，best-effort + 隔离 + 降级。spike 失败则 v1 不支持小宇宙。
- 长逐字稿上下文超限 -> map-reduce 分块（§5）。
- pyannote 授权（HF token + 条款）用于 WhisperX 分离，installer 引导。
- 本地模型磁盘占用（whisper large-v3 ~3GB），installer 提示大小 + 可配缓存路径。
- `agents/openai.yaml` 的 schema 按 Codex skill 规范实现时确认；`codex-cli` runner 随之待确认（见 §4 优先级）。

## 14. v1 不做（out of scope）

- Windows 支持
- 全插件框架 / 热插拔注册（方案 C）
- 视频播客
- 翻译成其他语言
- Web UI
