# PodTranscribe

播客转写 + 总结工具。给一个播客链接（RSS / Apple Podcasts / 小宇宙 xiaoyuzhoufm.com），自动下载音频 → 生成逐字稿 → 按类别模板总结。支持订阅播客定时自动处理。

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/liyuhui0911/podtranscribe.git
cd podtranscribe
```

### 2. 创建虚拟环境

```bash
python3 -m venv ~/.cache/podtranscribe/venv
source ~/.cache/podtranscribe/venv/bin/activate
```

> **⚠️ macOS 注意**：如果项目在 `~/Documents`（iCloud 同步目录），venv 必须放 iCloud 外（如上面的 `~/.cache/podtranscribe/venv`），否则 iCloud 会弄坏安装。

### 3. 安装

**macOS（Apple Silicon）：**
```bash
pip install -e ".[mlx]"
```

**Linux：**
```bash
pip install -e ".[faster]"
```

**只用 API（不装本地引擎）：**
```bash
pip install -e ".[api]"
```

**全部安装（macOS 开发）：**
```bash
pip install -e ".[mlx,api,dev]"
```

或用内置安装器（自动建 venv + 按需装引擎 + smoke test）：
```bash
podtranscribe install --local    # 本地引擎（macOS=mlx-whisper, Linux=faster-whisper）
podtranscribe install --api      # API 后端（openai + dashscope）
podtranscribe install --both     # 全部
```

### 4. 配置

```bash
cp config/config.example.yaml ~/Podcasts/config.yaml
```

编辑 `~/Podcasts/config.yaml`：

```yaml
data_dir: ~/Podcasts                       # 输出存放目录
default_backend: faster-whisper             # faster-whisper / mlx-whisper / openai-api / aliyun
whisper_model_size: small                  # tiny/base/small/medium/large-v3（越大越准越慢）
runner: interactive-agent                   # interactive-agent / openai-api / custom-command / claude-cli
api_keys:
  openai: ""                               # OpenAI API key（用 openai-api 时填）
  aliyun: ""                               # 阿里云 DashScope API key（用 aliyun 时填）
```

### 5. 运行

```bash
# 下载 + 转写 + 生成总结请求包（默认处理最新一集）
podtranscribe process "https://www.xiaoyuzhoufm.com/episode/xxx" --config ~/Podcasts/config.yaml

# 查看产物
ls ~/Podcasts/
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
