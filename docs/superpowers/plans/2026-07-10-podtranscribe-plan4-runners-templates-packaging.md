# PodTranscribe Plan 4（Runners+模板+小宇宙+API backend+打包）v2

> **给执行 agent：** superpowers:subagent-driven-development 或 executing-plans。`- [ ]` 跟踪。

**目标：** 补全：summary runner（openai-api/custom-command/claude-cli）、10 类模板、小宇宙 spike+adapter、API 转写 backend（openai-api/aliyun 真实现）、installer 恢复 API 安装、开源包装。

**架构：** runner `run(prompt)->str`，CLI 编排 map-reduce（中间产物可恢复）。runner config 结构化 `runners:` section。小宇宙先 spike 产出文档，无论成功失败都建隔离 adapter。API backend 处理文件大小限制。

**venv：** `~/.cache/podtranscribe/venv`。测试 `~/.cache/podtranscribe/venv/bin/python -m pytest`。工作目录 `/Users/vincent/Documents/PodTranscribe`。当前基线 **130 passed + 2 skipped**。

---

## 文件结构

```
src/podtranscribe/
├── runners/
│   ├── __init__.py            # 修改：RUNNERS 注册表 + get_runner(name, cfg)
│   ├── openai_api.py           # 新建：OpenAI Chat API runner
│   ├── custom_command.py       # 新建：shlex.split + shell=False
│   └── claude_cli.py           # 新建
├── sources/
│   └── xiaoyuzhou.py          # 新建：隔离 adapter（spike 后定内容）
├── transcribers/
│   ├── openai_api.py           # 修改：真实现 OpenAI Audio API
│   └── aliyun_paraformer.py    # 修改：真实现 dashscope Transcription
│   └── __init__.py             # 修改：注册 openai-api + aliyun 回 TRANSCRIBERS
├── summary.py                  # 修改：summarize() 用 runner + map-reduce 中间产物
├── config.py                   # 修改：结构化 runners config
└── templates/                  # 修改：_meta.yaml 10类 + 新建 8 模板
docs/superpowers/spikes/
└── xiaoyuzhou-rss-spike.md    # 新建：spike 记录
agents/openai.yaml              # 新建：skill-creator 规范格式
platform/generic-system-prompt.md # 新建
LICENSE                         # 新建：MIT
```

---

## 任务 1：Runner 注册表 + 结构化 config + openai-api runner

**文件：** `runners/__init__.py`（修改）、`runners/openai_api.py`（新建）、`config.py`（修改）、`tests/runners/test_openai_api.py`（新建）

**config 改成结构化 `runners:` section**（点4）：
```yaml
runner: openai-api
runners:
  openai-api:
    model: gpt-4o-mini
    timeout_seconds: 300
  custom-command:
    command: "cat"  # 示例
    timeout_seconds: 300
    shell: false
  claude-cli:
    command: claude
    timeout_seconds: 300
```

Config dataclass 加 `runners_config: dict = field(default_factory=dict)`。`load_config` 读 `runners:` section。

`runners/__init__.py`：
```python
from .base import Runner
from .interactive_agent import InteractiveAgentRunner
from .openai_api import OpenAIAPIRunner
from .custom_command import CustomCommandRunner
from .claude_cli import ClaudeCLIRunner

RUNNERS = {
    "interactive-agent": InteractiveAgentRunner,
    "openai-api": OpenAIAPIRunner,
    "custom-command": CustomCommandRunner,
    "claude-cli": ClaudeCLIRunner,
}

def get_runner(name: str, cfg) -> Runner:
    cls = RUNNERS.get(name)
    if cls is None:
        raise ValueError(f"unknown runner '{name}'; available: {list(RUNNERS.keys())}")
    return cls(cfg)
```

`runners/openai_api.py`（点4 结构化 config）：
```python
class OpenAIAPIRunner(Runner):
    name = "openai-api"
    def __init__(self, cfg):
        self.cfg = cfg
        rc = cfg.runners_config.get("openai-api", {})
        self.model = rc.get("model", "gpt-4o-mini")
        self.timeout = rc.get("timeout_seconds", 300)
        self._client = None
    def run(self, prompt: str) -> str:
        key = self.cfg.api_keys.get("openai", "")
        if not key:
            raise ValueError("openai-api runner 需要 config api_keys.openai")
        from openai import OpenAI
        if self._client is None:
            self._client = OpenAI(api_key=key)
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            timeout=self.timeout,
        )
        return resp.choices[0].message.content
```

**测试**：mock OpenAI client，验证 run() 返回文本；无 key 抛 ValueError。

---

## 任务 2：custom-command runner（shlex.split + shell=False）（点5）

**文件：** `runners/custom_command.py`（新建）、`tests/runners/test_custom_command.py`

