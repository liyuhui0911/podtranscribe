---
name: podtranscribe
description: 当用户给一个播客链接（RSS / Apple Podcasts）要逐字稿或总结，或想跑转写流水线时使用。本 skill 提供 CLI 做下载+转写+生成总结请求包；最终总结由当前 agent 读完 summary_request.md 后自己写，再用 complete-summary 标记完成。
---

# PodTranscribe（Plan 1-3）

## 自检（首次使用）
1. 跑 `podtranscribe --help`。若报 "command not found"：建 venv 并 `pip install -e ".[faster]"`（Linux）或 `pip install -e ".[mlx]"`（macOS）（若项目在 iCloud 同步目录，venv 须放 iCloud 外，如 `~/.cache/podtranscribe/venv`）。或跑 `podtranscribe install` 自动建 venv + 装本地引擎。
2. 检查 config（默认 `~/Podcasts/config.yaml`）。不存在则从 `config/config.example.yaml` 复制一份再改。

## 工作流
1. 跑 `podtranscribe process <url> --config <cfg>`：下载最新一集 + 转写 + 生成 `summary_request.md`（总结留 pending）。
2. 读 `<episode_dir>/summary_request.md`，按里面的模板和字数要求，写 `<episode_dir>/summary.md`。
3. 跑 `podtranscribe complete-summary <episode_dir> --config <cfg>`，把 manifest 的 summary 阶段标记为 succeeded。
4. 总结由当前 agent 完成；MVP 不在 CLI 里自动出总结。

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
- `podtranscribe check [--config <cfg>]`  # 检查到期订阅的新单集并处理
- `podtranscribe install-scheduler [--interval-hours 1] [--config <cfg>]`
- `podtranscribe uninstall-scheduler`
- `podtranscribe install [--config <cfg>]`  # 建 venv + 装本地引擎

## 类别
见 `src/podtranscribe/templates/_meta.yaml`：investment-finance / novel / general（兜底）。可用 `--category` 指定，否则按关键词自动判类，无命中用 general。

## 状态
Plan 1-3 已实现。已有 RSS/Apple 下载、faster-whisper + mlx-whisper 转写、长逐字稿分块、订阅与定时调度、`interactive-agent` 总结请求包、`complete-summary` 标记完成。Plan 4（小宇宙、API backend、更多 runner、完整开源打包）待实现。见 `docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md`。
