# PodTranscribe

Agent 无关的播客转写 + 总结 skill。给一个播客链接（RSS / Apple Podcasts）-> 下载 -> 转写 -> 总结。

> **边界：** 本 README 面向人类和 GitHub。执行 skill 的 agent 只读 `SKILL.md`--本 README 不要求 agent 读。

## 安装（Plan 1-3）

```bash
# Linux
pip install -e ".[faster]"
# macOS (Apple Silicon)
pip install -e ".[mlx]"
```

或用内置 installer（建 venv + 按平台装本地引擎）：

```bash
podtranscribe install --config <cfg>
```

## 用法

```bash
# 完整按需流水线（默认只处理最新一集）。
# 用 interactive-agent runner 时，总结留为 pending，由宿主 agent 来写；写完 summary.md 后跑 complete-summary 标记完成。
# 已有 transcript.md 的单集会跳过转写；已有 summary.md 的单集整体跳过。
podtranscribe process <rss-或-apple-url> --config config/config.example.yaml

# 选集：默认最新一集；--limit N 最近 N 集；--all 全部
podtranscribe download <url> --latest --config <cfg>
podtranscribe download <url> --limit 3 --config <cfg>
podtranscribe download <url> --all --config <cfg>

# 分步：
podtranscribe transcribe <episode-dir> --config <cfg>
podtranscribe prepare-summary <episode-dir> --category <slug> --config <cfg>
podtranscribe summarize <episode-dir> --config <cfg>
podtranscribe complete-summary <episode-dir> --config <cfg>   # agent 写完 summary.md 后标记 succeeded

# 订阅 + 定时检查
podtranscribe subscribe add <url> --category <slug> --interval 1d --config <cfg>
podtranscribe subscribe list --config <cfg>
podtranscribe subscribe remove <url> --config <cfg>
podtranscribe check --config <cfg>                      # 手动检查到期订阅（通常由调度器跑）
podtranscribe install-scheduler --interval-hours 1 --config <cfg>   # 装每小时定时任务
podtranscribe uninstall-scheduler                       # 卸载定时任务
```

## 长逐字稿分块

当逐字稿超过 12000 字符（默认阈值）时，`prepare-summary` 会生成 `summary_request/` 目录而非单个 `.md` 文件：

```
episode_dir/
  summary_request/
    00_aggregate_prompt.md   # map-reduce 汇总指引
    chunk_01.md              # 分块 1
    chunk_02.md              # 分块 2
    ...
```

agent 逐块总结（map），再汇总成 `summary.md`（reduce）。短逐字稿仍用单个 `summary_request.md`。

## 后端

| backend | 平台 | 安装 extra |
|---------|------|-----------|
| faster-whisper | Linux/通用 | `.[faster]` |
| mlx-whisper | macOS (Apple Silicon) | `.[mlx]` |

`config.default_backend` 指定使用哪个（`faster-whisper` 或 `mlx-whisper`）。OpenAI API / 阿里云 Paraformer 将在 Plan 4 实现。

## 测试

```bash
pytest -v                       # 单测（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS 集成测试
```

## 状态

Plan 1-3 已实现。已有 RSS/Apple 下载、faster-whisper + mlx-whisper 转写、长逐字稿 map-reduce 分块、订阅与定时调度、`interactive-agent` 总结请求包、`complete-summary` 标记完成。Plan 4（小宇宙 adapter、API backend、更多 runner、完整开源打包）待实现。见 `docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md`。
