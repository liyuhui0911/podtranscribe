# PodTranscribe

Agent 无关的播客转写 + 总结 skill。给一个播客链接（RSS / Apple Podcasts）-> 下载 -> 转写 -> 总结。

> **边界：** 本 README 面向人类和 GitHub。执行 skill 的 agent 只读 `SKILL.md`--本 README 不要求 agent 读。

## 安装（Plan 1 MVP）

```bash
pip install -e ".[faster]"
```

## 用法

```bash
# 完整按需流水线（默认只处理最新一集）。
# 用 interactive-agent runner 时，总结留为 pending，由宿主 agent 来写；写完 summary.md 后跑 complete-summary 标记完成。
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
podtranscribe check --config <cfg>                      # 手动检查到期订阅（通常由调度器跑）
podtranscribe install-scheduler --interval-hours 1 --config <cfg>   # 装每小时定时任务
```

## 测试

```bash
pytest -v                       # 单测（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS 集成测试
```

## 状态

4 个计划中的 Plan 1（MVP）。订阅/调度、长逐字稿分块、更多 backend、小宇宙、完整开源打包在后续计划。见 `docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md`。
