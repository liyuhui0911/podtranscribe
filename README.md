# PodTranscribe

Agent 无关的播客转写 + 总结 skill。给一个播客链接（RSS / Apple Podcasts）-> 下载 -> 转写 -> 总结。

> **边界：** 本 README 面向人类和 GitHub。执行 skill 的 agent 只读 `SKILL.md`--本 README 不要求 agent 读。

## 安装

```bash
# Linux
pip install -e ".[faster]"
# macOS (Apple Silicon)
pip install -e ".[mlx]"
# API 后端（OpenAI + 阿里云）
pip install -e ".[api]"
# 全部
pip install -e ".[faster,api]"   # Linux
pip install -e ".[mlx,api]"      # macOS
```

或用内置 installer（建 venv + 按需装引擎）：

```bash
podtranscribe install --local    # 本地引擎（faster-whisper / mlx-whisper）
podtranscribe install --api      # API 后端（openai + dashscope）
podtranscribe install --both     # 全部
podtranscribe install            # 交互式选择
```

## 用法

```bash
# 完整按需流水线（默认只处理最新一集）。
# 配了 auto-runner（openai-api / custom-command / claude-cli）时，summarize 自动出 summary.md。
# 用 interactive-agent（默认）时，总结留 pending，由宿主 agent 来写。
podtranscribe process <rss-或-apple-url> --config config/config.example.yaml

# 选集：默认最新一集；--limit N 最近 N 集；--all 全部
podtranscribe download <url> --latest --config <cfg>
podtranscribe download <url> --limit 3 --config <cfg>
podtranscribe download <url> --all --config <cfg>

# 分步：
podtranscribe transcribe <episode-dir> --config <cfg>
podtranscribe prepare-summary <episode-dir> --category <slug> --config <cfg>
podtranscribe summarize <episode-dir> --config <cfg>
podtranscribe complete-summary <episode-dir> --config <cfg>   # interactive-agent 写完 summary.md 后标记 succeeded

# 订阅 + 定时检查
podtranscribe subscribe add <url> --category <slug> --interval 1d --config <cfg>
podtranscribe subscribe list --config <cfg>
podtranscribe subscribe remove <url> --config <cfg>
podtranscribe check --config <cfg>                      # 检查到期订阅（通常由调度器跑）
podtranscribe install-scheduler --interval-hours 1 --config <cfg>
podtranscribe uninstall-scheduler
```

## 长逐字稿分块

当逐字稿超过 12000 字符（默认阈值）时，`prepare-summary` 会生成 `summary_request/` 目录：

```
episode_dir/
  summary_request/
    00_aggregate_prompt.md   # map-reduce 汇总指引
    chunk_01.md              # 分块 1
    chunk_02.md              # 分块 2
    ...
```

- **auto-runner**：逐块生成 `chunk_N.summary.md`（已有则跳过，可恢复），再汇总成 `summary.md`。
- **interactive-agent**：手动逐块总结，再汇总。

## 转写后端

| backend | 平台 | 安装 extra | 限制 |
|---------|------|-----------|------|
| faster-whisper | Linux/通用 | `.[faster]` | - |
| mlx-whisper | macOS (Apple Silicon) | `.[mlx]` | - |
| openai-api | OpenAI Whisper API | `.[api]` | 25MB 文件限制 |
| aliyun | 阿里云 Paraformer | `.[api]` | 实验性，当前 CLI 不支持本地文件（需公开 HTTPS URL） |

`config.default_backend` 指定使用哪个。

## 总结 Runner

| runner | 说明 | 配置 |
|--------|------|------|
| interactive-agent（默认） | 宿主 agent 手动写总结 | - |
| openai-api | OpenAI Chat Completions API | `api_keys.openai` + `runners.openai-api.model` |
| custom-command | 自定义 shell 命令（stdin 喂 prompt） | `runners.custom-command.command` |
| claude-cli | 调用 `claude -p <prompt>` | `runners.claude-cli.command` |

```yaml
runner: openai-api
runners:
  openai-api:
    model: gpt-4o-mini
    timeout_seconds: 300
  custom-command:
    command: cat
    shell: false
  claude-cli:
    command: claude
    timeout_seconds: 300
```

## 类别

11 类模板：investment-finance / novel / business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle / general（兜底）。

## 数据源

- RSS（兜底，支持所有标准 RSS feed）
- Apple Podcasts
- 小宇宙（xiaoyuzhou.fm）：暂不支持，抛清晰错误（详见 `docs/superpowers/spikes/xiaoyuzhou-rss-spike.md`）

## 测试

```bash
pytest -v                       # 单测（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS 集成测试
```

## License

MIT，见 [LICENSE](LICENSE)。
