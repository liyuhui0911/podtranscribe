---
name: podtranscribe
description: 当用户给一个播客链接（RSS / Apple Podcasts / 小宇宙 xiaoyuzhoufm.com）要逐字稿或总结，或想跑转写流水线时使用。本 skill 提供 CLI 做下载+转写+生成总结请求包。配了 runner（openai-api / custom-command / claude-cli）时 summarize 自动出 summary.md；没配（interactive-agent）时留 pending，由宿主 agent 读完 summary_request.md 后自己写，再用 complete-summary 标记完成。
---

# PodTranscribe

## 自检（首次使用）
1. 跑 `podtranscribe --help`。若报 "command not found"：先在仓库根目录跑 `python -m pip install -e ".[faster]"`（macOS Apple Silicon 用 `.[mlx]`），装好 CLI 后再跑 `podtranscribe install --local`（自动建 venv + 装引擎）。
2. 选引擎：`podtranscribe install --local`（本地，免费，macOS=mlx-whisper / Linux=faster-whisper）或 `--api`（云端付费，OpenAI + 阿里云 DashScope，需 API key）或 `--both`（全部）。
3. 如果用 API 转写（openai-api / aliyun），在 config 的 `api_keys` 里填对应的 key；如果用 API 总结 runner（openai-api），同样填 `api_keys.openai`。阿里云 aliyun backend 需要音频的原始公网 URL（从 RSS/小宇宙下载时自动获取 enclosure URL），无需额外配置 OSS。
4. 检查 config（默认 `~/Podcasts/config.yaml`）。不存在则从 `config/config.example.yaml` 复制一份再改。

## 工作流
1. 跑 `podtranscribe process <url> --config <cfg>`：下载最新一集 + 转写 + 生成 summary request。
2. **auto-runner（openai-api / custom-command / claude-cli）**：`summarize` 自动调用 runner 生成 `summary.md`，无需手动写。
3. **interactive-agent（默认）**：`summarize` 留 pending。读 `<episode_dir>/summary_request.md`，按模板和字数要求写 `<episode_dir>/summary.md`，再跑 `podtranscribe complete-summary <episode_dir> --config <cfg>`。

## 分块请求处理
当逐字稿超过 12000 字符时，`prepare-summary` 生成 `summary_request/` 目录（而非单个 `.md`）：
- **auto-runner**：map 阶段自动逐块生成 `chunk_N.summary.md`（已有则跳过，可恢复）；reduce 阶段汇总所有 chunk 摘要生成 `summary.md`。
- **interactive-agent**：手动逐块总结 `chunk_N.md`，再汇总成 `summary.md`。

## 订阅行为
- `podtranscribe subscribe add <url> [--category <slug>] [--interval 1d]` 添加订阅。
- `podtranscribe check` 检查到期订阅的新单集并自动处理（download + transcribe + prepare-summary + summarize）。
- 配了 auto-runner 时，`check` 全自动出 `summary.md`；没配时新单集留 pending。

## 支持的链接
- RSS feed URL（通用）
- Apple Podcasts 链接（`podcasts.apple.com/...`）
- 小宇宙链接（`xiaoyuzhoufm.com/episode/...` 或 `xiaoyuzhoufm.com/podcast/...`）

## 命令
- `podtranscribe process <url> [--latest|--limit N|--all] [--config <cfg>]`
- `podtranscribe download <url> [--latest|--limit N|--all] [--config <cfg>]`
- `podtranscribe transcribe <episode_dir> [--config <cfg>]`
- `podtranscribe prepare-summary <episode_dir> [--category <slug>] [--config <cfg>]`
- `podtranscribe summarize <episode_dir> [--config <cfg>]`
- `podtranscribe complete-summary <episode_dir> [--config <cfg>]`
- `podtranscribe subscribe add <url> [--category <slug>] [--interval 1d] [--config <cfg>]`
- `podtranscribe subscribe list [--config <cfg>]`
- `podtranscribe subscribe remove <url> [--config <cfg>]`
- `podtranscribe check [--config <cfg>]`
- `podtranscribe install-scheduler [--interval-hours 1] [--config <cfg>]`
- `podtranscribe uninstall-scheduler`
- `podtranscribe install [--local|--api|--both] [--config <cfg>]`

## 类别
11 类：investment-finance / novel / business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle / general（兜底）。可用 `--category` 指定，否则按关键词自动判类。
