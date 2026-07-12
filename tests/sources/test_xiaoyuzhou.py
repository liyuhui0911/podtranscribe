# tests/sources/test_xiaoyuzhou.py
"""Tests for the xiaoyuzhou (xiaoyuzhoufm.com) source adapter.

The adapter parses Next.js __NEXT_DATA__ JSON from episode/podcast pages
to extract audio URLs and metadata.  No RSS feed is needed.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from podtranscribe.sources.xiaoyuzhou import XiaoyuzhouSource
from podtranscribe.sources.base import Episode, SourceAdapter
from podtranscribe.sources import SOURCES, get_source

EPISODE_URL = "https://www.xiaoyuzhoufm.com/episode/6a4f5b971e32575f5eb3b716"
PODCAST_URL = "https://www.xiaoyuzhoufm.com/podcast/abc123"

# Minimal __NEXT_DATA__ for an episode page.
EPISODE_NEXT_DATA = {
    "props": {
        "pageProps": {
            "episode": {
                "eid": "6a4f5b971e32575f5eb3b716",
                "pid": "abc123",
                "title": "测试单集",
                "enclosure": {"url": "https://media.xyzcdn.net/test/ep1.m4a"},
                "pubDate": "2026-07-10T10:00:00Z",
                "duration": 1800,
                "shownotes": "<p>本期讨论测试方法论。</p>",
                "description": "纯文本摘要",
                "podcast": {"title": "测试播客", "pid": "abc123"},
            }
        }
    }
}

# Minimal __NEXT_DATA__ for a podcast page.
PODCAST_NEXT_DATA = {
    "props": {
        "pageProps": {
            "podcast": {
                "title": "测试播客",
                "pid": "abc123",
                "episodeCount": 2,
                "episodes": [
                    {
                        "eid": "ep1",
                        "title": "第1集",
                        "enclosure": {"url": "https://media.xyzcdn.net/ep1.m4a"},
                        "pubDate": "2026-07-10T10:00:00Z",
                    },
                    {
                        "eid": "ep2",
                        "title": "第2集",
                        "enclosure": {"url": "https://media.xyzcdn.net/ep2.m4a"},
                        "pubDate": "2026-07-09T10:00:00Z",
                    },
                ],
            }
        }
    }
}


def _wrap_next_data(data: dict) -> str:
    """Build an HTML page embedding ``data`` as __NEXT_DATA__ JSON."""
    return (
        "<html><head>"
        f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
        "</head><body></body></html>"
    )


def _mock_page_response(data: dict) -> MagicMock:
    resp = MagicMock()
    resp.text = _wrap_next_data(data)
    resp.raise_for_status = MagicMock()
    return resp


# ---- detect ----

def test_detect_xiaoyuzhoufm_url():
    assert XiaoyuzhouSource.detect(EPISODE_URL)
    assert XiaoyuzhouSource.detect(PODCAST_URL)
    assert XiaoyuzhouSource.detect("https://www.xiaoyuzhoufm.com/episode/abc")


def test_detect_legacy_xiaoyuzhou_substring():
    # 'xiaoyuzhou' substring still matches (back-compat / generic host).
    assert XiaoyuzhouSource.detect("https://www.xiaoyuzhou.fm/podcast/abc123")


def test_detect_non_xiaoyuzhou_url():
    assert not XiaoyuzhouSource.detect("https://feeds.example.com/podcast.xml")
    assert not XiaoyuzhouSource.detect("https://podcasts.apple.com/us/podcast/id123")


def test_is_source_adapter():
    assert issubclass(XiaoyuzhouSource, SourceAdapter)


# ---- registry ----

def test_xiaoyuzhou_registered_before_rss():
    """XiaoyuzhouSource must be in SOURCES (before RSS fallback)."""
    assert XiaoyuzhouSource in SOURCES
    xy_idx = SOURCES.index(XiaoyuzhouSource)
    rss_idx = SOURCES.index(
        next(s for s in SOURCES if s.__name__ == "RSSSource")
    )
    assert xy_idx < rss_idx


def test_get_source_returns_xiaoyuzhou_adapter():
    src = get_source(EPISODE_URL)
    assert isinstance(src, XiaoyuzhouSource)


# ---- episode URL: single episode ----

def test_episode_url_list_returns_single_episode():
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        eps = src.list_episodes()
    assert len(eps) == 1
    ep = eps[0]
    assert isinstance(ep, Episode)
    assert ep.guid == "6a4f5b971e32575f5eb3b716"
    assert ep.title == "测试单集"
    assert ep.enclosure_url == "https://media.xyzcdn.net/test/ep1.m4a"
    assert ep.published_at == "2026-07-10T10:00:00Z"
    assert ep.podcast_id == "abc123"
    assert ep.podcast_title == "测试播客"


def test_episode_url_fetch_podcast_meta():
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        meta = src.fetch_podcast_meta()
    assert meta["title"] == "测试播客"
    assert meta["pid"] == "abc123"
    assert meta["feed_url"] == EPISODE_URL


def test_episode_url_extracts_shownotes():
    """Episode.shownotes is populated from raw shownotes (falls back to description)."""
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        eps = src.list_episodes()
    assert eps[0].shownotes == "<p>本期讨论测试方法论。</p>"


# ---- podcast URL: multiple episodes ----

def test_podcast_url_list_returns_multiple_episodes():
    resp = _mock_page_response(PODCAST_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(PODCAST_URL)
        eps = src.list_episodes()
    assert len(eps) == 2
    assert [e.guid for e in eps] == ["ep1", "ep2"]
    assert eps[0].title == "第1集"
    assert eps[0].enclosure_url == "https://media.xyzcdn.net/ep1.m4a"
    assert eps[0].podcast_title == "测试播客"
    assert eps[0].podcast_id == "abc123"


def test_podcast_url_fetch_podcast_meta():
    resp = _mock_page_response(PODCAST_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(PODCAST_URL)
        meta = src.fetch_podcast_meta()
    assert meta["title"] == "测试播客"
    assert meta["pid"] == "abc123"
    assert meta["feed_url"] == PODCAST_URL


# ---- page parsing edge cases ----

def test_missing_next_data_raises():
    resp = MagicMock()
    resp.text = "<html><body>no next data here</body></html>"
    resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        with pytest.raises(ValueError, match="__NEXT_DATA__"):
            src.list_episodes()


def test_data_cached_between_calls():
    """_ensure_data only fetches once; repeated calls reuse the cache."""
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp) as mock_get:
        src = XiaoyuzhouSource(EPISODE_URL)
        src.fetch_podcast_meta()
        src.list_episodes()
    assert mock_get.call_count == 1


# ---- download ----

def test_download_episode_writes_file(tmp_path):
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        ep = src.list_episodes()[0]
    dest = tmp_path / "ep1.m4a"
    dl_resp = MagicMock()
    dl_resp.iter_content.return_value = [b"audio-bytes"]
    dl_resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=dl_resp) as mock_get:
        out = src.download_episode(ep, dest)
    assert out == dest
    assert dest.read_bytes() == b"audio-bytes"
    mock_get.assert_called_once_with(
        "https://media.xyzcdn.net/test/ep1.m4a", stream=True, timeout=60
    )


def test_download_creates_parent_dirs(tmp_path):
    resp = _mock_page_response(EPISODE_NEXT_DATA)
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        src = XiaoyuzhouSource(EPISODE_URL)
        ep = src.list_episodes()[0]
    dest = tmp_path / "nested" / "dir" / "ep1.m4a"
    dl_resp = MagicMock()
    dl_resp.iter_content.return_value = [b"x"]
    dl_resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=dl_resp):
        out = src.download_episode(ep, dest)
    assert out.read_bytes() == b"x"


# ---- integration (opt-in) ----

@pytest.mark.skipif(
    not os.environ.get("RUN_INTEGRATION"),
    reason="needs network; set RUN_INTEGRATION=1 to enable",
)
def test_integration_real_episode_url():
    src = XiaoyuzhouSource(EPISODE_URL)
    eps = src.list_episodes()
    assert len(eps) == 1
    assert eps[0].enclosure_url.startswith("https://")
