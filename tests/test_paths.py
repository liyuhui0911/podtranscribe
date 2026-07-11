# tests/test_paths.py
from pathlib import Path
from types import SimpleNamespace
from podtranscribe.paths import slugify, episode_dir, episode_slug, _date_prefix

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

def _ep(guid, title, date):
    return SimpleNamespace(guid=guid, title=title, published_at=date)

def test_episode_slug_includes_date_title_hash():
    slug = episode_slug(_ep("ep-001", "第1期：钱", "Mon, 01 Jan 2026 00:00:00 GMT"))
    assert slug.startswith("2026-01-01-")
    assert "第1期钱" in slug

def test_episode_slug_differs_by_guid():
    a = episode_slug(_ep("g1", "同题", "Mon, 01 Jan 2026 00:00:00 GMT"))
    b = episode_slug(_ep("g2", "同题", "Mon, 01 Jan 2026 00:00:00 GMT"))
    assert a != b  # 不同 guid -> 不同 slug，防撞名

def test_episode_slug_no_date_uses_nodate():
    assert episode_slug(_ep("g", "t", "")).startswith("nodate-")

def test_date_prefix_iso8601():
    assert _date_prefix("2026-07-09T23:00:00.000Z") == "2026-07-09"

def test_date_prefix_rfc2822():
    assert _date_prefix("Mon, 01 Jan 2026 00:00:00 GMT") == "2026-01-01"

def test_date_prefix_empty_returns_nodate():
    assert _date_prefix("") == "nodate"