```python
import shlex, subprocess
from .base import Runner

class CustomCommandRunner(Runner):
    name = "custom-command"
    def __init__(self, cfg):
        rc = cfg.runners_config.get("custom-command", {})
        self.command = rc.get("command", "")
        self.timeout = rc.get("timeout_seconds", 300)
        self.shell = rc.get("shell", False)
    def run(self, prompt: str) -> str:
        if not self.command:
            raise ValueError("custom-command runner 需要 runners.custom-command.command")
        if self.shell:
            result = subprocess.run(self.command, shell=True, input=prompt,
                                   capture_output=True, text=True, timeout=self.timeout)
        else:
            args = shlex.split(self.command)
            result = subprocess.run(args, input=prompt, capture_output=True,
                                   text=True, timeout=self.timeout)
        if result.returncode != 0:
            raise RuntimeError(f"custom-command failed (rc={result.returncode}): {result.stderr}")
        return result.stdout
```

**测试**：mock subprocess，验证 shlex.split（非 shell）；shell=True 模式；无 command 抛 ValueError。

---

## 任务 3：claude-cli runner

**文件：** `runners/claude_cli.py`（新建）、`tests/runners/test_claude_cli.py`

```python
import subprocess
from .base import Runner

class ClaudeCLIRunner(Runner):
    name = "claude-cli"
    def __init__(self, cfg):
        rc = cfg.runners_config.get("claude-cli", {})
        self.command = rc.get("command", "claude")
        self.timeout = rc.get("timeout_seconds", 300)
    def run(self, prompt: str) -> str:
        result = subprocess.run(
            [self.command, "-p", prompt],
            capture_output=True, text=True, timeout=self.timeout
        )
        if result.returncode != 0:
            raise RuntimeError(f"claude-cli failed: {result.stderr}")
        return result.stdout
```

**测试**：mock subprocess，验证 `claude -p <prompt>` 被调用。

---

## 任务 4：summarize() 用 runner + map-reduce 中间产物（点9）

**文件：** `summary.py`（修改）、`cli.py`（修改 cmd_summarize 传 cfg）、`tests/test_summary.py`（追加）

**map-reduce 带中间文件**（点9）：
- 单段（`summary_request.md`）：`runner.run(prompt)` -> 写 `summary.md` -> succeeded。
- 分块（`summary_request/`）：
  - map：每块 `runner.run(chunk_N.md 内容)` -> 写 `summary_request/chunk_N.summary.md`（已有则跳过，可恢复）。
  - reduce：`runner.run(00_aggregate_prompt.md 内容 + 所有 chunk_N.summary.md)` -> 写 `summary.md` -> succeeded。
- interactive-agent：保持 pending。

```python
def summarize(episode_dir, runner_name, cfg=None):
    req = Path(episode_dir) / "summary_request.md"
    req_dir = Path(episode_dir) / "summary_request"
    if not req.exists() and not req_dir.is_dir():
        raise FileNotFoundError(...)
    if runner_name in (None, "interactive-agent"):
        return SummarizeResult(status="pending", ...)
    runner = get_runner(runner_name, cfg)
    if req_dir.is_dir():
        # map: 每块
        for chunk in sorted(req_dir.glob("chunk_*.md")):
            summary_file = chunk.with_suffix(".summary.md")  # chunk_01.summary.md
            if summary_file.exists():
                continue  # 已完成，跳过（可恢复）
            chunk_prompt = chunk.read_text(encoding="utf-8")
            result = runner.run(chunk_prompt)
            summary_file.write_text(result, encoding="utf-8")
        # reduce
        chunk_summaries = [f.read_text(encoding="utf-8")
                          for f in sorted(req_dir.glob("chunk_*.summary.md"))]
        agg_prompt = (req_dir / "00_aggregate_prompt.md").read_text(encoding="utf-8")
        agg_prompt += "\n\n---\n\n" + "\n\n---\n\n".join(chunk_summaries)
        summary_text = runner.run(agg_prompt)
    else:
        summary_text = runner.run(req.read_text(encoding="utf-8"))
    (Path(episode_dir) / "summary.md").write_text(summary_text, encoding="utf-8")
    return SummarizeResult(status="succeeded", summary_path=str(Path(episode_dir)/"summary.md"),
                          message="summary done")
```

`cmd_summarize` 改签名：`summary.summarize(ep_dir, cfg.runner, cfg=cfg)`。

**测试**：mock runner，验证单段 -> summary.md；分块 -> chunk_N.summary.md + summary.md；已有 chunk_N.summary.md 时跳过；interactive-agent pending。

---

## 任务 5：10 类模板补全

**文件：** `_meta.yaml`（修改）、8 个新模板文件、`tests/test_summary.py`（追加）

