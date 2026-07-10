# PodTranscribe MVP 流水线实现计划（4 个计划中的 Plan 1）

> **给执行 agent：** 必需子技能：用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 按任务逐条实现本计划。步骤用复选框（`- [ ]`）语法跟踪。

**目标：** 搭建按需流水线：给一个 RSS/Apple 播客链接 -> 下载音频 -> 转写（faster-whisper）-> 生成总结请求包 ->（interactive-agent runner）总结。端到端的纵向切片，完整测试。

**架构：** 标准可安装 Python 包 `podtranscribe`（src 布局），含可插拔的 source adapter、transcriber、runner。CLI（`argparse`）编排：`download` -> `transcribe` -> `prepare-summary` -> `summarize`（或用 `process` 一次跑完）。版本化的 `manifest.json`（原子写 + 文件锁）跟踪每个单集的阶段状态。interactive-agent runner 会把 `summary_status` 留为 `pending`，由宿主 agent 来写总结--CLI 绝不假装完成。

**技术栈：** Python ≥3.10，`feedparser`（RSS）、`requests`（HTTP）、`pyyaml`（配置/模板）、`faster-whisper`（本地转写，`[faster]` extra）。测试：`pytest`。

**Plan 1 范围（YAGNI）：** 仅 RSS + Apple 源（小宇宙 = Plan 4）。一个 transcriber（faster-whisper）。一个 runner（interactive-agent）。单段总结（分块 = Plan 3）。两个类别模板。关键词启发式判类（LLM 判类随 openai-api runner 在 Plan 4 引入）。manifest 字段仅限 Plan 1 会写入的（backend/runner/hash 字段在 Plan 3 补）。

---

## 文件结构

```
podtranscribe/
├── pyproject.toml                      # 包 + 依赖 + [faster] extra + console 脚本
├── config/
│   └── config.example.yaml             # 配置模板
├── src/podtranscribe/
│   ├── __init__.py
│   ├── cli.py                          # argparse 入口：download/transcribe/prepare-summary/summarize/process
│   ├── config.py                       # 加载配置、默认值、data_dir/cache_dir
│   ├── paths.py                        # slugify、episode_dir
│   ├── manifest.py                     # 版本化 schema、原子写、文件锁、阶段状态
│   ├── sources/
│   │   ├── __init__.py                 # 注册表 + detect()
│   │   ├── base.py                     # Episode dataclass、SourceAdapter ABC
│   │   ├── rss.py                       # RSSSource（feedparser）
│   │   └── apple.py                    # AppleSource（iTunes Lookup -> RSS）
│   ├── transcribers/
│   │   ├── __init__.py
│   │   ├── base.py                      # Transcript dataclass、Transcriber ABC
│   │   └── faster_whisper.py            # FasterWhisperTranscriber（懒加载）
│   ├── runners/
│   │   ├── __init__.py
│   │   ├── base.py                     # Runner ABC
│   │   └── interactive_agent.py         # InteractiveAgentRunner（空操作，留 pending）
│   └── summary.py                      # classify + prepare_summary + summarize 编排
├── templates/
│   ├── _meta.yaml                      # 类别清单（slug、展示名、字数、提示词）
│   ├── investment-finance.md
│   └── novel.md
└── tests/
    ├── conftest.py
    ├── test_paths.py
    ├── test_manifest.py
    ├── test_config.py
    ├── sources/test_base.py
    ├── sources/test_rss.py
    ├── sources/test_apple.py
    ├── sources/test_registry.py
    ├── transcribers/test_base.py
    ├── transcribers/test_faster_whisper.py
    ├── runners/test_interactive_agent.py
    ├── test_summary.py
    ├── test_cli.py
    ├── integration/test_rss_real.py
    └── fixtures/sample_feed.xml
```

---

## 任务 1：项目脚手架

**文件：**
- 创建：`pyproject.toml`
- 创建：`src/podtranscribe/__init__.py`
- 创建：`config/config.example.yaml`
- 修改：`.gitignore`（已存在；如缺则补 `dist/`、`build/`、`*.egg-info`）

- [ ] **步骤 1：写 `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "podtranscribe"
version = "0.1.0"
description = "Agent-agnostic podcast transcribe + summarize skill"
requires-python = ">=3.10"
dependencies = [
    "feedparser>=6.0",
    "requests>=2.31",
    "pyyaml>=6.0",
]

[project.optional-dependencies]
faster = ["faster-whisper>=1.0"]
mlx = ["mlx-whisper"]
whisperx = ["whisperx>=3.1"]
api = ["openai>=1.0"]
dev = ["pytest>=7.0"]

[project.scripts]
podtranscribe = "podtranscribe.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **步骤 2：写 `src/podtranscribe/__init__.py`**

```python
__version__ = "0.1.0"
```

- [ ] **步骤 3：写 `config/config.example.yaml`**

```yaml
# PodTranscribe 配置 - 复制到 <data_dir>/config.yaml 后修改。
data_dir: ~/Podcasts
cache_dir: ~/.cache/podtranscribe
model_cache_dir: ~/.cache/podtranscribe/models
default_backend: faster-whisper
runner: interactive-agent
delete_audio_after: false
notify: true
api_keys:
  openai: ""
  aliyun: ""
```

- [ ] **步骤 4：确保 `.gitignore` 覆盖构建产物**

如缺则往 `.gitignore` 追加：`dist/`、`build/`、`*.egg-info/`。

- [ ] **步骤 5：以可编辑模式安装并提交**

```bash
# [dev] 足够跑测试（faster-whisper 已 mock）；真实转写加 ,faster。
pip install -e ".[dev]"
git add pyproject.toml src/podtranscribe/__init__.py config/config.example.yaml .gitignore
git commit -m "chore: scaffold podtranscribe package"
```

---

## 任务 2：paths.py - slugify 与 episode_dir

**文件：**
- 创建：`src/podtranscribe/paths.py`
- 测试：`tests/test_paths.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/test_paths.py
from pathlib import Path
from podtranscribe.paths import slugify, episode_dir

