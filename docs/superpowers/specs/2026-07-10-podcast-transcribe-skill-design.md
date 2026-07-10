# 播客转写 Skill 设计文档

- **日期：** 2026-07-10
- **状态：** 头脑风暴已确认 -> 待写实现计划
- **平台：** macOS（主）+ Linux

## 1. 概述

一个 agent 通用的 skill（`SKILL.md` + 配套脚本），开源到 GitHub。安装方式 = clone 进 `~/.claude/skills/`。功能：

1. **按需**：识别播客链接（小宇宙 / Apple Podcasts）-> 下载音频 -> 生成逐字稿（本地 + API 多种方案）-> 按类别用模板总结。
2. **订阅**：订阅某播客主播，定时（每天/每 2 天）监测是否有新单集，有则自动跑流程 1。

## 2. 范围与关键决策

- **平台**：macOS（主）+ Linux。调度用 launchd（macOS）/ cron（Linux）。本地转写 macOS 用 mlx-whisper 提速，Linux 用 faster-whisper。
- **转写 backend**：faster-whisper、mlx-whisper、WhisperX、OpenAI Whisper API、阿里云 Paraformer（后两者 + WhisperX 提供说话人分离）。
- **执行模型（混合）**：
  - 交互式（Claude Code 内）：agent 跑 download + transcribe 脚本，**总结由 agent 自己写**（套类别模板，无需额外 API key）。
  - 后台/订阅：watcher 脚本做 检测 + 下载 + 转写（不耗 LLM），发现新单集后调 `claude` headless 做总结。
- **总结**：10 个类别，每类一个可编辑模板文件 + 字数范围。默认 LLM 自动判类，`--category` 可覆盖。
- **产品行为**：
  - 订阅基线：`subscribe add` 时把当前最新一集记为基线，之后只处理更新的（避免一订阅就爆量）。
  - 音频：默认保留（config `delete_audio_after` 可设为删除）。
  - 通知：默认开（桌面通知 + `updates.log`），可关。

## 3. 架构：模块化 CLI + 薄 skill（方案 A）

能力拆成一串**独立可用的 CLI 子命令**；`SKILL.md` 是薄指引，告诉 agent 怎么串命令、怎么套模板总结。下载和转写都是**可插拔 adapter**（source adapter / transcription backend adapter），加平台或引擎不用动核心。

### 项目结构

```
podcast-transcribe/                 # 仓库根 = skill 根
├── SKILL.md                        # skill 入口：何时用、工作流、模板说明
├── README.md                       # 安装、使用、配置（GitHub 门面）
├── config/
│   ├── config.example.yaml         # API key、默认 backend、data_dir
│   └── subscriptions.example.yaml  # 订阅列表模板
├── templates/                      # 总结模板，每类一个文件，可编辑
│   ├── _meta.yaml                   # 10 类清单 + 字数 + 判类 prompt
│   └── (10 个 <类别>.md)
├── scripts/
│   ├── podtranscribe.py             # CLI 入口（argparse 子命令）
│   ├── sources/                     # 下载 adapter（可插拔）
│   │   ├── base.py  rss.py  apple.py  xiaoyuzhou.py
│   ├── transcribers/               # 转写 backend adapter（可插拔）
│   │   ├── base.py  faster_whisper.py  mlx_whisper.py
│   │   ├── whisperx.py  openai_api.py  aliyun_paraformer.py
│   ├── subscribe.py  installer.py  utils.py
├── scheduler/                       # 定时任务模板 + 安装脚本
│   ├── com.podtranscribe.checker.plist   # macOS launchd 模板
│   └── install_scheduler.sh
└── tests/
```

运行时数据放到用户可配置的 `data_dir`（默认 `~/Podcasts/`），gitignore，不进仓库。

### CLI 命令面

