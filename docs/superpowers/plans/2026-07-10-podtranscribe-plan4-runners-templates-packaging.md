# PodTranscribe 小宇宙+Runners+模板+打包实现计划（Plan 4）

> **给执行 agent：** 必需子技能：superpowers:subagent-driven-development 或 superpowers:executing-plans。步骤用 `- [ ]` 跟踪。

**目标：** 补全剩余功能：summary runner（openai-api/custom-command/claude-cli，让 check 能自动出总结）、10 类模板、小宇宙 adapter（spike + graceful/API）、API 转写 backend（openai-api/aliyun 真实现）、开源包装文件（LICENSE/agents/openai.yaml/platform/）。

**架构：** runner 抽象（spec §4）：`run(prompt) -> str`，CLI 编排分块 map-reduce。runner 注册表（类似 TRANSCRIBERS）。小宇宙 adapter 先 spike 验证 RSS，无则 graceful unsupported。API 转写 backend 真实现（OpenAI Audio API + 阿里云 Paraformer）。

**技术栈：** Python ≥3.10，`openai`（Chat API + Audio API）、`dashscope`（阿里云）、subprocess（custom-command/claude-cli）。

**venv 约定：** `~/.cache/podtranscribe/venv`。跑测试 `~/.cache/podtranscribe/venv/bin/python -m pytest`。工作目录 `/Users/vincent/Documents/PodTranscribe`。

---

## 文件结构

```
src/podtranscribe/
├── runners/
│   ├── __init__.py            # 修改：RUNNERS 注册表 + get_runner(name, cfg)
│   ├── base.py                # 不变
│   ├── interactive_agent.py    # 不变
│   ├── openai_api.py           # 新建：OpenAI Chat API runner
│   ├── custom_command.py       # 新建：subprocess runner
│   └── claude_cli.py           # 新建：claude -p runner
├── sources/
│   └── xiaoyuzhou.py          # 新建：小宇宙 adapter（spike 后定）
├── transcribers/
│   ├── openai_api.py           # 修改：真实现 OpenAI Audio API（不再 stub）
│   └── aliyun_paraformer.py    # 修改：真实现阿里云 Paraformer（不再 stub）
├── summary.py                  # 修改：summarize() 用 runner 产出 summary.md（单段 + map-reduce）
└── templates/
    ├── _meta.yaml              # 修改：10 类 + general
    ├── business-management.md  # 新建
    ├── philosophy.md           # 新建
    ├── psychology-growth.md    # 新建
    ├── history-biography.md    # 新建
    ├── social-science.md       # 新建
    ├── science-tech.md         # 新建
    ├── education-learning.md  # 新建
    └── health-lifestyle.md     # 新建
```

**新建仓库根文件**：`LICENSE`、`agents/openai.yaml`、`platform/generic-system-prompt.md`

---

## 任务 1：Runner 注册表 + openai-api runner

**文件：**
- 修改：`src/podtranscribe/runners/__init__.py`
- 创建：`src/podtranscribe/runners/openai_api.py`
- 测试：`tests/runners/test_openai_api.py`

**实现：**

