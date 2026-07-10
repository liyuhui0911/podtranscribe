# PodTranscribe 订阅与调度实现计划（Plan 2）

> **给执行 agent：** 必需子技能：superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans。步骤用 `- [ ]` 跟踪。

**目标：** 在 Plan 1 的 MVP 流水线上加订阅与定时自动处理：`subscribe add/list/remove` 管理订阅、`check` 检测到期订阅的新单集并跑下载+转写+总结、`install-scheduler` 装一个固定频率定时任务跑 `check`；manifest 阶段补 started_at/finished_at/retries 支持续跑排查。

**架构：** 订阅列表存 `subscriptions.yaml`（每条含 url/platform/podcast_id/category/interval/next_check_at/last_seen_guid）。`check` 遍历到期订阅（next_check_at<=now），拉最新单集（已按发布时间降序），把"比 last_seen_guid 新的"当新单集处理（复用 Plan 1 的 download+transcribe+prepare-summary+summarize），处理完更新 next_check_at 与 last_seen_guid。`install-scheduler` 装一个固定频率（默认每小时）launchd/cron 任务跑 `check`，频率与每条订阅的 interval 解耦。

**技术栈：** Python ≥3.10，复用 Plan 1 的 feedparser/requests/pyyaml；调度用 macOS launchd / Linux cron。测试 pytest（mock 网络 + 平台调用）。

**Plan 2 范围（YAGNI）：** 仅 RSS/Apple 订阅（小宇宙 = Plan 4）。check 用 interactive-agent runner（总结留 pending，由 agent/调度后续 complete）。scheduler 固定每小时（可配）。不并发多订阅（顺序处理）。

**与 spec 的偏差（已记）：** 新单集判定用 `subscription.last_seen_guid`（订阅时记最新 guid，check 只处理比它新的），而非 spec §6 的"manifest 比对"。理由：避免一订阅就处理整个 backlog、不把全部历史单集塞进 manifest。manifest 仍记已处理单集的阶段状态。

**venv 约定：** 项目在 `~/Documents`（iCloud），venv 必须在 iCloud 外：`~/.cache/podtranscribe/venv`。跑测试用 `~/.cache/podtranscribe/venv/bin/python -m pytest`。工作目录 `/Users/vincent/Documents/PodTranscribe`，分支建议 `plan2-subs`（off main）。

---

## 文件结构

```
podtranscribe/
├── src/podtranscribe/
│   ├── manifest.py            # 修改：set_stage 加 started_at/finished_at/retries
│   ├── subscriptions.py        # 新建：Subscription + load/save/add/remove + interval/due
│   ├── cli.py                  # 修改：subscribe/check/install-scheduler 命令 + _download_one/_process_one 重构
│   └── scheduler.py            # 新建：launchd/cron 模板生成 + install/uninstall
├── tests/
│   ├── test_manifest.py        # 追加：时间戳/retries 测试
│   ├── test_subscriptions.py   # 新建
│   ├── test_cli.py             # 追加：subscribe/check 测试
│   └── test_scheduler.py        # 新建（mock 平台）
```

---

## 任务 1：manifest.set_stage 加 started_at/finished_at/retries

**文件：**
- 修改：`src/podtranscribe/manifest.py`
- 测试：`tests/test_manifest.py`（追加）

- [ ] **步骤 1：追加失败测试**

```python
# 追加到 tests/test_manifest.py
def test_set_stage_records_timestamps(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "download", "succeeded")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["download"]
    assert st["status"] == "succeeded"
    assert st["started_at"] is not None
    assert st["finished_at"] is not None
    assert st["retries"] == 0

def test_set_stage_increments_retries_on_failed(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "failed", error="e1")
    set_stage(path, "rss:feed:g1", "summary", "failed", error="e2")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["summary"]
    assert st["retries"] == 2
    assert st["error"] == "e2"
    assert st["finished_at"] is not None

def test_set_stage_pending_has_no_finished_at(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "pending")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["summary"]
    assert st["finished_at"] is None
    assert st["started_at"] is not None
```

- [ ] **步骤 2：跑测试确认失败**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_manifest.py -v
```
预期：新 3 个 FAIL（缺 started_at 等字段）

- [ ] **步骤 3：改 `set_stage`**（在 manifest.py 顶部加 `import time` 和 `_now_iso`，替换 `set_stage`）

在 `import fcntl` 那块之后加：
```python
import time


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
```

把现有 `set_stage` 函数替换为：
```python
def set_stage(manifest_path, key: str, stage: str, status: str, error: str | None = None) -> None:
    lock = Path(manifest_path).with_name("manifest.lock")
    with file_lock(lock):
        data = load(manifest_path)
        ep = data["episodes"].setdefault(key, {"stages": {}})
        stages = ep.setdefault("stages", {})
        prev = stages.get(stage, {}) or {}
        retries = prev.get("retries", 0)
        if status == "failed":
            retries = prev.get("retries", 0) + 1
        started_at = prev.get("started_at") or _now_iso()
        finished_at = _now_iso() if status in ("succeeded", "failed") else None
        stages[stage] = {
            "status": status,
            "error": error,
            "started_at": started_at,
            "finished_at": finished_at,
            "retries": retries,
        }
        save(manifest_path, data)