| 命令 | 作用 |
|---|---|
| `process <url> [--category X] [--force]` | 全流程：识别来源 -> 下载 -> 转写 -> 总结（总结走 `claude` headless） |
| `download <url>` | 仅下载 |
| `transcribe <episode>` | 仅转写（可选 `--backend`） |
| `subscribe add/list/remove` | 管理订阅（url、类别、检查间隔） |
| `check` | 检查所有订阅是否有新单集，有则处理 |
| `install [--backend X]` | 引导安装：探测平台、装依赖/引擎 |
| `install-scheduler` | 装 launchd/cron 定时跑 `check` |

### 数据布局（`data_dir`，默认 `~/Podcasts/`）

```
~/Podcasts/
├── config.yaml              # 用户实际配置（从 example 拷贝）
├── subscriptions.yaml       # 用户订阅
├── manifest.json            # 已处理单集（去重真相源）
├── updates.log             # 新单集通知日志
└── <播客slug>/<单集slug>/
    ├── audio.<ext>
    ├── transcript.md
    ├── transcript.json      # 原始片段+时间戳（backend 支持时）
    └── summary.md
```

### 配置项（`config.yaml`）

- OpenAI API key、阿里云 key
- 默认转写 backend
- `data_dir`
- `claude` 可执行路径（后台总结用）
- `delete_audio_after`（默认 false）
- `notify`（默认 true）

## 4. 数据流

### 流程 1 · 按需

**交互式（agent 在 Claude Code 内）：**
1. 用户丢播客链接 -> agent 读 SKILL.md
2. agent 调 `download <url>` -> adapter 识别平台、下载音频 + 单集元信息（标题、发布日期、shownotes）-> `data_dir/<播客>/<单集>/audio`
3. agent 调 `transcribe` -> 选定 backend -> `transcript.md`
4. agent 读 `templates/_meta.yaml` + 对应类别模板 -> **自己写 summary.md** -> 记入 manifest

**单条链接脱离 agent：** `process <url>` -> download + transcribe + `claude` headless 总结。

### 流程 2 · 订阅

1. `subscribe add <url> --category 投资-理财 --interval 1d` -> 解析播客、写 `subscriptions.yaml`、把当前最新单集记进 manifest 作基线
2. launchd/cron 按 interval 定时跑 `check`
3. `check` 对每个订阅：拉最新单集列表 -> 与 manifest 比对 -> 有新单集就：脚本 download + transcribe（不耗 LLM）-> `claude` headless 总结（套类别模板）-> 更新 manifest
4. 没更新就静默退出

### 去重

- `manifest.json` 是唯一真相源，key = `<平台>:<播客id>:<单集guid>`
- RSS 用 `<guid>` + `<pubDate>` 判断"比基线更新"
- 小宇宙用单集 id 比对（id 不稳则回退 title+date）
- 每单集有**阶段状态**（downloaded / transcribed / summarized）-> `check` 从最后成功的阶段续跑，不重做
- 幂等：对已处理单集再跑 `process` -> 命中 manifest 跳过，`--force` 可重做

### 输出格式

- `transcript.md`：人能读，带 diarization 的 backend 输出 `[说话人1]` 标注
- `transcript.json`：原始片段+时间戳（backend 支持时）
- `summary.md`：frontmatter（类别、字数、单集元信息、日期）+ 正文
- 通知（开启时）：写一行到 `updates.log` + 桌面通知（macOS `osascript` / Linux `notify-send`）

## 5. 子系统

### 5a. 下载 adapter（可插拔）

- `base.py`：接口 `detect(url)` / `fetch_podcast_meta()` / `list_episodes(since?)` / `download_episode(episode) -> path`
- `rss.py`：通用 RSS 解析，主力
- `apple.py`：苹果链接（`podcasts.apple.com/.../id123`）-> iTunes Lookup API 换 RSS feed -> 交给 `rss.py`。**稳**
- `xiaoyuzhou.py`：小宇宙，**最高风险**。实现第一步：验证小宇宙是否提供公开 RSS。有就走 RSS 稳态；没有就用非官方 API（依赖 pin 版本的开源下载器），**单独隔离**，挂了不影响苹果/RSS，可替换。报错明确 + 降级。**按"尽力而为 + 降级"接受。**