`runners/__init__.py` 加注册表：
```python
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

`runners/openai_api.py`：
```python
class OpenAIAPIRunner(Runner):
    """OpenAI Chat API runner。run(prompt) -> summary text。"""
    name = "openai-api"

    def __init__(self, cfg):
        self.cfg = cfg
        self._client = None

    def run(self, prompt: str) -> str:
        key = self.cfg.api_keys.get("openai", "")
        if not key:
            raise ValueError("openai-api runner 需要 config api_keys.openai")
        from openai import OpenAI
        if self._client is None:
            self._client = OpenAI(api_key=key)
        resp = self._client.chat.completions.create(
            model=self.cfg.runner_model or "gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.choices[0].message.content
```

Config 加 `runner_model: str = ""`（可选，默认 gpt-4o-mini）。

**测试**：mock OpenAI client，验证 run() 返回总结文本；无 key 抛 ValueError。跑 `openai` 包未装时懒加载（类似 faster_whisper mock）。

---

## 任务 2：custom-command runner

**文件：**
- 创建：`src/podtranscribe/runners/custom_command.py`
- 测试：`tests/runners/test_custom_command.py`

```python
class CustomCommandRunner(Runner):
    """用户自定义命令：prompt 经 stdin 传入，stdout 返回总结。"""
    name = "custom-command"

    def __init__(self, cfg):
        self.cmd = cfg.runner_command  # config 新增字段

    def run(self, prompt: str) -> str:
        if not self.cmd:
            raise ValueError("custom-command runner 需要 config runner_command")
        result = subprocess.run(
            self.cmd, shell=True, input=prompt, capture_output=True, text=True, timeout=300
        )
        if result.returncode != 0:
            raise RuntimeError(f"custom-command failed: {result.stderr}")
        return result.stdout
```

Config 加 `runner_command: str = ""`。

**测试**：mock subprocess，验证 stdin/stdout；无 command 抛 ValueError。

---

## 任务 3：claude-cli runner

**文件：**
- 创建：`src/podtranscribe/runners/claude_cli.py`
- 测试：`tests/runners/test_claude_cli.py`

```python
class ClaudeCLIRunner(Runner):
    """调 claude CLI headless：claude -p '<prompt>'。"""
    name = "claude-cli"

    def __init__(self, cfg):
        self.cfg = cfg

    def run(self, prompt: str) -> str:
        result = subprocess.run(
            ["claude", "-p", prompt], capture_output=True, text=True, timeout=300
        )
        if result.returncode != 0:
            raise RuntimeError(f"claude-cli failed: {result.stderr}")
        return result.stdout
```

**测试**：mock subprocess，验证 `claude -p` 被调用。

---

## 任务 4：summarize() 用 runner 产出 summary.md

**文件：**
- 修改：`src/podtranscribe/summary.py`
- 测试：`tests/test_summary.py`（追加）

**实现**：改 `summarize()` 对非 interactive-agent runner：
- **单段**（`summary_request.md`）：读 prompt -> `runner.run(prompt)` -> 写 `summary.md` -> 返回 `succeeded`。
- **分块**（`summary_request/`）：map（每块 `runner.run`）-> reduce（`runner.run(aggregate_prompt + chunk_summaries)`）-> 写 `summary.md` -> `succeeded`。
- interactive-agent 保持现有行为（pending）。

```python
def summarize(episode_dir, runner_name, cfg=None):
    ...
    if runner_name in (None, "interactive-agent"):
        return SummarizeResult(status="pending", ...)
    runner = get_runner(runner_name, cfg)
    req_dir = Path(episode_dir) / "summary_request"
    if req_dir.is_dir():
        # map-reduce
        chunk_summaries = []
        for chunk_file in sorted(req_dir.glob("chunk_*.md")):
            chunk_prompt = chunk_file.read_text(encoding="utf-8")
            chunk_summaries.append(runner.run(chunk_prompt))
        agg_prompt = (req_dir / "00_aggregate_prompt.md").read_text(encoding="utf-8")
        agg_prompt += "\n\n" + "\n\n---\n\n".join(chunk_summaries)
        summary_text = runner.run(agg_prompt)
    else:
        summary_text = runner.run(req.read_text(encoding="utf-8"))
    (Path(episode_dir) / "summary.md").write_text(summary_text, encoding="utf-8")
    return SummarizeResult(status="succeeded", summary_path=str(...), message="summary done")
```

**测试**：mock runner，验证单段 -> summary.md；分块 -> map-reduce -> summary.md；interactive-agent 仍 pending。

**注意**：`cmd_summarize` 需传 `cfg` 给 `summarize()`（当前没传）。改签名 + 调用点。

---

## 任务 5：10 类模板补全

**文件：**
- 修改：`src/podtranscribe/templates/_meta.yaml`
- 创建 8 个模板文件（business-management / philosophy / psychology-growth / history-biography / social-science / science-tech / education-learning / health-lifestyle）

每个模板含：总结结构 + 约束。参考 spec §9c 类别表（侧重 + 字数）。

**测试**：`load_meta()` 返回 11 类（10 + general）；`classify` 各类关键词命中正确；`prepare_summary` 用各类模板生成请求包。

---

## 任务 6：小宇宙 spike + adapter

**文件：**
- 创建：`src/podtranscribe/sources/xiaoyuzhou.py`
- 修改：`src/podtranscribe/sources/__init__.py`
- 测试：`tests/sources/test_xiaoyuzhou.py`

**Spike 步骤**（先做，决定后续）：
1. 尝试 `https://www.xiaoyuzhou.fm/podcast/<id>` -> 看页面源码是否有 RSS link。
2. 尝试 `https://feeds.xiaoyuzhou.fm/podcast/<id>` 或类似 RSS 端点。
3. 若无 RSS：保持现有 graceful unsupported（get_source 的 ValueError），小宇宙 adapter = 空壳（detect True + 明确报错）。
4. 若有 RSS：`XiaoyuzhouSource(RSSSource)`（类似 AppleSource，解析 RSS URL 后用 RSS 逻辑）。

**adapter 实现**（有 RSS 时）：
```python
class XiaoyuzhouSource(RSSSource):
    platform = "xiaoyuzhou"
    @classmethod
    def detect(cls, url): return "xiaoyuzhou.fm" in url
    def __init__(self, url):
        # spike 发现的 RSS URL 构造逻辑
        rss_url = _resolve_xiaoyuzhou_rss(url)
        super().__init__(rss_url)
```

注册到 `get_source`（替换现有的 ValueError 检查）。

**若 spike 失败**（无 RSS）：保持 `get_source` 的 ValueError，adapter 文件只放 detect + 明确报错，加文档注释"小宇宙 v1 不支持，需 Plan 5 或手动 RSS"。

**测试**：spike 结果记录；detect 正确；有 RSS 时 list_episodes/download 正常；无 RSS 时 graceful error。

---

## 任务 7：API 转写 backend 真实现

**文件：**
- 修改：`src/podtranscribe/transcribers/openai_api.py`
- 修改：`src/podtranscribe/transcribers/aliyun_paraformer.py`
- 修改：`src/podtranscribe/transcribers/__init__.py`（注册回 TRANSCRIBERS）
- 修改：`pyproject.toml`（[api] extra 加 dashscope）
- 测试：`tests/transcribers/test_api_stubs.py`（改为真实现测试，mock API）

**openai_api.py**（OpenAI Audio Transcription API）：
```python
class OpenAITranscriber(Transcriber):
    name = "openai-api"
    def __init__(self, model_size="whisper-1", cfg=None, **kwargs):
        self.cfg = cfg
    def transcribe(self, audio_path):
        key = self.cfg.api_keys.get("openai", "")
        if not key: raise ValueError("openai-api 需 api_keys.openai")
        from openai import OpenAI
        client = OpenAI(api_key=key)
        with open(audio_path, "rb") as f:
            resp = client.audio.transcriptions.create(model="whisper-1", file=f)
        return Transcript(text=resp.text, segments=[])
```

**aliyun_paraformer.py**（阿里云 Paraformer via dashscope）：
```python
class AliyunTranscriber(Transcriber):
    name = "aliyun"
    def __init__(self, model_size="paraformer-v2", cfg=None, **kwargs):
        self.cfg = cfg
    def transcribe(self, audio_path):
        key = self.cfg.api_keys.get("aliyun", "")
        if not key: raise ValueError("aliyun 需 api_keys.aliyun")
        import dashscope
        dashscope.api_key = key
        # 调用 Paraformer 识别
        ...
        return Transcript(text=result.text, segments=[])
```

注册回 `TRANSCRIBERS`（加 `"openai-api"` 和 `"aliyun"`）。

**测试**：mock OpenAI/dashscope，验证 transcribe 返回 Transcript；无 key 抛 ValueError。

---

## 任务 8：开源包装文件

**文件：**
- 创建：`LICENSE`（MIT）
- 创建：`agents/openai.yaml`（Codex/OpenAI 侧 skill 元数据）
- 创建：`platform/generic-system-prompt.md`（通用入口模板）
- 修改：`SKILL.md`（补全命令列表 + 状态 Plan 1-4）
- 修改：`README.md`（补全安装/用法/backend 表/订阅说明）

**agents/openai.yaml**（按 Codex skill 规范）：
```yaml
name: podtranscribe
description: 播客转写+总结。给 RSS/Apple 链接 -> 下载 -> 转写 -> 总结。
```

**platform/generic-system-prompt.md**：通用系统提示模板（给 Coze/Dify/扣子等粘贴改编），含工作流 + 命令 + 安装自检。

**LICENSE**：MIT，作者/年份。

---

## Plan 4 完成 - 检查清单

- [ ] `pytest -v` 全过（含 Plan 1-3 的 130 + Plan 4 新增）
- [ ] runner 注册表 4 个（interactive-agent / openai-api / custom-command / claude-cli）
- [ ] `summarize` 用 openai-api runner -> 产出 summary.md（单段 + 分块 map-reduce）
- [ ] `summarize` 用 custom-command runner -> 产出 summary.md
- [ ] `summarize` 用 claude-cli runner -> 产出 summary.md
- [ ] interactive-agent 仍 pending
- [ ] 10 类模板 + general = 11 类
- [ ] 小宇宙 spike 结果记录；有 RSS 则 adapter 可用，无则 graceful unsupported
- [ ] API 转写 backend（openai-api / aliyun）真实现 + 注册回 TRANSCRIBERS
- [ ] pyproject `[api]` extra 含 openai + dashscope
- [ ] LICENSE / agents/openai.yaml / platform/generic-system-prompt.md 存在
- [ ] SKILL.md / README.md 含完整命令列表 + 状态

**Plan 4 不包含（推迟/不做）：** codex-cli runner（待确认）、whisperx backend（需 pyannote HF token，重）、Windows 支持、Web UI。