`_meta.yaml` 加 8 类（参考 spec §9c 字数）：
- business-management（700-1000）、philosophy（800-1200）、psychology-growth（700-1000）、history-biography（800-1100）、social-science（600-900）、science-tech（600-900）、education-learning（500-800）、health-lifestyle（500-800）

每个模板含总结结构 + 约束（参考 spec §9c 侧重）。

**测试**：`load_meta()` 返回 11 类；各类 classify 关键词命中；`prepare_summary` 各类模板可用。

---

## 任务 6：小宇宙 spike + 隔离 adapter（点1+2）

**步骤 1：spike**（产出 `docs/superpowers/spikes/xiaoyuzhou-rss-spike.md`）
- 测试日期、样例链接（如 `https://www.xiaoyuzhou.fm/podcast/xxxxxxxx`）
- 尝试 `feeds.xiaoyuzhou.fm`、页面源码搜索 RSS link、API 端点
- 记录：是否需要登录、是否有公开 RSS、最终决策（可用/不可用）
- 用 `requests.get` 实际请求（可联网 `RUN_INTEGRATION=1`）

**步骤 2：隔离 adapter**（无论 spike 成功与否都建 `sources/xiaoyuzhou.py`）
- **spike 成功（有 RSS）**：`XiaoyuzhouSource(RSSSource)`，detect 小宇宙 URL，__init__ 解析 RSS URL，复用 RSS 逻辑。
- **spike 失败（无 RSS）**：`XiaoyuzhouSource(SourceAdapter)`，detect=True，__init__/list_episodes 明确抛 `ValueError("小宇宙暂不支持，请用 RSS/Apple；详见 spike 文档")`。
- `get_source`：移除现有 ValueError 检查，注册 XiaoyuzhouSource 到 SOURCES（在 RSS 之前）。

**测试**：detect 正确；有 RSS 时 list_episodes 正常（mock）；无 RSS 时抛清晰错误。

---

## 任务 7：API 转写 backend 真实现（点7+8）

**文件：** `transcribers/openai_api.py`（修改）、`transcribers/aliyun_paraformer.py`（修改）、`transcribers/__init__.py`（注册回）、`pyproject.toml`（[api] 加 dashscope）

**openai_api.py**（OpenAI Audio Transcription API + 文件大小限制 点8）：
```python
class OpenAITranscriber(Transcriber):
    name = "openai-api"
    def __init__(self, model_size="whisper-1", cfg=None, **kwargs):
        self.cfg = cfg
    def transcribe(self, audio_path):
        key = self.cfg.api_keys.get("openai", "")
        if not key:
            raise ValueError("openai-api 需 api_keys.openai")
        # OpenAI Audio API 限制 25MB
        size = audio_path.stat().st_size
        if size > 25 * 1024 * 1024:
            raise ValueError(f"音频 {size/1024/1024:.1f}MB 超过 OpenAI API 25MB 限制，请用本地 backend（faster-whisper / mlx-whisper）")
        from openai import OpenAI
        client = OpenAI(api_key=key)
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(model="whisper-1", file=f)
        return Transcript(text=resp.text, segments=[])
```

**aliyun_paraformer.py**（dashscope Transcription API，完整实现 点7）：
```python
class AliyunTranscriber(Transcriber):
    name = "aliyun"
    def __init__(self, model_size="paraformer-v2", cfg=None, **kwargs):
        self.cfg = cfg
    def transcribe(self, audio_path):
        key = self.cfg.api_keys.get("aliyun", "")
        if not key:
            raise ValueError("aliyun 需 api_keys.aliyun")
        import dashscope
        from dashscope.audio import asr
        dashscope.api_key = key
        # Transcription API 需要文件 URL（不支持本地路径）
        # 先上传本地文件
        file_urls = [str(audio_path.resolve())]
        # 尝试用 file:// 协议（dashscope 可能不支持），或提示需要 URL
        # 实际：dashscope Transcription 需要 https URL，本地文件需先上传
        # 限制：如果音频不可 URL 访问，提示用户
        resp = asr.Transcription.call(
            model="paraformer-v2",
            file_urls=file_urls,
            # 若 file:// 不支持，抛清晰错误提示
        )
        if resp.status_code != 200:
            raise RuntimeError(f"aliyun transcription failed: {resp.message}")
        # 解析结果
        result = resp.output.get("results", [{}])[0]
        text = result.get("transcription_url", "")  # 可能需要 fetch URL
        # Transcription 返回的是结果 URL，需要 GET 获取文本
        import requests
        text = requests.get(result["transcription_url"]).text
        return Transcript(text=text, segments=[])
```

