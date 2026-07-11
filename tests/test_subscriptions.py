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