```

- [ ] **步骤 4：跑测试确认通过**（含 Plan 1 旧测试不回归）

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_manifest.py -v
```
预期：PASS（13 个：10 旧 + 3 新）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/manifest.py tests/test_manifest.py
git commit -m "feat: manifest set_stage records started_at/finished_at/retries"
```

---

## 任务 2：subscriptions.py - 订阅管理

**文件：**
- 创建：`src/podtranscribe/subscriptions.py`
- 测试：`tests/test_subscriptions.py`

- [ ] **步骤 1：写失败测试**

```python
# tests/test_subscriptions.py
from datetime import datetime, timezone, timedelta
from podtranscribe.subscriptions import (
    Subscription, parse_interval, load_subscriptions, save_subscriptions,
    add_subscription, remove_subscription, update_next_check_at, update_last_seen_guid, is_due,
)

def _cfg(tmp_path):
    from podtranscribe.config import Config
    from pathlib import Path
    return Config(data_dir=Path(tmp_path))


def test_parse_interval():
    assert parse_interval("1d") == timedelta(days=1)
    assert parse_interval("12h") == timedelta(hours=12)
    assert parse_interval("30m") == timedelta(minutes=30)

def test_parse_interval_rejects_bad():
    import pytest
    for bad in ["0d", "-1h", "0m", "abc", "5x"]:
        with pytest.raises(ValueError):
            parse_interval(bad)

def test_add_then_load(tmp_path):
    cfg = _cfg(tmp_path)
    add_subscription(cfg, "https://x/feed", "rss", "feed-id", "investment-finance", "1d", "ep-1")
    subs = load_subscriptions(cfg)
    assert len(subs) == 1
    s = subs[0]
    assert s.url == "https://x/feed"
    assert s.platform == "rss"
    assert s.interval == "1d"
    assert s.last_seen_guid == "ep-1"
    assert s.next_check_at  # non-empty

def test_add_dedup_by_url(tmp_path):
    cfg = _cfg(tmp_path)
    add_subscription(cfg, "https://x/feed", "rss", "f", None, "1d", "a")
    add_subscription(cfg, "https://x/feed", "rss", "f", None, "2d", "b")
    subs = load_subscriptions(cfg)
    assert len(subs) == 1
    assert subs[0].interval == "2d"

def test_remove(tmp_path):
    cfg = _cfg(tmp_path)
    add_subscription(cfg, "https://x/feed", "rss", "f", None, "1d", "a")
    assert remove_subscription(cfg, "https://x/feed") is True
    assert load_subscriptions(cfg) == []
    assert remove_subscription(cfg, "https://x/feed") is False

def test_is_due(tmp_path):
    now = datetime(2026, 7, 10, 12, 0, 0, tzinfo=timezone.utc)
    past = Subscription("u", "rss", "f", None, "1d", "2026-07-10T10:00:00Z", "g")
    future = Subscription("u", "rss", "f", None, "1d", "2026-07-10T14:00:00Z", "g")
    assert is_due(past, now) is True
    assert is_due(future, now) is False

def test_update_next_check_at(tmp_path):
    cfg = _cfg(tmp_path)
    add_subscription(cfg, "https://x/feed", "rss", "f", None, "1d", "a")
    now = datetime(2026, 7, 10, 12, 0, 0, tzinfo=timezone.utc)
    sub = load_subscriptions(cfg)[0]
    update_next_check_at(cfg, sub, now + parse_interval("1d"))
    sub2 = load_subscriptions(cfg)[0]
    assert sub2.next_check_at.startswith("2026-07-11")

def test_update_last_seen_guid(tmp_path):
    cfg = _cfg(tmp_path)
    add_subscription(cfg, "https://x/feed", "rss", "f", None, "1d", "a")
    sub = load_subscriptions(cfg)[0]
    update_last_seen_guid(cfg, sub, "new-guid")
    assert load_subscriptions(cfg)[0].last_seen_guid == "new-guid"
```

- [ ] **步骤 2：跑测试确认失败**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_subscriptions.py -v
```
预期：FAIL（`ModuleNotFoundError`）

- [ ] **步骤 3：写实现**（`src/podtranscribe/subscriptions.py`）

