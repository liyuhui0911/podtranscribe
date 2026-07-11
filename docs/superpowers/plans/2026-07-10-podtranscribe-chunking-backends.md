# PodTranscribe 分块与多 Backend 实现记录（Plan 3）

> **状态：已完成。** 本文件记录 Plan 3 的范围、已做功能、未做项与已知限制。

## 范围

Plan 3 覆盖三个主题：

1. **长逐字稿 map-reduce 分块**：超过阈值时自动拆分逐字稿，生成分块 prompt 目录。
2. **多 backend registry**：`TRANSCRIBERS` dict 注册可用转写引擎，`get_transcriber(name)` 查找。
3. **安装器**：`podtranscribe install` 命令，建 venv + 按平台装本地引擎。

## 已做功能

- `summary.chunk_transcript(text, max_chars)`：按段落/句子边界分块，超长无标点句硬切。
- `summary.prepare_summary`：长逐字稿（>12000 字符默认）生成 `summary_request/` 目录（`00_aggregate_prompt.md` + `chunk_01.md … chunk_N.md`）；短逐字稿仍用单个 `summary_request.md`。切换格式时自动清理旧产物。
- `summary.summarize`：支持目录型请求，返回 pending + map-reduce 指引。
- `TRANSCRIBERS` registry：注册 `faster-whisper` 和 `mlx-whisper`；`get_transcriber` 按名查找。
- `cmd_transcribe` 用 `get_transcriber(cfg.default_backend)` 而非硬编码。
- `installer.install`：建 venv（`cfg.cache_dir/venv`）+ 从本地仓库 pip install（`pip install /path/to/repo[extra]`，非 PyPI）+ smoke test。macOS 装 mlx，Linux 装 faster。
- `cmd_process`：已有 `transcript.md` 的单集跳过转写，已有 `summary.md` 的整体跳过。

## 未做项

- **API backend stubs（openai-api / aliyun）**：stub 类已实现（`openai_api.py`、`aliyun_paraformer.py`），但从 `TRANSCRIBERS` 移除，留 Plan 4 实现完整 API 调用后注册。
- **WhisperX**：未加（依赖 pyannote + HuggingFace token，安装器需引导）。
- **子进程/API runner**：`summarize` 仍只支持 `interactive-agent`（pending），其它 runner 留 Plan 4。
- **分块阈值可配**：当前 `max_chars` 是函数参数（默认 12000），未通过 config 暴露。

## 测试结果

```
~/.cache/podtranscribe/venv/bin/python -m pytest -q
130 passed, 2 skipped in 0.25s
```

新增测试：`test_summary.py` 的分块/目录输出/旧产物清理测试，`test_registry.py` 的 registry 测试，`test_installer.py` 的本地安装测试，`test_cli.py` 的 mlx-whisper backend + install 命令测试。

## 已知限制

- 安装器只装本地引擎（API backend 留 Plan 4）；`install` 命令无 `--api`/`--both` 选项。
- `prepare_summary` 的分块阈值（12000 字符）是硬编码默认值，未通过 config 配置。
- `cmd_process` 跳过已有 `transcript.md` 时不校验内容完整性（空文件也会跳过）。
- OpenAI/Aliyun stub 类的 import 保留在 `transcribers/__init__.py`（供 Plan 4 注册），但不在 registry 中。
