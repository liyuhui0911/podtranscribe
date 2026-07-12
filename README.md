# PodTranscribe

Agent 无关的播客转写 + 总结 skill。给一个播客链接（RSS / Apple Podcasts / 小宇宙 xiaoyuzhoufm.com）-> 下载 -> 转写 -> 总结。支持订阅播客定时自动处理。

> **边界：** 本 README 面向人类和 GitHub。执行 skill 的 agent 只读 `SKILL.md`--本 README 不要求 agent 读。

---

## 系统要求

| 项目 | 要求 |
|------|------|
| 操作系统 | macOS（主）或 Linux。不支持 Windows |
| Python | ≥ 3.10 |
| 网络 | 需要访问播客源（RSS / Apple / 小宇宙页面）下载音频 |
| 磁盘 | 转写引擎模型约 500MB（small）~ 3GB（large-v3）；音频文件每集约 5~50MB |
| macOS 额外 | Apple Silicon（M1/M2/M3）推荐用 mlx-whisper（比 faster-whisper 快 3~5 倍） |

## 仓库目录结构

```
podtranscribe/                        <- 仓库根 = skill 根
├── SKILL.md                          <- agent 入口（薄，agent 只读这个）
├── README.md                         <- 本文件（面向人类）
├── LICENSE                           <- MIT
├── pyproject.toml                    <- Python 包定义 + extras
├── .gitignore
├── agents/
│   └── openai.yaml                   <- Codex/OpenAI 侧 skill 元数据
├── platform/
│   └── generic-system-prompt.md      <- 通用 agent 平台入口模板（Coze/Dify 等）
├── config/
│   └── config.example.yaml           <- 配置模板（复制后修改）
├── src/podtranscribe/                <- Python 源码
│   ├── cli.py                        <- CLI 入口（argparse 子命令）
│   ├── config.py                     <- 配置加载
│   ├── paths.py                      <- slugify / episode 目录
│   ├── manifest.py                   <- 去重 + 阶段状态 + 原子写 + 文件锁
│   ├── utils.py                      <- episode.json sidecar
│   ├── subscriptions.py             <- 订阅管理
│   ├── scheduler.py                  <- launchd / cron 定时任务
│   ├── installer.py                  <- 引导安装
│   ├── summary.py                    <- classify + prepare_summary + summarize
│   ├── sources/                      <- 下载 adapter（可插拔）
│   │   ├── base.py / rss.py / apple.py / xiaoyuzhou.py
│   ├── transcribers/                 <- 转写 backend（可插拔）
│   │   ├── base.py / faster_whisper.py / mlx_whisper.py / openai_api.py / aliyun_paraformer.py
│   ├── runners/                      <- 总结 runner（可插拔）
│   │   ├── base.py / interactive_agent.py / openai_api.py / custom_command.py / claude_cli.py
│   └── templates/                    <- 总结模板（可编辑，随包打包）
│       ├── _meta.yaml               <- 11 类定义
│       └── *.md                      <- 各类模板
├── tests/                            <- 单元测试 + 集成测试
└── docs/superpowers/                 <- 设计文档 + 实现计划 + spike 记录
```

## 输出存放位置

**默认目录**：`~/Podcasts/`（可在 config.yaml 改 `data_dir`）

```
~/Podcasts/                           <- data_dir（可配置）
├── manifest.json                     <- 全局去重记录
├── subscriptions.yaml               <- 订阅列表
├── updates.log                       <- 新单集通知日志
└── <播客名>/                          <- 如 "第一财经"
    └── <日期-标题-hash>/             <- 如 "2026-07-09-Vol562-xxx-a1b2c3"
        ├── audio.m4a                 <- 下载的音频
        ├── episode.json              <- 单集元信息（含 manifest key）
        ├── transcript.md             <- 逐字稿
        ├── summary_request.md        <- 总结请求包（短逐字稿）
        │   或 summary_request/       <- 分块目录（长逐字稿 > 12000 字符）
        │       ├── 00_aggregate_prompt.md
        │       ├── chunk_01.md
        │       ├── chunk_01.summary.md  <- auto-runner 中间产物（可恢复）
        │       └── ...
        └── summary.md                <- 最终总结
```

## 从零安装

### 1. Clone 仓库

```bash
git clone https://github.com/<your-username>/podtranscribe.git
cd podtranscribe
```

### 2. 创建虚拟环境

> **⚠️ macOS 注意**：如果项目在 `~/Documents`（iCloud 同步目录），venv **必须**放 iCloud 外（如 `~/.cache/podtranscribe/venv`），否则 iCloud 给 venv 文件设 `UF_HIDDEN` 标志会弄坏 editable 安装。

```bash
# 推荐：venv 放在用户缓存目录（不进仓库、不被 iCloud 同步）
python3 -m venv ~/.cache/podtranscribe/venv
source ~/.cache/podtranscribe/venv/bin/activate    # 或用绝对路径不激活
```

### 3. 安装（按需选 extra）