```python
# src/podtranscribe/subscriptions.py
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from datetime import datetime, timedelta, timezone
import yaml

from .manifest import file_lock


@dataclass
class Subscription:
    url: str
    platform: str
    podcast_id: str
    category: str | None
    interval: str
    next_check_at: str
    last_seen_guid: str | None


def parse_interval(interval: str) -> timedelta:
    """'1d' -> 1 day, '12h' -> 12h, '30m' -> 30min。拒绝 0/负数。"""
    if not interval or interval[-1] not in "dhm":
        raise ValueError(f"bad interval '{interval}'; use e.g. 1d/12h/30m")
    n = int(interval[:-1])
    if n <= 0:
        raise ValueError(f"interval must be positive: '{interval}'")
    unit = interval[-1]
    if unit == "d":
        return timedelta(days=n)
    if unit == "h":
        return timedelta(hours=n)
    return timedelta(minutes=n)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def subscriptions_path(cfg) -> Path:
    return Path(cfg.data_dir) / "subscriptions.yaml"


def load_subscriptions(cfg) -> list[Subscription]:
    p = subscriptions_path(cfg)
    if not p.exists():
        return []
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"subscriptions.yaml 损坏（期望列表）: {p}")
    return [Subscription(**s) for s in raw]


def subscriptions_lock(cfg):
    """订阅文件锁（包住 load-改-save 整个 RMW 事务，对齐 manifest 做法）。"""
    return file_lock(subscriptions_path(cfg).with_name("subscriptions.lock"))


def save_subscriptions(cfg, subs: list[Subscription]) -> None:
    """原子写（不持锁；RMW helper 用 subscriptions_lock 包住整体事务）。"""
    p = subscriptions_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    content = yaml.safe_dump([asdict(s) for s in subs], allow_unicode=True, sort_keys=False)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, p)  # 原子写


def add_subscription(cfg, url, platform, podcast_id, category, interval, last_seen_guid) -> Subscription:
    td = parse_interval(interval)  # 校验 interval（非法/非正抛 ValueError）
    with subscriptions_lock(cfg):
        subs = [s for s in load_subscriptions(cfg) if s.url != url]  # dedup by url
        next_at = datetime.now(timezone.utc) + td  # 订阅后按 interval 才检查，不是立刻
        sub = Subscription(url=url, platform=platform, podcast_id=podcast_id, category=category,
                           interval=interval, next_check_at=next_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                           last_seen_guid=last_seen_guid)
        subs.append(sub)
        save_subscriptions(cfg, subs)
    return sub


def remove_subscription(cfg, url) -> bool:
    with subscriptions_lock(cfg):
        subs = load_subscriptions(cfg)
        new = [s for s in subs if s.url != url]
        if len(new) == len(subs):
            return False
        save_subscriptions(cfg, new)
    return True


def update_next_check_at(cfg, sub: Subscription, when: datetime) -> None:
    with subscriptions_lock(cfg):
        sub.next_check_at = when.strftime("%Y-%m-%dT%H:%M:%SZ")
        subs = [s if s.url != sub.url else sub for s in load_subscriptions(cfg)]
        save_subscriptions(cfg, subs)


def update_last_seen_guid(cfg, sub: Subscription, guid: str) -> None:
    with subscriptions_lock(cfg):
        sub.last_seen_guid = guid
        subs = [s if s.url != sub.url else sub for s in load_subscriptions(cfg)]
        save_subscriptions(cfg, subs)


def is_due(sub: Subscription, now: datetime) -> bool:
    try:
        return _parse_iso(sub.next_check_at) <= now
    except Exception:
        return True  # 解析失败视为到期，避免漏检
```

- [ ] **步骤 4：跑测试确认通过**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_subscriptions.py -v
```
预期：PASS（8 个测试）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/subscriptions.py tests/test_subscriptions.py
git commit -m "feat: add subscriptions management (load/save/add/remove/due)"
```

---

## 任务 3：cli.py 重构 _download_one / _process_one（供 check 复用）

**文件：**
- 修改：`src/podtranscribe/cli.py`
- 测试：无新测试（靠 Plan 1 旧测试不回归）

> 把 `_do_download` 循环体抽成 `_download_one(args, cfg, src, meta, ep) -> (rc, dir, key)`，把 `cmd_process` 循环体（transcribe+prepare+summarize）抽成 `_process_one(args, cfg) -> int`。`_do_download` 签名不变（Plan 1 测试不破）。

- [ ] **步骤 1：改 cli.py**

在 `_do_download` 之前加一个 helper（从 `_do_download` 循环体抽出来）：

```python
def _download_one(args, cfg: Config, src, meta, ep):
    """下载一个单集，写 manifest + episode.json。返回 (rc, episode_dir, key)。"""
    mp = _manifest_path(cfg)
    d = _episode_dir_for(cfg, ep)
    d.mkdir(parents=True, exist_ok=True)
    audio = d / ("audio" + _audio_ext(ep.enclosure_url))
    key = manifest.episode_key(src.platform, meta.get("feed_url", ep.podcast_id), ep.guid)
    manifest.upsert_episode(mp, key, {
        "podcast": {"platform": src.platform, "title": ep.podcast_title},
        "episode": {"guid": ep.guid, "title": ep.title, "enclosure_url": ep.enclosure_url,
                    "published_at": ep.published_at},
    })
    if not audio.exists():
        try:
            src.download_episode(ep, audio)
        except Exception as e:
            manifest.set_stage(mp, key, "download", "failed", error=str(e))
            print(f"download failed for {ep.title}: {e}")
            return 1, d, key
    manifest.set_stage(mp, key, "download", "succeeded")
    utils.write_episode_meta(d, {
        "manifest_key": key,
        "podcast": {"platform": src.platform, "title": ep.podcast_title},
        "episode": {"guid": ep.guid, "title": ep.title, "enclosure_url": ep.enclosure_url},
        "audio": audio.name,
    })
    print(f"downloaded: {audio}")
    return 0, d, key


def _process_one(args, cfg: Config) -> int:
    """对一个 episode_dir 跑 transcribe + prepare-summary + summarize。"""
    rc = cmd_transcribe(args, cfg)
    if rc != 0:
        return rc
    rc = cmd_prepare_summary(args, cfg)
    if rc != 0:
        return rc
    rc = cmd_summarize(args, cfg)
    return rc
```

