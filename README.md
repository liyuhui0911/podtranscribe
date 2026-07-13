# PodTranscribe

播客转写 + 总结工具。给一个播客链接（RSS / Apple Podcasts / 小宇宙 xiaoyuzhoufm.com），自动下载音频 → 生成逐字稿 → 按类别模板总结。支持订阅播客定时自动处理。

## 安装

### 方式 A：作为 Claude Code Skill 安装（推荐）

```bash
# 1. 克隆到 skills 目录
git clone https://github.com/liyuhui0911/podtranscribe.git ~/.claude/skills/podtranscribe

# 2. 安装依赖（venv 放 iCloud 外！）
cd ~/.claude/skills/podtranscribe
python3 -m venv ~/.cache/podtranscribe/venv

# 选一种（或多种）转写引擎：
~/.cache/podtranscribe/venv/bin/pip install -e ".[mlx]"      # macOS Apple Silicon（本地，免费，推荐）
~/.cache/podtranscribe/venv/bin/pip install -e ".[faster]"  # Linux（本地，免费）
~/.cache/podtranscribe/venv/bin/pip install -e ".[api]"       # OpenAI + 阿里云 API（付费，需 key）
~/.cache/podtranscribe/venv/bin/pip install -e ".[mlx,api]"  # 本地 + API 全装（macOS）

# 3. 配置
mkdir -p ~/Podcasts
cp config/config.example.yaml ~/Podcasts/config.yaml
```

编辑 `~/Podcasts/config.yaml`：

```yaml
# 本地转写（免费，无需 key）
default_backend: mlx-whisper          # macOS
# default_backend: faster-whisper    # Linux

# 或 API 转写（付费，需填 key）
# default_backend: openai-api        # OpenAI Whisper API
# default_backend: aliyun            # 阿里云 Paraformer（中文最佳）
api_keys:
  openai: "sk-xxx"                   # OpenAI API key
  aliyun: "sk-xxx"                   # 阿里云 DashScope API key

# 总结 runner（可选，不配则由 agent 手动写总结）
# runner: openai-api                 # 自动出总结（需 openai key）
# runner: interactive-agent           # 默认，agent 手动写
```

```bash
# 4. 验证
~/.cache/podtranscribe/venv/bin/podtranscribe --help
```

装好后，在 Claude Code 里直接说：
> "帮我把这个播客转成逐字稿并总结：https://www.xiaoyuzhoufm.com/episode/xxx"

Claude 会自动发现 skill，按 SKILL.md 执行下载 → 转写 → 总结。

### 方式 B：作为 Codex Skill 安装

```bash
git clone https://github.com/liyuhui0911/podtranscribe.git
cd podtranscribe
python3 -m venv ~/.cache/podtranscribe/venv
~/.cache/podtranscribe/venv/bin/pip install -e ".[faster]"
mkdir -p ~/Podcasts
cp config/config.example.yaml ~/Podcasts/config.yaml
```

Codex 读 `AGENTS.md` 了解如何执行。

### 方式 C：命令行直接使用

```bash
git clone https://github.com/liyuhui0911/podtranscribe.git
cd podtranscribe
python3 -m venv ~/.cache/podtranscribe/venv
source ~/.cache/podtranscribe/venv/bin/activate

pip install -e ".[mlx]"          # macOS Apple Silicon
# 或 .[faster]（Linux） / .[api]（只用 API）

mkdir -p ~/Podcasts
cp config/config.example.yaml ~/Podcasts/config.yaml

podtranscribe process "https://www.xiaoyuzhoufm.com/episode/xxx" --config ~/Podcasts/config.yaml
```

> ⚠️ macOS 注意：venv 必须放 iCloud 外（如 `~/.cache/podtranscribe/venv`），否则 iCloud 会弄坏安装。

### 方式 D：其它 Agent 平台（Coze / Dify / 扣子等）

克隆仓库后，把 `platform/generic-system-prompt.md` 的内容作为系统提示粘贴到平台配置中。

## 配置说明

编辑 `~/Podcasts/config.yaml`：