```bash
# 方式 A：手动安装
pip install -e ".[faster]"            # Linux（faster-whisper 本地转写）
pip install -e ".[mlx]"               # macOS Apple Silicon（mlx-whisper，更快）
pip install -e ".[api]"                # API 后端（openai + dashscope）
pip install -e ".[dev]"               # 开发测试（pytest）
pip install -e ".[mlx,api,dev]"       # 全部（macOS）

# 方式 B：用内置 installer（自动建 venv + 按需装引擎 + smoke test）
podtranscribe install --local         # 本地引擎（macOS->mlx, Linux->faster）
podtranscribe install --api           # API 后端（openai + dashscope）
podtranscribe install --both          # 全部
podtranscribe install                 # 交互式选择
```

### 4. 配置

```bash
# 复制配置模板
cp config/config.example.yaml ~/Podcasts/config.yaml

# 编辑配置
vim ~/Podcasts/config.yaml
```

关键配置项：

```yaml
data_dir: ~/Podcasts                   # 输出存放目录（可改）
default_backend: faster-whisper         # faster-whisper / mlx-whisper / openai-api / aliyun
whisper_model_size: small             # tiny/base/small/medium/large-v3（越大越准越慢）
transcriber_model: ""                  # 空=用 backend 默认；aliyun 可设 paraformer-v2
runner: interactive-agent               # 或 openai-api / custom-command / claude-cli
api_keys:
  openai: ""                           # OpenAI API key（用 openai-api backend/runner 时填）
  aliyun: ""                           # 阿里云 DashScope API key（Paraformer 语音识别）
runners:                               # runner 子配置
  openai-api:
    model: gpt-4o-mini
  custom-command:
    command: cat                        # 示例：用 cat 做 mock runner
    shell: false
```

### 5. 验证安装

```bash
podtranscribe --help                   # 显示全部命令
podtranscribe process "https://www.xiaoyuzhoufm.com/episode/xxx" --config ~/Podcasts/config.yaml
```

## 用法

```bash
# 完整按需流水线（默认只处理最新一集）
podtranscribe process <url> --config <cfg>

# 配了 auto-runner（openai-api / custom-command / claude-cli）时，summarize 自动出 summary.md。
# 用 interactive-agent（默认）时，总结留 pending，由宿主 agent 来写 summary.md，再跑 complete-summary。

# 选集
podtranscribe download <url> --latest --config <cfg>     # 默认最新一集
podtranscribe download <url> --limit 3 --config <cfg>    # 最近 3 集
podtranscribe download <url> --all --config <cfg>        # 全部

# 分步
podtranscribe transcribe <episode-dir> --config <cfg>
podtranscribe prepare-summary <episode-dir> --category <slug> --config <cfg>
podtranscribe summarize <episode-dir> --config <cfg>
podtranscribe complete-summary <episode-dir> --config <cfg>

# 订阅 + 定时检查
podtranscribe subscribe add <url> --category <slug> --interval 1d --config <cfg>
podtranscribe subscribe list --config <cfg>
podtranscribe subscribe remove <url> --config <cfg>
podtranscribe check --config <cfg>
podtranscribe install-scheduler --interval-hours 1 --config <cfg>
podtranscribe uninstall-scheduler
```

## 长逐字稿分块

逐字稿超过 12000 字符时，`prepare-summary` 自动分块（map-reduce）：
- **auto-runner**：逐块生成 `chunk_N.summary.md`（已有则跳过，可恢复），再汇总成 `summary.md`
- **interactive-agent**：手动逐块总结，再汇总

## 转写后端

| backend | 平台 | 安装 extra | 限制 |
|---------|------|-----------|------|
| faster-whisper | Linux/通用 | `.[faster]` | - |
| mlx-whisper | macOS (Apple Silicon) | `.[mlx]` | - |
| openai-api | OpenAI Whisper API | `.[api]` | 25MB 文件限制 |
| aliyun | 阿里云 Paraformer（DashScope API，中文最佳） | `.[api]` | 公网 URL 或 enclosure URL |

`aliyun` backend 使用播客原始音频的公网 enclosure URL；如果单集没有可访问的 HTTP/HTTPS 音频 URL，请改用本地 backend（`faster-whisper` / `mlx-whisper`）。

## 总结 Runner

| runner | 说明 | 配置 |
|--------|------|------|
| interactive-agent（默认） | 宿主 agent 手动写总结 | - |
| openai-api | OpenAI Chat Completions API | `api_keys.openai` + `runners.openai-api.model` |
| custom-command | 自定义命令（stdin 喂 prompt，默认 shlex.split + shell=False） | `runners.custom-command.command` |
| claude-cli | 调用 `claude -p <prompt>` | `runners.claude-cli.command`（长 prompt 可能超 argv 限制） |

## 数据源

- RSS（兜底，支持所有标准 RSS feed）
- Apple Podcasts（`podcasts.apple.com/...`，经 iTunes Lookup API 换 RSS）
- 小宇宙（`xiaoyuzhoufm.com/episode/...` 或 `/podcast/...`，解析页面 `__NEXT_DATA__` 提取音频 URL）

## 类别

11 类模板：investment-finance / novel / business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle / general（兜底）。

## 测试

```bash
pytest -v                       # 单测（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS + 小宇宙集成测试
```

## License

MIT，见 [LICENSE](LICENSE)。