把 `_do_download` 改为用 `_download_one`（签名不变，返回 `(rc, processed)`）：

```python
def _do_download(args, cfg: Config):
    src = get_source(args.url)
    meta = src.fetch_podcast_meta()
    episodes = _select_episodes(src.list_episodes(), args)
    if not episodes:
        print("No episodes found."); return 1, []
    processed = []
    for ep in episodes:
        rc, d, key = _download_one(args, cfg, src, meta, ep)
        if rc != 0:
            return rc, processed
        processed.append((ep, d, key))
    return 0, processed
```

把 `cmd_process` 的循环体改为用 `_process_one`（保留 summary.md 跳过检查）：

```python
def cmd_process(args, cfg: Config) -> int:
    rc, processed = _do_download(args, cfg)
    if rc != 0:
        return rc
    for ep, d, key in processed:
        args.episode_dir = str(d)
        if (d / "summary.md").exists():
            print(f"skip (already summarized): {d}")
            continue
        rc = _process_one(args, cfg)
        if rc != 0:
            return rc
    return 0
```

- [ ] **步骤 2：跑全量测试确认不回归**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest -q
```
预期：PASS（66 passed + 1 skipped，与 Plan 1 持平）

- [ ] **步骤 3：提交**

```bash
git add src/podtranscribe/cli.py
git commit -m "refactor: extract _download_one/_process_one for reuse in check"
```

---

## 任务 4：subscribe add/list/remove 命令

**文件：**
- 修改：`src/podtranscribe/cli.py`
- 测试：`tests/test_cli.py`（追加）

- [ ] **步骤 1：追加失败测试**

```python
# 追加到 tests/test_cli.py
from podtranscribe import subscriptions as subs_mod

def test_subscribe_add_list_remove(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 用 MULTI fixture（2 集，最新 new-ep）作为订阅源
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--category", "investment-finance",
                  "--interval", "2d", "--config", str(cfg)])
    assert rc == 0
    # last_seen_guid 应是最新一集 new-ep
    s = subs_mod.load_subscriptions(cfg)[0]
    assert s.last_seen_guid == "new-ep"
    assert s.interval == "2d"
    assert s.platform == "rss"
    # list
    rc = cli.run(["subscribe", "list", "--config", str(cfg)])
    assert rc == 0
    # remove
    rc = cli.run(["subscribe", "remove", str(MULTI), "--config", str(cfg)])
    assert rc == 0
    assert subs_mod.load_subscriptions(cfg) == []


def test_subscribe_add_bad_interval_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--interval", "0d", "--config", str(cfg)])
    assert rc == 1
    assert subs_mod.load_subscriptions(cfg) == []


def test_subscribe_add_bad_category_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--category", "nonexistent", "--config", str(cfg)])
    assert rc == 1
    assert subs_mod.load_subscriptions(cfg) == []
```

- [ ] **步骤 2：跑测试确认失败**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_cli.py::test_subscribe_add_list_remove -v
```
预期：FAIL（`subscribe` 子命令不存在 / argparse error）

- [ ] **步骤 3：加 cmd_subscribe + 子命令**

在 cli.py 顶部 import 加 `from . import subscriptions`。

加命令函数：
```python
def cmd_subscribe(args, cfg: Config) -> int:
    if args.sub_action == "add":
        if args.category is not None:
            try:
                cat_meta = summary.load_meta()
            except Exception as e:
                print(f"failed to load category templates: {e}")
                return 1
            slugs = [c["slug"] for c in cat_meta["categories"]]
            if args.category not in slugs:
                print(f"unknown category '{args.category}'; available: {slugs}")
                return 1
        src = get_source(args.url)
        meta = src.fetch_podcast_meta()
        eps = src.list_episodes()
        last_guid = eps[0].guid if eps else None
        try:
            sub = subscriptions.add_subscription(
                cfg, args.url, src.platform, meta.get("feed_url", src.feed_url),
                args.category, args.interval, last_guid)
        except ValueError as e:
            print(f"subscribe add failed: {e}")
            return 1
        print(f"subscribed: {sub.url} (platform={sub.platform}, interval={sub.interval}, last_seen={last_guid})")
        return 0
    if args.sub_action == "list":
        for s in subscriptions.load_subscriptions(cfg):
            print(f"{s.url}  platform={s.platform}  interval={s.interval}  next={s.next_check_at}  last_seen={s.last_seen_guid}")
        return 0
    if args.sub_action == "remove":
        ok = subscriptions.remove_subscription(cfg, args.url)
        print("removed" if ok else "not found")
        return 0 if ok else 1
    return 1
```