def test_slugify_lowercases_and_joins_with_dash():
    assert slugify("Hello World") == "hello-world"

def test_slugify_strips_punctuation():
    assert slugify("EP #12: Title!") == "ep-12-title"

def test_slugify_keeps_cjk():
    assert slugify("大方谈钱") == "大方谈钱"

def test_slugify_empty_returns_untitled():
    assert slugify("!!!") == "untitled"

def test_episode_dir_joins_podcast_and_episode(tmp_path):
    d = episode_dir(tmp_path, "pod-slug", "ep-slug")
    assert d == Path(tmp_path) / "pod-slug" / "ep-slug"
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_paths.py -v
```
预期：FAIL，`ModuleNotFoundError: No module named 'podtranscribe.paths'`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/paths.py
import re
from pathlib import Path


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return text or "untitled"


def episode_dir(data_dir, podcast_slug: str, episode_slug: str) -> Path:
    return Path(data_dir) / podcast_slug / episode_slug
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_paths.py -v
```
预期：PASS（5 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/paths.py tests/test_paths.py
git commit -m "feat: add paths.slugify and episode_dir"
```

---

## 任务 3：manifest.py - schema、load、原子 save、文件锁

**文件：**
- 创建：`src/podtranscribe/manifest.py`
- 测试：`tests/test_manifest.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/test_manifest.py
import json
from podtranscribe import manifest

def test_episode_key_format():
    assert manifest.episode_key("rss", "feed-url", "guid-1") == "rss:feed-url:guid-1"

def test_load_missing_returns_empty_manifest(tmp_path):
    m = manifest.load(tmp_path / "manifest.json")
    assert m == {"schema_version": 1, "episodes": {}}

def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "manifest.json"
    manifest.save(path, {"schema_version": 1, "episodes": {"k": {"title": "x"}}})
    m = manifest.load(path)
    assert m["episodes"]["k"]["title"] == "x"

def test_save_is_atomic_no_tmp_left(tmp_path):
    path = tmp_path / "manifest.json"
    manifest.save(path, {"schema_version": 1, "episodes": {}})
    assert not (tmp_path / "manifest.json.tmp").exists()

def test_file_lock_creates_lock_file_and_releases(tmp_path):
    lock = tmp_path / "manifest.lock"
    with manifest.file_lock(lock):
        assert lock.exists()
    # 退出后锁文件仍在磁盘上；fd 已关闭、锁已释放
    assert lock.exists()
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_manifest.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/manifest.py
import json
import os
import fcntl
from pathlib import Path
from contextlib import contextmanager

SCHEMA_VERSION = 1


def episode_key(platform: str, podcast_id: str, guid: str) -> str:
    return f"{platform}:{podcast_id}:{guid}"


def load(manifest_path) -> dict:
    manifest_path = Path(manifest_path)
    if not manifest_path.exists():
        return {"schema_version": SCHEMA_VERSION, "episodes": {}}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data.setdefault("schema_version", SCHEMA_VERSION)
    data.setdefault("episodes", {})
    return data


def save(manifest_path, data: dict) -> None:
    manifest_path = Path(manifest_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = manifest_path.with_name(manifest_path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, manifest_path)  # POSIX 上原子


@contextmanager
def file_lock(lock_path):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "w")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_manifest.py -v
```
预期：PASS（5 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/manifest.py tests/test_manifest.py
git commit -m "feat: add manifest load/save with atomic write and file lock"
```

---

## 任务 4：manifest.py - upsert 单集 + 阶段状态

**文件：**
- 修改：`src/podtranscribe/manifest.py`
- 测试：`tests/test_manifest.py`（追加）

- [ ] **步骤 1：追加失败测试**

```python
# 追加到 tests/test_manifest.py
from podtranscribe.manifest import upsert_episode, set_stage, get_episode

def test_upsert_episode_adds_episode_and_stages(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1", "guid": "g1"})
    ep = get_episode(path, "rss:feed:g1")
    assert ep["title"] == "EP1"
    assert ep["stages"] == {}

def test_set_stage_records_status(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "download", "succeeded")
    ep = get_episode(path, "rss:feed:g1")
    assert ep["stages"]["download"]["status"] == "succeeded"

def test_set_stage_records_error(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "failed", error="boom")
    ep = get_episode(path, "rss:feed:g1")
    assert ep["stages"]["summary"]["status"] == "failed"
    assert ep["stages"]["summary"]["error"] == "boom"

def test_get_episode_missing_returns_none(tmp_path):
    assert get_episode(tmp_path / "manifest.json", "nope") is None
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_manifest.py -v
```
预期：FAIL，`ImportError: cannot import name 'upsert_episode'`

- [ ] **步骤 3：追加实现**

```python
# 追加到 src/podtranscribe/manifest.py
def upsert_episode(manifest_path, key: str, episode_meta: dict) -> None:
    data = load(manifest_path)
    ep = data["episodes"].setdefault(key, {})
    ep.update(episode_meta)
    ep.setdefault("stages", {})
    save(manifest_path, data)


def set_stage(manifest_path, key: str, stage: str, status: str, error: str | None = None) -> None:
    data = load(manifest_path)
    ep = data["episodes"].setdefault(key, {"stages": {}})
    ep.setdefault("stages", {})[stage] = {"status": status, "error": error}
    save(manifest_path, data)


def get_episode(manifest_path, key: str):
    data = load(manifest_path)
    return data["episodes"].get(key)
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_manifest.py -v
```
预期：PASS（9 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/manifest.py tests/test_manifest.py
git commit -m "feat: add manifest upsert/stage status helpers"
```

---

## 任务 5：config.py - 加载配置与默认值

**文件：**
- 创建：`src/podtranscribe/config.py`
- 测试：`tests/test_config.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/test_config.py
from pathlib import Path
from podtranscribe.config import Config, load_config

