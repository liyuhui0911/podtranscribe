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