在 `build_parser` 里加 subscribe 子命令（用嵌套子命令）：
```python
    sub_cmd = sub.add_parser("subscribe", parents=[parent])
    sub_sub = sub_cmd.add_subparsers(dest="sub_action", required=True)
    a = sub_sub.add_parser("add", parents=[parent]); a.add_argument("url"); a.add_argument("--category", default=None); a.add_argument("--interval", default="1d")
    sub_sub.add_parser("list", parents=[parent])
    r = sub_sub.add_parser("remove", parents=[parent]); r.add_argument("url")
    sub_cmd.set_defaults(func=cmd_subscribe)
```

- [ ] **步骤 4：跑测试确认通过**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_cli.py::test_subscribe_add_list_remove -v
```
预期：PASS

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/cli.py tests/test_cli.py
git commit -m "feat: subscribe add/list/remove commands"
```

---

## 任务 5：check 命令 - 检测到期订阅的新单集并处理

**文件：**
- 修改：`src/podtranscribe/cli.py`
- 测试：`tests/test_cli.py`（追加）

- [ ] **步骤 1：追加失败测试**

```python
# 追加到 tests/test_cli.py
from podtranscribe import subscriptions as subs_mod
from datetime import datetime, timezone

MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"

def test_check_processes_new_episode(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 订阅 MULTI，但把 last_seen_guid 设成旧的 old-ep（模拟基线=旧），这样 new-ep 算"新"
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(cfg)[0]
    subs_mod.update_last_seen_guid(cfg, s, "old-ep")
    # 把 next_check_at 设成过去，使其到期
    s2 = subs_mod.load_subscriptions(cfg)[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s2])
    # mock 下载（new-ep 的 enclosure url 是 example.com/new.mp3）
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "聊投资基金"; fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # new-ep 被处理：有 transcript.md + summary_request.md
    reqs = list((tmp_path / "data").rglob("summary_request.md"))
    assert len(reqs) == 1
    # last_seen_guid 更新为 new-ep
    assert subs_mod.load_subscriptions(cfg)[0].last_seen_guid == "new-ep"

def test_check_skips_not_due(tmp_path):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # next_check_at 设成未来
    s = subs_mod.load_subscriptions(cfg)[0]
    s.next_check_at = "2099-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s])
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # 没处理任何单集
    assert list((tmp_path / "data").rglob("summary_request.md")) == []

def test_check_no_new_does_nothing(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # last_seen 已是 new-ep（订阅时设的），无新单集
    s = subs_mod.load_subscriptions(cfg)[0]
    s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    assert list((tmp_path / "data").rglob("summary_request.md")) == []


def test_check_last_seen_not_in_feed_no_backlog(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # 把 last_seen_guid 设成 feed 里不存在的值
    s = subs_mod.load_subscriptions(cfg)[0]
    s.last_seen_guid = "ghost-guid"
    s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # 不处理任何历史单集（无 backlog 爆量）
    assert list((tmp_path / "data").rglob("summary_request.md")) == []


def test_check_uses_subscription_category(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 订阅时指定 category=novel，last_seen 设成 old-ep（new-ep 算新）
    cli.run(["subscribe", "add", str(MULTI), "--category", "novel", "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(cfg)[0]
    subs_mod.update_last_seen_guid(cfg, s, "old-ep")
    s2 = subs_mod.load_subscriptions(cfg)[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s2])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "这小说的主角在故事里成长"; fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    req = next((tmp_path / "data").rglob("summary_request.md"))
    content = req.read_text(encoding="utf-8")
    # summary_request 用 novel 模板（无剧透）
    assert "无剧透" in content


def test_check_failed_subscription_short_retry(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(cfg)[0]
    subs_mod.update_last_seen_guid(cfg, s, "old-ep")
    s2 = subs_mod.load_subscriptions(cfg)[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, [s2])
    import requests as _requests
    def fail(*a, **k):
        raise _requests.exceptions.HTTPError("404")
    with patch("podtranscribe.sources.rss.requests.get", side_effect=fail):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1  # 失败 -> 非零
    # next_check_at 应是 ~now+1h（短 retry），不是 now+1d
    s3 = subs_mod.load_subscriptions(cfg)[0]
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    next_at = subs_mod._parse_iso(s3.next_check_at)
    delta = next_at - now
    assert delta.total_seconds() <= 2 * 3600  # <=2h（短 retry），不是 ~1d


def test_check_failed_sub_continues_others(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    FEED1 = Path(__file__).parent / "fixtures" / "sample_feed.xml"
    # 两个不同 feed 的订阅：A(FEED1) + B(MULTI)
    cli.run(["subscribe", "add", str(FEED1), "--interval", "1d", "--config", str(cfg)])
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    subs = subs_mod.load_subscriptions(cfg)
    assert len(subs) == 2
    # A 空基线（处理 ep-001）；B last_seen=old-ep（处理 new-ep）
    subs[0].last_seen_guid = None
    subs[1].last_seen_guid = "old-ep"
    for s in subs:
        s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(cfg, subs)
    import requests as _requests
    err = _requests.exceptions.HTTPError("simulated")
    ok = MagicMock(); ok.iter_content.return_value = [b"audio"]; ok.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "聊基金"; fake_transcript.segments = []
    # 第 1 次 get（A 的 ep-001 下载）失败，第 2 次（B 的 new-ep 下载）成功
    with patch("podtranscribe.sources.rss.requests.get", side_effect=[err, ok]), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1  # A 失败 -> 非零
    # B 成功：有 summary_request
    assert len(list((tmp_path / "data").rglob("summary_request.md"))) >= 1


def test_check_corrupt_yaml_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    subs_path = tmp_path / "data" / "subscriptions.yaml"
    subs_path.parent.mkdir(parents=True, exist_ok=True)
    subs_path.write_text("not-a-list: true\n", encoding="utf-8")  # dict 不是 list -> 损坏
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1
```