def test_load_config_reads_values(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("data_dir: /tmp/pods\ndefault_backend: faster-whisper\nrunner: interactive-agent\n", encoding="utf-8")
    cfg = load_config(cfg_path)
    assert cfg.data_dir == Path("/tmp/pods")
    assert cfg.default_backend == "faster-whisper"
    assert cfg.runner == "interactive-agent"

def test_load_config_missing_file_returns_defaults(tmp_path):
    cfg = load_config(tmp_path / "nope.yaml")
    assert cfg.default_backend == "faster-whisper"
    assert cfg.runner == "interactive-agent"
    assert cfg.delete_audio_after is False

def test_data_dir_expands_home(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("data_dir: ~/Podcasts\n", encoding="utf-8")
    cfg = load_config(cfg_path)
    assert "~" not in str(cfg.data_dir)
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_config.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/config.py
from dataclasses import dataclass, field
from pathlib import Path
import yaml


@dataclass
class Config:
    data_dir: Path = Path("~/Podcasts").expanduser()
    cache_dir: Path = Path("~/.cache/podtranscribe").expanduser()
    model_cache_dir: Path = Path("~/.cache/podtranscribe/models").expanduser()
    default_backend: str = "faster-whisper"
    runner: str = "interactive-agent"
    delete_audio_after: bool = False
    notify: bool = True
    api_keys: dict = field(default_factory=lambda: {"openai": "", "aliyun": ""})


def load_config(path) -> Config:
    path = Path(path)
    cfg = Config()
    if not path.exists():
        return cfg
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if raw.get("data_dir"):
        cfg.data_dir = Path(raw["data_dir"]).expanduser()
    if raw.get("cache_dir"):
        cfg.cache_dir = Path(raw["cache_dir"]).expanduser()
    if raw.get("model_cache_dir"):
        cfg.model_cache_dir = Path(raw["model_cache_dir"]).expanduser()
    cfg.default_backend = raw.get("default_backend", cfg.default_backend)
    cfg.runner = raw.get("runner", cfg.runner)
    cfg.delete_audio_after = bool(raw.get("delete_audio_after", False))
    cfg.notify = bool(raw.get("notify", True))
    if raw.get("api_keys"):
        cfg.api_keys.update(raw["api_keys"])
    return cfg
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_config.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/config.py tests/test_config.py
git commit -m "feat: add config loading with defaults"
```

---

## 任务 6：sources/base.py - Episode 与 SourceAdapter

**文件：**
- 创建：`src/podtranscribe/sources/__init__.py`（空）
- 创建：`src/podtranscribe/sources/base.py`
- 测试：`tests/sources/test_base.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/sources/test_base.py
import pytest
from podtranscribe.sources.base import Episode, SourceAdapter

def test_episode_is_dataclass():
    ep = Episode(guid="g", title="t", enclosure_url="http://x/a.mp3",
                 published_at="2026-01-01", podcast_id="pid", podcast_title="pt")
    assert ep.guid == "g"

def test_source_adapter_cannot_instantiate_directly():
    with pytest.raises(TypeError):
        SourceAdapter()
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/sources/test_base.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/sources/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Episode:
    guid: str
    title: str
    enclosure_url: str
    published_at: str
    podcast_id: str
    podcast_title: str


class SourceAdapter(ABC):
    platform: str = "unknown"

    @classmethod
    @abstractmethod
    def detect(cls, url: str) -> bool:
        ...

    @abstractmethod
    def fetch_podcast_meta(self) -> dict:
        ...

    @abstractmethod
    def list_episodes(self) -> list[Episode]:
        ...

    @abstractmethod
    def download_episode(self, episode: Episode, dest: Path) -> Path:
        ...
```

```python
# src/podtranscribe/sources/__init__.py
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/sources/test_base.py -v
```
预期：PASS（2 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/sources/__init__.py src/podtranscribe/sources/base.py tests/sources/__init__.py tests/sources/test_base.py
git commit -m "feat: add Episode dataclass and SourceAdapter interface"
```

*（本步骤同时创建空的 `tests/sources/__init__.py`。）*

---

## 任务 7：sources/rss.py - RSSSource

**文件：**
- 创建：`tests/fixtures/sample_feed.xml`
- 创建：`src/podtranscribe/sources/rss.py`
- 测试：`tests/sources/test_rss.py`

- [ ] **步骤 1：写 fixture feed**

```xml
<!-- tests/fixtures/sample_feed.xml -->
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>大方谈钱</title>
    <link>https://example.com/podcast</link>
    <item>
      <guid>ep-001</guid>
      <title>第1期：钱</title>
      <pubDate>Mon, 01 Jan 2026 00:00:00 GMT</pubDate>
      <enclosure url="https://example.com/ep1.mp3" length="1000" type="audio/mpeg"/>
    </item>
  </channel>
</rss>
```

- [ ] **步骤 2：写失败测试**

```python
# tests/sources/test_rss.py
from pathlib import Path
from unittest.mock import patch, MagicMock
from podtranscribe.sources.rss import RSSSource

FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_feed.xml"

def test_list_episodes_parses_feed():
    src = RSSSource(str(FIXTURE))
    eps = src.list_episodes()
    assert len(eps) == 1
    assert eps[0].guid == "ep-001"
    assert eps[0].title == "第1期：钱"
    assert eps[0].enclosure_url == "https://example.com/ep1.mp3"
    assert eps[0].podcast_title == "大方谈钱"

def test_fetch_podcast_meta():
    src = RSSSource(str(FIXTURE))
    meta = src.fetch_podcast_meta()
    assert meta["title"] == "大方谈钱"

def test_download_episode_writes_file(tmp_path):
    src = RSSSource(str(FIXTURE))
    ep = src.list_episodes()[0]
    dest = tmp_path / "ep1.mp3"
    resp = MagicMock()
    resp.iter_content.return_value = [b"audio-bytes"]
    resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp) as mock_get:
        out = src.download_episode(ep, dest)
    assert out.read_bytes() == b"audio-bytes"
    mock_get.assert_called_once_with("https://example.com/ep1.mp3", stream=True, timeout=60)
```

- [ ] **步骤 3：运行测试确认失败**

```bash
pytest tests/sources/test_rss.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 4：写最小实现**

```python
# src/podtranscribe/sources/rss.py
import feedparser
import requests
from pathlib import Path
from .base import Episode, SourceAdapter


class RSSSource(SourceAdapter):
    platform = "rss"

    def __init__(self, feed_url: str):
        self.feed_url = feed_url

    @classmethod
    def detect(cls, url: str) -> bool:
        return True  # 兜底源

    def _parse(self):
        return feedparser.parse(self.feed_url)

    def fetch_podcast_meta(self) -> dict:
        feed = self._parse()
        return {"title": feed.feed.get("title", "Untitled"), "feed_url": self.feed_url}

    def list_episodes(self) -> list[Episode]:
        feed = self._parse()
        title = feed.feed.get("title", "Untitled")
        eps = []
        for e in feed.entries:
            enc = next((l for l in e.get("enclosures", []) if l.get("href")), None)
            if not enc:
                continue
            eps.append(Episode(
                guid=e.get("id") or e.get("link") or "",
                title=e.get("title", "Untitled"),
                enclosure_url=enc["href"],
                published_at=e.get("published", ""),
                podcast_id=self.feed_url,
                podcast_title=title,
            ))
        return eps

    def download_episode(self, episode: Episode, dest: Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        resp = requests.get(episode.enclosure_url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(8192):
                if chunk:
                    f.write(chunk)
        return dest
```

- [ ] **步骤 5：运行测试确认通过**

```bash
pytest tests/sources/test_rss.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 6：提交**

```bash
git add tests/fixtures/sample_feed.xml src/podtranscribe/sources/rss.py tests/sources/test_rss.py
git commit -m "feat: add RSS source adapter"
```

---

## 任务 8：sources/apple.py - AppleSource（iTunes Lookup -> RSS）

**文件：**
- 创建：`src/podtranscribe/sources/apple.py`
- 测试：`tests/sources/test_apple.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/sources/test_apple.py
from unittest.mock import patch, MagicMock
from podtranscribe.sources.apple import AppleSource

APPLE_URL = "https://podcasts.apple.com/cn/podcast/id1234567890"
LOOKUP_RESP = {"results": [{"feedUrl": "https://example.com/feed.xml", "trackName": "大方谈钱"}]}

def test_detect_apple_url():
    assert AppleSource.detect(APPLE_URL) is True
    assert AppleSource.detect("https://example.com/feed.xml") is False

def test_apple_resolves_to_rss_feed():
    resp = MagicMock()
    resp.json.return_value = LOOKUP_RESP
    resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.apple.requests.get", return_value=resp) as mock_get:
        src = AppleSource(APPLE_URL)
    mock_get.assert_called_once()
    assert src.feed_url == "https://example.com/feed.xml"
    assert src.platform == "apple"

def test_apple_invalid_url_raises():
    import pytest
    with pytest.raises(ValueError):
        AppleSource("https://example.com/not-apple")
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/sources/test_apple.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/sources/apple.py
import re
import requests
from .rss import RSSSource

ITUNES_LOOKUP = "https://itunes.apple.com/lookup"


class AppleSource(RSSSource):
    """Apple Podcasts：经 iTunes Lookup API 解析节目的 RSS，然后作为 RSS 源使用。"""

    platform = "apple"

    def __init__(self, url: str):
        m = re.search(r"id(\d+)", url)
        if not m:
            raise ValueError(f"Not an Apple Podcast URL (no id): {url}")
        resp = requests.get(ITUNES_LOOKUP, params={"id": m.group(1)}, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results", [])
        if not results:
            raise ValueError(f"iTunes Lookup returned no result for {url}")
        feed_url = results[0]["feedUrl"]
        super().__init__(feed_url)

    @classmethod
    def detect(cls, url: str) -> bool:
        return "podcasts.apple.com" in url
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/sources/test_apple.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/sources/apple.py tests/sources/test_apple.py
git commit -m "feat: add Apple source adapter (iTunes Lookup -> RSS)"
```

---

## 任务 9：sources 注册表 - detect + get_source

**文件：**
- 修改：`src/podtranscribe/sources/__init__.py`
- 测试：`tests/sources/test_registry.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/sources/test_registry.py
from podtranscribe.sources import get_source, SOURCES

def test_registry_has_apple_and_rss():
    slugs = [s.platform for s in SOURCES]
    assert "apple" in slugs
    assert "rss" in slugs

def test_get_source_apple_url(monkeypatch):
    # 避免真实网络：打桩 AppleSource.__init__
    from podtranscribe.sources import apple
    monkeypatch.setattr(apple.AppleSource, "__init__", lambda self, url: None)
    monkeypatch.setattr(apple.AppleSource, "feed_url", "f", raising=False)
    src = get_source("https://podcasts.apple.com/x/id1")
    assert src.platform == "apple"

def test_get_source_falls_back_to_rss():
    from podtranscribe.sources import get_source
    src = get_source("https://example.com/feed.xml")
    assert src.platform == "rss"
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/sources/test_registry.py -v
```
预期：FAIL，`ImportError: cannot import name 'get_source'`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/sources/__init__.py
from .base import SourceAdapter
from .rss import RSSSource
from .apple import AppleSource

# 先匹配 Apple（更具体）；RSS 作为兜底。
SOURCES = [AppleSource, RSSSource]


def get_source(url: str) -> SourceAdapter:
    for cls in SOURCES:
        if cls.detect(url):
            return cls(url)
    # RSSSource.detect 恒为 True，所以这里实际到不了
    raise ValueError(f"No source adapter matched URL: {url}")
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/sources/test_registry.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/sources/__init__.py tests/sources/test_registry.py
git commit -m "feat: add source registry with Apple-first, RSS-fallback detection"
```

---

## 任务 10：transcribers/base.py - Transcript 与 Transcriber

**文件：**
- 创建：`src/podtranscribe/transcribers/__init__.py`（空）
- 创建：`src/podtranscribe/transcribers/base.py`
- 测试：`tests/transcribers/test_base.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/transcribers/test_base.py
import pytest
from podtranscribe.transcribers.base import Transcript, Transcriber

def test_transcript_dataclass():
    t = Transcript(text="hello", segments=[{"start": 0.0, "end": 1.0, "text": "hello"}])
    assert t.text == "hello"

def test_transcriber_abstract():
    with pytest.raises(TypeError):
        Transcriber()
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/transcribers/test_base.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/transcribers/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Transcript:
    text: str
    segments: list


class Transcriber(ABC):
    name: str = "base"

    @abstractmethod
    def transcribe(self, audio_path: Path) -> Transcript:
        ...
```

```python
# src/podtranscribe/transcribers/__init__.py
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/transcribers/test_base.py -v
```
预期：PASS（2 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/transcribers/__init__.py src/podtranscribe/transcribers/base.py tests/transcribers/__init__.py tests/transcribers/test_base.py
git commit -m "feat: add Transcript/Transcriber interface"
```

*（本步骤同时创建空的 `tests/transcribers/__init__.py`。）*

---

## 任务 11：transcribers/faster_whisper.py - 懒加载、可 mock

**文件：**
- 创建：`src/podtranscribe/transcribers/faster_whisper.py`
- 测试：`tests/transcribers/test_faster_whisper.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/transcribers/test_faster_whisper.py
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock
from podtranscribe.transcribers.faster_whisper import FasterWhisperTranscriber

def _install_fake_whisper(monkeypatch, segs):
    fake_mod = types.ModuleType("faster_whisper")

    class FakeSeg:
        def __init__(s, start, end, text):
            s.start, s.end, s.text = start, end, text

    class FakeModel:
        def __init__(self, *a, **k):
            self._segs = segs
        def transcribe(self, audio):
            return iter(self._segs), MagicMock()

    fake_mod.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod)

def test_transcribe_returns_text_and_segments(tmp_path, monkeypatch):
    _install_fake_whisper(monkeypatch, [type("S", (), {"start": 0.0, "end": 1.0, "text": "hello "})()])
    t = FasterWhisperTranscriber(model_size="tiny")
    out = t.transcribe(Path("ignored.wav"))
    assert out.text == "hello"
    assert out.segments[0]["text"] == "hello"

def test_lazy_import_only_when_transcribing(monkeypatch):
    # 构造 transcriber 时不应 import faster_whisper
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
    sys.modules.pop("faster_whisper", None)
    FasterWhisperTranscriber()
    assert "faster_whisper" not in sys.modules
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/transcribers/test_faster_whisper.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/transcribers/faster_whisper.py
from pathlib import Path
from .base import Transcript, Transcriber


class FasterWhisperTranscriber(Transcriber):
    name = "faster-whisper"

    def __init__(self, model_size: str = "large-v3", device: str = "auto", compute_type: str = "default"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
        return self._model

    def transcribe(self, audio_path: Path) -> Transcript:
        model = self._load()
        segments, _info = model.transcribe(str(audio_path))
        segs, parts = [], []
        for s in segments:
            seg = {"start": s.start, "end": s.end, "text": s.text.strip()}
            segs.append(seg)
            parts.append(s.text)
        return Transcript(text=" ".join(parts).strip(), segments=segs)
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/transcribers/test_faster_whisper.py -v
```
预期：PASS（2 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/transcribers/faster_whisper.py tests/transcribers/test_faster_whisper.py
git commit -m "feat: add faster-whisper transcriber with lazy import"
```

---

## 任务 12：runners/base.py + interactive_agent.py

**文件：**
- 创建：`src/podtranscribe/runners/__init__.py`（空）
- 创建：`src/podtranscribe/runners/base.py`
- 创建：`src/podtranscribe/runners/interactive_agent.py`
- 测试：`tests/runners/test_interactive_agent.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/runners/test_interactive_agent.py
import pytest
from podtranscribe.runners.base import Runner
from podtranscribe.runners.interactive_agent import InteractiveAgentRunner

def test_runner_is_abstract():
    with pytest.raises(TypeError):
        Runner()

def test_interactive_agent_name():
    r = InteractiveAgentRunner()
    assert r.name == "interactive-agent"

def test_interactive_agent_run_returns_none(tmp_path):
    # interactive-agent 自己不产出总结
    r = InteractiveAgentRunner()
    assert r.run("prompt") is None
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/runners/test_interactive_agent.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/runners/base.py
from abc import ABC, abstractmethod


class Runner(ABC):
    name: str = "base"

    @abstractmethod
    def run(self, prompt: str):
        ...
```

```python
# src/podtranscribe/runners/interactive_agent.py
from .base import Runner


class InteractiveAgentRunner(Runner):
    """空操作 runner：宿主 agent 自己读 summary_request.md 并写 summary.md。
    对此 runner，CLI 绝不调子进程，而是把 summary_status 留为 pending。"""

    name = "interactive-agent"

    def run(self, prompt: str):
        return None
```

```python
# src/podtranscribe/runners/__init__.py
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/runners/test_interactive_agent.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/runners/__init__.py src/podtranscribe/runners/base.py src/podtranscribe/runners/interactive_agent.py tests/runners/__init__.py tests/runners/test_interactive_agent.py
git commit -m "feat: add Runner interface and interactive-agent runner"
```

*（本步骤同时创建空的 `tests/runners/__init__.py`。）*

---

## 任务 13：summary.py - classify + prepare_summary

**文件：**
- 创建：`templates/_meta.yaml`
- 创建：`templates/investment-finance.md`
- 创建：`templates/novel.md`
- 创建：`src/podtranscribe/summary.py`
- 测试：`tests/test_summary.py`

- [ ] **步骤 1：写模板**

```yaml
# templates/_meta.yaml
categories:
  - slug: investment-finance
    display_name: 投资/理财
    word_range: 600-900
    template_file: investment-finance.md
    classifier_hint: [投资, 理财, 基金, 股票, 收益, 风险, 资产, 复利]
  - slug: novel
    display_name: 小说
    word_range: 500-800
    template_file: novel.md
    classifier_hint: [小说, 主角, 章节, 故事, 叙述, 人物]
```

```markdown
<!-- templates/investment-finance.md -->
你是播客总结助手。请按以下结构总结这期投资/理财播客：
1. 核心话题
2. 关键数据/数字
3. 嘉宾观点与分歧
4. 实操建议
5. 风险提示与适用边界

约束：客观、不夸大收益、区分观点与事实。
```

```markdown
<!-- templates/novel.md -->
你是播客总结助手。请做"无剧透"解读：
1. 主题
2. 人物关系（不透露关键情节与结局）
3. 阅读价值

约束：绝对不透露关键情节和结局。
```

- [ ] **步骤 2：写失败测试**

```python
# tests/test_summary.py
from pathlib import Path
from podtranscribe.summary import load_meta, classify, prepare_summary
from podtranscribe.transcribers.base import Transcript

TEMPLATES = Path(__file__).parent.parent / "templates"

def test_load_meta_has_two_categories():
    meta = load_meta(TEMPLATES)
    slugs = [c["slug"] for c in meta["categories"]]
    assert "investment-finance" in slugs and "novel" in slugs

def test_classify_by_keyword():
    meta = load_meta(TEMPLATES)
    assert classify("今天聊聊投资基金和复利收益", meta) == "investment-finance"
    assert classify("这小说的主角在故事里成长", meta) == "novel"

def test_prepare_summary_writes_request(tmp_path):
    meta = load_meta(TEMPLATES)
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t, TEMPLATES)
    assert category == "investment-finance"
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "投资" in content
    assert "聊投资基金和复利" in content
```

- [ ] **步骤 3：运行测试确认失败**

```bash
pytest tests/test_summary.py -v
```
预期：FAIL，`ModuleNotFoundError`

- [ ] **步骤 4：写最小实现**

```python
# src/podtranscribe/summary.py
from pathlib import Path
import yaml
from .transcribers.base import Transcript


def load_meta(templates_dir) -> dict:
    return yaml.safe_load((Path(templates_dir) / "_meta.yaml").read_text(encoding="utf-8"))


def classify(transcript_text: str, meta: dict) -> str:
    text = transcript_text.lower()
    best, best_score = meta["categories"][0]["slug"], -1
    for cat in meta["categories"]:
        score = sum(1 for kw in cat.get("classifier_hint", []) if kw.lower() in text)
        if score > best_score:
            best, best_score = cat["slug"], score
    return best


def prepare_summary(episode_dir, transcript: Transcript, templates_dir, category: str | None = None):
    meta = load_meta(templates_dir)
    if category is None:
        category = classify(transcript.text, meta)
    cat = next(c for c in meta["categories"] if c["slug"] == category)
    template = (Path(templates_dir) / cat["template_file"]).read_text(encoding="utf-8")
    prompt = (
        f"{template}\n\n"
        f"【字数要求】{cat['word_range']}\n"
        f"【类别】{cat['display_name']}\n\n"
        f"【逐字稿】\n{transcript.text}\n"
    )
    out = Path(episode_dir) / "summary_request.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    return out, category
```

- [ ] **步骤 5：运行测试确认通过**

```bash
pytest tests/test_summary.py -v
```
预期：PASS（3 个测试）

- [ ] **步骤 6：提交**

```bash
git add templates/_meta.yaml templates/investment-finance.md templates/novel.md src/podtranscribe/summary.py tests/test_summary.py
git commit -m "feat: add summary classify + prepare_summary with 2 templates"
```

---

## 任务 14：summary.py - summarize（interactive-agent 留 pending）

**文件：**
- 修改：`src/podtranscribe/summary.py`
- 测试：`tests/test_summary.py`（追加）

- [ ] **步骤 1：追加失败测试**

```python
# 追加到 tests/test_summary.py
from podtranscribe.summary import summarize, SummarizeResult
from pathlib import Path

def _make_request(tmp_path):
    (tmp_path / "summary_request.md").write_text("prompt", encoding="utf-8")

def test_summarize_interactive_agent_leaves_pending(tmp_path):
    _make_request(tmp_path)
    result = summarize(tmp_path, runner_name="interactive-agent")
    assert result.status == "pending"
    assert not (tmp_path / "summary.md").exists()

def test_summarize_no_runner_leaves_pending(tmp_path):
    _make_request(tmp_path)
    result = summarize(tmp_path, runner_name=None)
    assert result.status == "pending"

def test_summarize_missing_request_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        summarize(tmp_path, runner_name="interactive-agent")

def test_summarize_unknown_runner_not_implemented(tmp_path):
    import pytest
    _make_request(tmp_path)
    with pytest.raises(NotImplementedError):
        summarize(tmp_path, runner_name="claude-cli")
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_summary.py -v
```
预期：FAIL，`ImportError: cannot import name 'summarize'`

- [ ] **步骤 3：追加实现**

```python
# 追加到 src/podtranscribe/summary.py
from dataclasses import dataclass


@dataclass
class SummarizeResult:
    status: str          # pending | succeeded | failed
    summary_path: str | None
    message: str


def summarize(episode_dir, runner_name: str | None) -> SummarizeResult:
    req = Path(episode_dir) / "summary_request.md"
    if not req.exists():
        raise FileNotFoundError(f"No summary_request at {req}; run prepare-summary first.")
    if runner_name in (None, "interactive-agent"):
        return SummarizeResult(
            status="pending",
            summary_path=None,
            message=f"summary pending at {req}; read it and write summary.md (interactive-agent runner).",
        )
    # 子进程/API runner 在 Plan 4 加。
    raise NotImplementedError(f"runner '{runner_name}' not implemented in MVP (Plan 1).")
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_summary.py -v
```
预期：PASS（7 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/summary.py tests/test_summary.py
git commit -m "feat: add summarize orchestration (interactive-agent leaves pending)"
```

---

## 任务 15：cli.py - download、transcribe、prepare-summary、summarize、process

**文件：**
- 创建：`src/podtranscribe/cli.py`
- 测试：`tests/test_cli.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/test_cli.py
import json
from pathlib import Path
from unittest.mock import patch, MagicMock
from podtranscribe import cli

FEED = Path(__file__).parent / "fixtures" / "sample_feed.xml"


def _config_file(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: faster-whisper\nrunner: interactive-agent\n", encoding="utf-8")
    return cfg


def test_download_command(monkeypatch, tmp_path):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["download", str(FEED), "--config", str(cfg)])
    assert rc == 0
    audios = list((tmp_path / "data").rglob("*.mp3"))
    assert audios and audios[0].read_bytes() == b"audio"


def test_prepare_summary_command_after_transcript(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 下载后手动写一份 transcript.md，模拟转写产物
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        cli.run(["download", str(FEED), "--config", str(cfg)])
    audio = next((tmp_path / "data").rglob("audio.*"))
    ep_dir = audio.parent
    (ep_dir / "transcript.md").write_text("聊投资基金和复利", encoding="utf-8")
    rc = cli.run(["prepare-summary", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert (ep_dir / "summary_request.md").exists()


def test_summarize_command_leaves_pending(tmp_path):
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "summary_request.md").write_text("prompt", encoding="utf-8")
    rc = cli.run(["summarize", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert not (ep_dir / "summary.md").exists()


def test_process_command_runs_pipeline_without_faking_summary(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock()
    fake_transcript.text = "聊投资基金和复利"
    fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc == 0
    # 总结必须是 pending，不能假装完成
    assert not list((tmp_path / "data").rglob("summary.md"))
    assert list((tmp_path / "data").rglob("summary_request.md"))
```

- [ ] **步骤 2：运行测试确认失败**

```bash
pytest tests/test_cli.py -v
```
预期：FAIL，`ModuleNotFoundError: No module named 'podtranscribe.cli'`

- [ ] **步骤 3：写最小实现**

```python
# src/podtranscribe/cli.py
import argparse
import sys
from pathlib import Path

from .config import load_config, Config
from .paths import slugify, episode_dir
from . import manifest
from .sources import get_source
from .transcribers.faster_whisper import FasterWhisperTranscriber
from .transcribers.base import Transcript
from . import summary

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "templates"


def _audio_ext(url: str) -> str:
    for ext in (".mp3", ".m4a", ".wav", ".aac", ".ogg"):
        if ext in url.lower():
            return ext
    return ".mp3"


def _episode_dir_for(cfg: Config, episode) -> Path:
    return episode_dir(cfg.data_dir, slugify(episode.podcast_title), slugify(episode.title))


def cmd_download(args, cfg: Config) -> int:
    src = get_source(args.url)
    meta = src.fetch_podcast_meta()
    episodes = src.list_episodes()
    if not episodes:
        print("No episodes found."); return 1
    for ep in episodes:
        d = _episode_dir_for(cfg, ep)
        d.mkdir(parents=True, exist_ok=True)
        audio = d / ("audio" + _audio_ext(ep.enclosure_url))
        if not audio.exists():
            src.download_episode(ep, audio)
        key = manifest.episode_key(src.platform, meta.get("feed_url", ep.podcast_id), ep.guid)
        manifest.upsert_episode(cfg.data_dir / "manifest.json", key, {
            "podcast": {"platform": src.platform, "title": ep.podcast_title},
            "episode": {"guid": ep.guid, "title": ep.title, "enclosure_url": ep.enclosure_url,
                        "published_at": ep.published_at},
        })
        manifest.set_stage(cfg.data_dir / "manifest.json", key, "download", "succeeded")
        print(f"downloaded: {audio}")
    return 0


def cmd_transcribe(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    audio = next((f for f in ep_dir.iterdir() if f.name.startswith("audio")), None)
    if not audio:
        print("No audio file in episode dir."); return 1
    transcriber = FasterWhisperTranscriber()
    t = transcriber.transcribe(audio)
    (ep_dir / "transcript.md").write_text(t.text, encoding="utf-8")
    print(f"transcribed: {ep_dir / 'transcript.md'}")
    return 0


def cmd_prepare_summary(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    text = (ep_dir / "transcript.md").read_text(encoding="utf-8")
    out, category = summary.prepare_summary(ep_dir, Transcript(text=text, segments=[]), TEMPLATES_DIR, args.category)
    print(f"summary_request: {out} (category={category})")
    return 0


def cmd_summarize(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    result = summary.summarize(ep_dir, cfg.runner)
    print(result.message)
    return 0


def cmd_process(args, cfg: Config) -> int:
    cmd_download(args, cfg)
    src = get_source(args.url)
    episodes = src.list_episodes()
    for ep in episodes:
        d = _episode_dir_for(cfg, ep)
        args.episode_dir = str(d)
        if not (d / "transcript.md").exists():
            cmd_transcribe(args, cfg)
        cmd_prepare_summary(args, cfg)
        cmd_summarize(args, cfg)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="podtranscribe")
    p.add_argument("--config", default=None)
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("download"); d.add_argument("url"); d.set_defaults(func=cmd_download)

    t = sub.add_parser("transcribe"); t.add_argument("episode_dir"); t.set_defaults(func=cmd_transcribe)

    ps = sub.add_parser("prepare-summary"); ps.add_argument("episode_dir"); ps.add_argument("--category", default=None); ps.set_defaults(func=cmd_prepare_summary)

    s = sub.add_parser("summarize"); s.add_argument("episode_dir"); s.set_defaults(func=cmd_summarize)

    pr = sub.add_parser("process"); pr.add_argument("url"); pr.set_defaults(func=cmd_process)
    return p


def run(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg_path = Path(args.config) if args.config else None
    if cfg_path is None:
        cfg_path = Path("~/Podcasts/config.yaml").expanduser()
    cfg = load_config(cfg_path)
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    return args.func(args, cfg)


def main():
    sys.exit(run())
```

- [ ] **步骤 4：运行测试确认通过**

```bash
pytest tests/test_cli.py -v
```
预期：PASS（4 个测试）

- [ ] **步骤 5：手动冒烟测试 CLI**

```bash
podtranscribe --help
podtranscribe download --help
```
预期：帮助文本正常打印，无报错。

- [ ] **步骤 6：提交**

```bash
git add src/podtranscribe/cli.py tests/test_cli.py
git commit -m "feat: add CLI (download/transcribe/prepare-summary/summarize/process)"
```

---

## 任务 16：真实公开 RSS 的集成测试

**文件：**
- 创建：`tests/integration/__init__.py`（空）
- 创建：`tests/integration/test_rss_real.py`

- [ ] **步骤 1：写集成测试（受网络开关控制）**

```python
# tests/integration/test_rss_real.py
import os
import pytest
from podtranscribe.sources.rss import RSSSource

# 用于集成测试的稳定公开播客 RSS。
REAL_FEED = "https://feeds.npr.org/500005/podcast.xml"


@pytest.mark.skipif(not os.environ.get("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1 to run")
def test_real_rss_lists_episodes():
    src = RSSSource(REAL_FEED)
    eps = src.list_episodes()
    assert len(eps) > 0
    assert all(e.enclosure_url.startswith("http") for e in eps)
```

- [ ] **步骤 2：跑单测套件（集成测试默认跳过）**

```bash
pytest -v
```
预期：所有非集成测试 PASS；集成测试 SKIPPED。

- [ ] **步骤 3：显式跑集成测试（可选，需联网）**

```bash
RUN_INTEGRATION=1 pytest tests/integration/test_rss_real.py -v
```
预期：PASS（从真实 feed 拉到单集列表）。

- [ ] **步骤 4：提交**

```bash
git add tests/integration/__init__.py tests/integration/test_rss_real.py
git commit -m "test: add real-RSS integration test (network-gated)"
```

---

## 任务 17：README 桩 + conftest

**文件：**
- 创建：`README.md`
- 创建：`tests/conftest.py`

- [ ] **步骤 1：写 `README.md`（薄、面向人类）**

````markdown
# PodTranscribe

Agent 无关的播客转写 + 总结 skill。给一个播客链接（RSS / Apple Podcasts）-> 下载 -> 转写 -> 总结。

> **边界：** 本 README 面向人类和 GitHub。执行 skill 的 agent 只读 `SKILL.md`（Plan 4 加）--本 README 不要求 agent 读。

## 安装（Plan 1 MVP）

```bash
pip install -e ".[faster]"
```

## 用法

```bash
# 完整按需流水线（下载 + 转写 + 生成总结请求包）。
# 用 interactive-agent runner 时，总结留为 pending，由宿主 agent 来写。
podtranscribe process <rss-或-apple-url> --config config/config.example.yaml

# 也可分步：
podtranscribe download <url> --config <cfg>
podtranscribe transcribe <episode-dir> --config <cfg>
podtranscribe prepare-summary <episode-dir> --config <cfg>
podtranscribe summarize <episode-dir> --config <cfg>
```

## 测试

```bash
pytest -v                       # 单测（无网络）
RUN_INTEGRATION=1 pytest -v     # 含真实 RSS 集成测试
```

## 状态

4 个计划中的 Plan 1（MVP）。订阅/调度、长逐字稿分块、更多 backend、小宇宙、开源打包在后续计划。见 `docs/superpowers/specs/2026-07-10-podcast-transcribe-skill-design.md`。
````

- [ ] **步骤 2：写 `tests/conftest.py`**

```python
# tests/conftest.py
import pytest


@pytest.fixture
def tmp_data_dir(tmp_path):
    return tmp_path / "data"
```

- [ ] **步骤 3：跑完整测试套件**

```bash
pytest -v
```
预期：所有测试 PASS（集成测试 SKIPPED）。

- [ ] **步骤 4：提交**

```bash
git add README.md tests/conftest.py
git commit -m "docs: add README stub and conftest"
```

---

## Plan 1 完成 - 检查清单

全部任务完成后：
- [ ] `pytest -v` 通过（集成测试跳过）
- [ ] `podtranscribe process <rss-url>` 下载音频、写出 transcript.md + summary_request.md，总结留 pending（不伪造 summary.md）
- [ ] `podtranscribe process <apple-url>` 经 iTunes Lookup 解析后行为一致
- [ ] manifest.json 把每个单集的 download 阶段记为 succeeded
- [ ] 用 interactive-agent runner 时 CLI 不写 `summary.md`（只 pending）

**Plan 1 不包含（推迟）：** 订阅/调度（Plan 2）、长逐字稿 map-reduce 分块（Plan 3）、mlx/whisperx/openai/aliyun backend + 引导安装器（Plan 3）、小宇宙 adapter + claude-cli/openai-api/custom-command runner + SKILL.md/agents/openai.yaml 打包（Plan 4）。