### 5b. 转写 backend + 引导安装

- 接口：`transcribe(audio_path, opts) -> transcript (+ segments/diarization)`
- 5 个 backend：faster-whisper（默认本地）、mlx-whisper（macOS）、WhisperX（带分离，需 HF token for pyannote）、OpenAI API、阿里云 Paraformer（中文最佳，可选分离）
- `installer.py`：探测平台 -> 推荐默认 backend（macOS->mlx，Linux->faster-whisper）-> 建独立 venv、pip 装包 -> 本地模型下载给进度、可选大小 -> pyannote 分离引导 HF token -> 每个 backend 跑短样 smoke test -> API key 缺失时指向 config

### 5c. 总结系统

- `templates/_meta.yaml`：10 类清单 + 各类字数 + 判类提示词 + 模板路径
- `templates/<类别>.md`：每类一个 prompt 模板（含"小说无剧透"这类约束），**纯文件可编辑**（满足"后续可调"）
- 判类：默认 LLM 自动判，`--category` 覆盖
- 总结由 agent（交互式）或 `claude` headless（后台）按模板 + 字数写

### 类别表

| 类别 | 侧重 | 字数 |
|---|---|---|
| 小说 | 无剧透：主题、人物关系、阅读价值 | 500–800 |
| 商业/管理 | 分析拆解：逻辑、案例、方法论 | 700–1000 |
| 哲学/思想 | 思辨：观点碰撞、概念辨析、宏观反思 | 800–1200 |
| 心理学/个人成长 | 共情解读：底层逻辑+生活化实操、情绪疏导 | 700–1000 |
| 历史/传记 | 叙事还原：时代背景、人物、事件、因果 | 800–1100 |
| 社会科学 | 结构化分析：现象、制度、群体行为、现实问题 | 600–900 |
| 科普/科技 | 通俗解释：概念、原理、应用、类比 | 600–900 |
| 投资/理财 | 风险提示+框架：逻辑、资产认知、误区、边界 | 600–900 |
| 教育/学习 | 方法论：路径、步骤、可执行训练 | 500–800 |
| 健康/生活方式 | 实用建议：科学依据、场景、习惯、风险边界 | 500–800 |

（大方谈钱 -> 投资/理财。）

## 6. 错误处理

- 每单集阶段状态入 manifest -> `check` 从最后成功阶段续跑
- 下载失败：退避重试；小宇宙 adapter 失效 -> 明确报错 + 标记下轮重试（不无限循环）
- 转写失败：key 无效 / 模型缺失 -> 指向 config 或 `install`
- 总结失败：claude CLI 找不到 -> 指向 config
- 幂等：`--force` 重做

## 7. 测试

- **代码层**：adapter 单测（RSS 解析、manifest 去重、slug 生成）带 fixture；一个真实公开播客 RSS 的集成测试
- **skill 行为层**：按 writing-skills 做法，设几个压力场景（给小宇宙链接 agent 是否走对流程、是否套对模板），验证 agent 合规

## 8. 风险与待办

- **小宇宙下载稳定性**（最高风险）：非官方 API 可能变；用 adapter 隔离 + 降级缓解。实现第一任务：验证小宇宙是否提供公开 RSS。
- 小宇宙单集 id 稳定性（去重用），不稳则回退 title+date。
- pyannote 模型授权（HF token + 条款）用于 WhisperX 分离，installer 引导。
- 本地模型磁盘占用（whisper large-v3 ~3GB），installer 提示大小。

## 9. v1 不做（out of scope）

- Windows 支持
- 全插件框架 / 热插拔注册（方案 C）
- 视频播客
- 翻译成其他语言
- Web UI