- [ ] **步骤 2：跑测试确认失败**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_cli.py -k "check_" -v
```
预期：FAIL（`check` 子命令不存在）

- [ ] **步骤 3：加 cmd_check + _check_one_subscription + 子命令**

```python
def _check_one_subscription(args, cfg: Config, sub) -> int:
    src = get_source(sub.url)
    meta = src.fetch_podcast_meta()
    episodes = src.list_episodes()  # 已按发布时间降序
    # 新单集 = 比 last_seen_guid 更新的（在降序列表中位于它之前）
    new = []
    found = False
    if sub.last_seen_guid:
        for ep in episodes:
            if ep.guid == sub.last_seen_guid:
                found = True
                break
            new.append(ep)
        if not found:
            # last_seen_guid 不在 feed（被删/换 feed）：不处理历史 backlog，只更新基线
            print(f"  last_seen_guid {sub.last_seen_guid} not in feed; re-baselining, skip backlog")
            new = []
    else:
        # 空基线（订阅时 feed 为空）：处理最新 1 集，避免第一批新内容被跳过
        new = episodes[:1] if episodes else []
    for ep in new:
        rc, d, key = _download_one(args, cfg, src, meta, ep)
        if rc != 0:
            return rc
        args.episode_dir = str(d)
        args.category = sub.category  # 用订阅时指定的类别
        rc = _process_one(args, cfg)
        if rc != 0:
            return rc
    # 更新 last_seen_guid 为当前最新
    if episodes and episodes[0].guid != sub.last_seen_guid:
        subscriptions.update_last_seen_guid(cfg, sub, episodes[0].guid)
    return 0


def cmd_check(args, cfg: Config) -> int:
    from datetime import datetime, timezone, timedelta
    try:
        subs = subscriptions.load_subscriptions(cfg)
    except Exception as e:
        print(f"failed to load subscriptions ({subscriptions.subscriptions_path(cfg)}): {e}")
        return 1
    if not subs:
        print("No subscriptions."); return 0
    now = datetime.now(timezone.utc)
    had_error = False
    for sub in subs:
        if not subscriptions.is_due(sub, now):
            continue
        print(f"checking {sub.url} ...")
        rc = _check_one_subscription(args, cfg, sub)
        if rc != 0:
            had_error = True
            # 失败：短 retry（1h），不推到下一个完整 interval
            subscriptions.update_next_check_at(cfg, sub, now + timedelta(hours=1))
            print(f"  {sub.url} had errors (rc={rc}), will retry in ~1h")
        else:
            subscriptions.update_next_check_at(
                cfg, sub, now + subscriptions.parse_interval(sub.interval))
    return 1 if had_error else 0
```

在 `build_parser` 加：
```python
    ck = sub.add_parser("check", parents=[parent]); ck.set_defaults(func=cmd_check)
```

- [ ] **步骤 4：跑测试确认通过**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_cli.py -k "check_" -v
```
预期：PASS（8 个）

- [ ] **步骤 5：跑全量**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest -q
```
预期：全过

- [ ] **步骤 6：提交**

```bash
git add src/podtranscribe/cli.py tests/test_cli.py
git commit -m "feat: check command (due subscriptions + new-episode detection + process)"
```

---

## 任务 6：install-scheduler 命令 + scheduler.py

**文件：**
- 创建：`src/podtranscribe/scheduler.py`
- 修改：`src/podtranscribe/cli.py`
- 测试：`tests/test_scheduler.py`

- [ ] **步骤 1：写失败测试**（`tests/test_scheduler.py`，mock 平台）

```python
# tests/test_scheduler.py
from unittest.mock import patch, MagicMock
from pathlib import Path
from podtranscribe import scheduler

def _ok_run(**kw):
    r = MagicMock(); r.returncode = 0; r.stderr = ""; r.stdout = ""
    for k, v in kw.items():
        setattr(r, k, v)
    return r

def test_install_launchd(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=_ok_run()))
    monkeypatch.setattr(scheduler.Path, "home", lambda: Path(tmp_path))
    cfg_path = str(tmp_path / "config.yaml")
    rc = scheduler.install("/venv/bin/python", cfg_path, interval_hours=1)
    assert rc == 0
    plist = tmp_path / "Library/LaunchAgents/com.podtranscribe.checker.plist"
    assert plist.exists()
    content = plist.read_text()
    assert "podtranscribe.cli" in content
    assert "check" in content
    assert "3600" in content  # StartInterval