```yaml
data_dir: ~/Podcasts                       # 输出存放目录
default_backend: faster-whisper             # faster-whisper / mlx-whisper / openai-api / aliyun
whisper_model_size: small                  # tiny/base/small/medium/large-v3
runner: interactive-agent                   # interactive-agent / openai-api / custom-command / claude-cli
api_keys:
  openai: ""                               # OpenAI API key（用 openai-api 时填）
  aliyun: ""                               # 阿里云 DashScope key（用 aliyun 时填）
```

输出在 `~/Podcasts/<播客名>/<单集>/` 下，包含 `audio.m4a`、`transcript.md`（逐字稿）、`summary_request.md`（总结请求包）、`summary.md`（最终总结）。

## 系统要求

| 项目 | 要求 |
|------|------|
| 操作系统 | macOS 或 Linux（不支持 Windows） |
| Python | ≥ 3.10 |
| 磁盘 | 转写模型约 500MB（small）~ 3GB（large-v3）；音频每集 5~50MB |
| macOS | Apple Silicon（M1/M2/M3）推荐 mlx-whisper，比 faster-whisper 快 3~5 倍 |

## 转写后端

| backend | 类型 | 安装 | 说明 |
|---------|------|------|------|
| faster-whisper | 本地（免费） | `.[faster]` | Linux/通用，CPU 即可 |
| mlx-whisper | 本地（免费） | `.[mlx]` | macOS Apple Silicon，最快 |
| openai-api | 云端 API（付费） | `.[api]` | OpenAI Whisper API，25MB 限制 |
| aliyun | 云端 API（付费） | `.[api]` | 阿里云 Paraformer，中文最佳，需公网音频 URL |

在 `config.yaml` 里设 `default_backend` 选择。

## 总结 Runner

| runner | 说明 | 适用 |
|--------|------|------|
| interactive-agent（默认） | agent 手动写总结 | 在 Claude/Codex 等 agent 内使用 |
| openai-api | OpenAI Chat API 自动出总结 | 后台/无 agent |
| custom-command | 自定义命令（stdin 收 prompt，stdout 出总结） | 任意 |
| claude-cli | 调用 `claude -p` | 后台 |

配了 auto-runner 时，`summarize` 命令自动生成 `summary.md`；用 interactive-agent 时留 pending，由 agent 写完后再跑 `complete-summary` 标记完成。

## 数据源

- **RSS**（通用，支持所有标准 RSS feed）
- **Apple Podcasts**（`podcasts.apple.com/...`，经 iTunes Lookup API 换 RSS）
- **小宇宙**（`xiaoyuzhoufm.com/episode/...` 或 `/podcast/...`，解析页面提取音频 URL）

## 订阅 + 定时自动处理

```bash
# 订阅（定时检测新单集）
podtranscribe subscribe add "https://www.xiaoyuzhoufm.com/podcast/xxx" --interval 1d --config ~/Podcasts/config.yaml

# 装定时任务（每小时检查一次到期订阅）
podtranscribe install-scheduler --config ~/Podcasts/config.yaml

# 手动检查
podtranscribe check --config ~/Podcasts/config.yaml
```

## 长逐字稿分块

逐字稿超过 12000 字符时自动分块（map-reduce）：
- **auto-runner**：逐块生成中间文件（可恢复），再汇总成 `summary.md`
- **interactive-agent**：手动逐块总结，再汇总

## 总结类别

11 类模板，自动判类（也可 `--category` 指定）：

investment-finance / novel / business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle / general（兜底）

每类有独立模板文件（`src/podtranscribe/templates/*.md`），可编辑修改。

## 输出目录结构

```
~/Podcasts/                              ← 默认输出目录（可配置）
├── manifest.json                        ← 去重记录
├── subscriptions.yaml                   ← 订阅列表
└── <播客名>/
    └── <日期-标题-hash>/
        ├── audio.m4a                    ← 下载的音频
        ├── transcript.md                ← 逐字稿
        ├── summary_request.md           ← 总结请求包
        └── summary.md                   ← 最终总结
```

## 测试

```bash
pytest -v                        # 单元测试（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS + 小宇宙集成测试
```

## License

MIT，见 [LICENSE](LICENSE)。