> **注意**：dashscope `Transcription` API 是异步的（`async_call` + `wait`），但 `call()` 是同步封装（阻塞直到完成）。`file_urls` 需要 HTTPS URL，不支持本地 file:// 路径。本地音频需要先上传（如用 OSS 或其它方式）。Plan 4 先实现基本流程 + 文件大小/URL 限制的明确报错；完整的本地文件上传流程留后续优化。

**注册回 TRANSCRIBERS**（加 `"openai-api": OpenAITranscriber, "aliyun": AliyunTranscriber`）。`pyproject.toml` `[api]` 改为 `["openai>=1.0", "dashscope>=1.10"]`。

**测试**：mock OpenAI client（transcriptions.create）；mock dashscope（Transcription.call）；无 key 抛 ValueError；超 25MB 报错（openai）；本地文件 URL 提示（aliyun）。

---

## 任务 8：installer 恢复 API 安装（点6）

**文件：** `installer.py`（修改）、`cli.py`（修改 install 命令）、`tests/test_installer.py`（修改）

- 恢复 `install --api` / `--both` / `--local`（默认 interactive prompt）。
- API：装 `[api]` extra（openai + dashscope），smoke test `import openai` + `import dashscope`。
- `_SMOKE_MODULES` 加 `"api": ("openai", "dashscope")`。
- installer 用本地仓库路径（`Path(__file__).resolve().parents[2]`，已在 Plan 3 fix 中改好）。

**测试**：mock pip/subprocess，验证 --api 装了 openai+dashscope；--both 装了 local+api。

---

## 任务 9：开源包装文件（点3+11）

**文件：** `LICENSE`（MIT）、`agents/openai.yaml`、`platform/generic-system-prompt.md`、`SKILL.md`（更新）、`README.md`（更新）

**agents/openai.yaml**（点3，读 skill-creator 确认格式）：
- 先读 `/Users/vincent/.claude/skills/skill-creator/references/` 看有无 openai.yaml 规范。
- 至少包含：`name`、`display_name`、`short_description`、`default_prompt`（与 SKILL.md 一致）。

**SKILL.md**（点11，保持薄）：
- agent 执行工作流（process -> read summary_request -> write summary.md -> complete-summary）
- auto-runner vs interactive-agent 分支（配了 runner 时 summarize 自动出 summary.md；没配时 pending）
- 分块请求处理（summary_request/ 目录 -> 逐块总结后汇总）
- 订阅行为（check 自动处理新单集；runner 配了自动总结，没配留 pending）
- **不塞** README 级安装说明（README 面向人类）

**platform/generic-system-prompt.md**：通用系统提示模板（给 Coze/Dify/扣子粘贴改编），含工作流 + 命令 + 安装自检。

**LICENSE**：MIT，`Copyright (c) 2026 PodTranscribe contributors`。

---

## Plan 4 完成 - 检查清单（含 CLI smoke test 点12）

- [ ] `pytest -v` 全过（基线 130 + Plan 4 新增）
- [ ] `podtranscribe --help` 显示 process/download/transcribe/prepare-summary/summarize/complete-summary/subscribe/check/install/install-scheduler/uninstall-scheduler
- [ ] runner 注册表 4 个（interactive-agent / openai-api / custom-command / claude-cli）
- [ ] `runner=custom-command` 端到端：`summarize` 生成 summary.md（mock subprocess）
- [ ] `summarize` 用 openai-api runner -> summary.md（mock OpenAI）
- [ ] `summarize` 分块 -> chunk_N.summary.md 中间文件 + summary.md（mock runner）
- [ ] 已有 chunk_N.summary.md 时跳过（可恢复）
- [ ] interactive-agent 仍 pending
- [ ] 10 类模板 + general = 11 类
- [ ] 小宇宙 spike 文档 `docs/superpowers/spikes/xiaoyuzhou-rss-spike.md` 存在，含日期/链接/结果/决策
- [ ] 小宇宙 URL 返回明确 unsupported 或 RSS adapter 可解析
- [ ] API 转写 backend（openai-api / aliyun）真实现 + 注册回 TRANSCRIBERS
- [ ] `default_backend=openai-api` mock API 走 `transcribe` CLI
- [ ] OpenAI Audio 超 25MB 明确报错
- [ ] pyproject `[api]` extra 含 openai + dashscope
- [ ] `install --api` 装 openai+dashscope，smoke test 两个包
- [ ] LICENSE / agents/openai.yaml（skill-creator 格式）/ platform/generic-system-prompt.md 存在
- [ ] SKILL.md 薄但含 auto-runner 分支 + 分块处理 + 订阅行为

**不做：** codex-cli runner（待确认）、whisperx backend（需 pyannote HF token）、Windows、Web UI、阿里云本地文件上传流程（留后续）。