def test_install_cron(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    mock_run = MagicMock(return_value=_ok_run())
    monkeypatch.setattr(scheduler.subprocess, "run", mock_run)
    cfg_path = str(tmp_path / "config.yaml")
    rc = scheduler.install("/venv/bin/python", cfg_path, interval_hours=2)
    assert rc == 0
    assert mock_run.called  # crontab 被调用

def test_install_launchd_load_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Darwin")
    fail = MagicMock(); fail.returncode = 1; fail.stderr = "permission denied"
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=fail))
    monkeypatch.setattr(scheduler.Path, "home", lambda: Path(tmp_path))
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=1)
    assert rc == 1  # load 失败 -> 返回 1

def test_install_cron_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    fail = MagicMock(); fail.returncode = 1; fail.stderr = "crontab: not found"; fail.stdout = ""
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=fail))
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=2)
    assert rc == 1

def test_unsupported_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Windows")
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=1)
    assert rc == 1


def test_cron_line_formats():
    assert scheduler._cron_line("/py", "/cfg", 1).startswith("0 * * * * ")
    assert scheduler._cron_line("/py", "/cfg", 2).startswith("0 */2 * * * ")
    assert scheduler._cron_line("/py", "/cfg", 24).startswith("0 0 * * * ")
```

- [ ] **步骤 2：跑测试确认失败**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_scheduler.py -v
```
预期：FAIL（`ModuleNotFoundError`）

- [ ] **步骤 3：写实现**（`src/podtranscribe/scheduler.py`）

```python
# src/podtranscribe/scheduler.py
import platform
import plistlib
import shlex
import subprocess
from pathlib import Path

LABEL = "com.podtranscribe.checker"


def _launchd_plist(python: str, cfg_path: str, interval_hours: int) -> bytes:
    """用 plistlib 生成，避免路径中特殊字符破坏 XML。"""
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [python, "-m", "podtranscribe.cli", "check", "--config", cfg_path],
        "StartInterval": interval_hours * 3600,
        "StandardOutPath": "/tmp/podtranscribe-check.log",
        "StandardErrorPath": "/tmp/podtranscribe-check.log",
    })


def _cron_line(python: str, cfg_path: str, interval_hours: int) -> str:
    # cron: minute hour day month weekday；interval_hours 放在小时位（第二列）
    if interval_hours <= 0:
        raise ValueError("interval_hours must be positive")
    if interval_hours == 1:
        hour_field = "*"
    elif interval_hours < 24:
        hour_field = f"*/{interval_hours}"
    else:
        hour_field = "0"  # >=24h 近似每天 0 点
    return f"0 {hour_field} * * * {shlex.quote(python)} -m podtranscribe.cli check --config {shlex.quote(cfg_path)} >> /tmp/podtranscribe-check.log 2>&1"


def install(python: str, cfg_path: str, interval_hours: int = 1) -> int:
    system = platform.system()
    if system == "Darwin":
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_dir.mkdir(parents=True, exist_ok=True)
        plist_path = plist_dir / f"{LABEL}.plist"
        plist_path.write_bytes(_launchd_plist(python, cfg_path, interval_hours))
        subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
        r = subprocess.run(["launchctl", "load", str(plist_path)], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"launchctl load failed: {r.stderr.strip()}")
            return 1
        print(f"installed launchd: {plist_path} (every {interval_hours}h)")
        return 0
    if system == "Linux":
        line = _cron_line(python, cfg_path, interval_hours)
        # 读现有 crontab，替换本 label 的行，再写回
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = r.stdout if r.returncode == 0 else ""
        lines = [l for l in existing.splitlines() if "podtranscribe.cli check" not in l]
        lines.append(line)
        new_crontab = "\n".join(lines) + "\n"
        r2 = subprocess.run(["crontab", "-"], input=new_crontab, text=True, capture_output=True)
        if r2.returncode != 0:
            print(f"crontab install failed: {r2.stderr.strip()}")
            return 1
        print(f"installed cron (every {interval_hours}h)")
        return 0
    print(f"unsupported platform: {system}")
    return 1


def uninstall() -> int:
    system = platform.system()
    if system == "Darwin":
        plist_path = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        if plist_path.exists():
            subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
            plist_path.unlink()
            print(f"removed {plist_path}")
        return 0
    if system == "Linux":
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = r.stdout if r.returncode == 0 else ""
        lines = [l for l in existing.splitlines() if "podtranscribe.cli check" not in l]
        subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, capture_output=True)
        print("removed cron entry")
        return 0
    return 1
```

在 cli.py 加：
```python
def cmd_install_scheduler(args, cfg: Config) -> int:
    from . import scheduler
    cfg_path = args.config if args.config else str(Path("~/Podcasts/config.yaml").expanduser())
    return scheduler.install(sys.executable, cfg_path, args.interval_hours)

def cmd_uninstall_scheduler(args, cfg: Config) -> int:
    from . import scheduler
    return scheduler.uninstall()
```

在 `build_parser` 加：
```python
    isch = sub.add_parser("install-scheduler", parents=[parent]); isch.add_argument("--interval-hours", type=_positive_int, default=1); isch.set_defaults(func=cmd_install_scheduler)
    uisch = sub.add_parser("uninstall-scheduler", parents=[parent]); uisch.set_defaults(func=cmd_uninstall_scheduler)
```

- [ ] **步骤 4：跑测试确认通过**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest tests/test_scheduler.py -v
```
预期：PASS（6 个）

- [ ] **步骤 5：提交**

```bash
git add src/podtranscribe/scheduler.py src/podtranscribe/cli.py tests/test_scheduler.py
git commit -m "feat: install-scheduler (launchd/cron) + uninstall-scheduler"
```

---

## 任务 7：README/SKILL.md 补订阅用法 + 端到端集成测试

**文件：**
- 修改：`README.md`、`SKILL.md`
- 测试：`tests/integration/test_subscribe_check.py`（新建，网络开关）

- [ ] **步骤 1：写集成测试**（`tests/integration/test_subscribe_check.py`）

```python
# tests/integration/test_subscribe_check.py
import os
import pytest
from podtranscribe import cli

REAL_FEED = "https://feeds.npr.org/500005/podcast.xml"


@pytest.mark.skipif(not os.environ.get("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1 to run")
def test_subscribe_then_check_does_not_crash(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: faster-whisper\nwhisper_model_size: small\nrunner: interactive-agent\n", encoding="utf-8")
    rc = cli.run(["subscribe", "add", REAL_FEED, "--interval", "1d", "--config", str(cfg)])
    assert rc == 0
    # check 不会处理新单集（基线已设为最新），仅验证 subscribe+check 不崩
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
```

> 注：集成测试仅验证 subscribe+check 不崩（真实 feed），不强制处理新单集（基线已设为最新）。默认 skipped。

- [ ] **步骤 2：README 补订阅用法**

在 `README.md` 的 `## 用法` 末尾追加：

```bash
# 订阅 + 定时检查
podtranscribe subscribe add <url> --category <slug> --interval 1d --config <cfg>
podtranscribe subscribe list --config <cfg>
podtranscribe check --config <cfg>                      # 手动检查到期订阅（通常由调度器跑）
podtranscribe install-scheduler --interval-hours 1 --config <cfg>   # 装每小时定时任务
```

- [ ] **步骤 3：SKILL.md 补订阅说明**

在 `## 命令` 末尾追加：

```
- `podtranscribe subscribe add <url> [--category <slug>] [--interval 1d] [--config <cfg>]`
- `podtranscribe subscribe list [--config <cfg>]`
- `podtranscribe subscribe remove <url> [--config <cfg>]`
- `podtranscribe check [--config <cfg>]`  # 检查到期订阅的新单集并处理
- `podtranscribe install-scheduler [--interval-hours 1] [--config <cfg>]`
```

- [ ] **步骤 4：跑全量 + 集成测试（可选）**

```bash
~/.cache/podtranscribe/venv/bin/python -m pytest -q
```
预期：全过（单测 + 新增，集成 skipped）。

```bash
RUN_INTEGRATION=1 ~/.cache/podtranscribe/venv/bin/python -m pytest tests/integration/test_subscribe_check.py -v
```
预期：PASS（需联网）。

- [ ] **步骤 5：提交**

```bash
git add README.md SKILL.md tests/integration/test_subscribe_check.py
git commit -m "docs+test: subscription usage in README/SKILL + subscribe/check integration test"
```

---

## Plan 2 完成 - 检查清单

- [ ] `pytest -v` 全过（含 Plan 1 的 66 + Plan 2 新增，集成 skipped）
- [ ] `subscribe add` 订阅 RSS/Apple，记 last_seen_guid（最新一集）+ next_check_at=now+interval；add 时校验 interval（正数）和 category（slug 存在）
- [ ] `subscribe list/remove` 工作
- [ ] `check` 只处理到期订阅，只处理比 last_seen_guid 新的单集（不爆 backlog）；last_seen 找不到则不处理历史；空基线（None）处理最新 1 集
- [ ] check 用订阅时指定的 category；失败订阅不中断其它订阅，失败用短 retry（~1h），有失败时 `check` 返回 1
- [ ] 损坏的 subscriptions.yaml 不崩（check 返回 1 + 提示文件路径）
- [ ] subscriptions.yaml 读写用 `subscriptions_lock` 包住 RMW 整体 + 原子写
- [ ] `install-scheduler` 在 macOS 装 launchd（plistlib 生成）、Linux 装 cron（shlex.quote），跑 `check`（默认每小时）；安装失败（returncode≠0）返回 1
- [ ] manifest set_stage 记 started_at/finished_at/retries
- [ ] README/SKILL.md 含订阅用法

**Plan 2 不包含（推迟）：** 小宇宙订阅（Plan 4）、长逐字稿分块（Plan 3）、其它 backend（Plan 3）、claude-cli/openai-api/custom-command runner（Plan 4）、并发多订阅处理、check 内对完整 process 的 map-reduce 分块。
