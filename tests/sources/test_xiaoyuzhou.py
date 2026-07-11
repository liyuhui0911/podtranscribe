# tests/sources/test_xiaoyuzhou.py
"""Tests for the xiaoyuzhou source adapter (Task 6 spike).

Spike (2026-07-10) concluded no public RSS -> adapter raises clear ValueError.
"""
import pytest
from podtranscribe.sources.xiaoyuzhou import XiaoyuzhouSource
from podtranscribe.sources.base import SourceAdapter
from podtranscribe.sources import SOURCES, get_source


# ---- detect ----

def test_detect_xiaoyuzhou_url():
    assert XiaoyuzhouSource.detect("https://www.xiaoyuzhou.fm/podcast/abc123")
    assert XiaoyuzhouSource.detect("https://xiaoyuzhou.fm/podcast/abc123")
    assert XiaoyuzhouSource.detect("https://feeds.xiaoyuzhou.fm/podcast/abc123")


def test_detect_non_xiaoyuzhou_url():
    assert not XiaoyuzhouSource.detect("https://feeds.example.com/podcast.xml")
    assert not XiaoyuzhouSource.detect("https://podcasts.apple.com/us/podcast/id123")


def test_is_source_adapter():
    assert issubclass(XiaoyuzhouSource, SourceAdapter)


# ---- registry ----

def test_xiaoyuzhou_registered_before_rss():
    """XiaoyuzhouSource must be in SOURCES (before RSS fallback)."""
    assert XiaoyuzhouSource in SOURCES
    # Xiaoyuzhou should come before RSS (the catch-all)
    xy_idx = SOURCES.index(XiaoyuzhouSource)
    rss_idx = SOURCES.index(
        next(s for s in SOURCES if s.__name__ == "RSSSource")
    )
    assert xy_idx < rss_idx


def test_get_source_returns_xiaoyuzhou_adapter():
    src = get_source("https://www.xiaoyuzhou.fm/podcast/abc123")
    assert isinstance(src, XiaoyuzhouSource)


# ---- clear error on use ----

def test_fetch_podcast_meta_raises():
    src = XiaoyuzhouSource("https://www.xiaoyuzhou.fm/podcast/abc")
    with pytest.raises(ValueError, match="小宇宙"):
        src.fetch_podcast_meta()


def test_list_episodes_raises():
    src = XiaoyuzhouSource("https://www.xiaoyuzhou.fm/podcast/abc")
    with pytest.raises(ValueError, match="RSS"):
        src.list_episodes()


def test_download_episode_raises():
    src = XiaoyuzhouSource("https://www.xiaoyuzhou.fm/podcast/abc")
    with pytest.raises(ValueError, match="spike"):
        src.download_episode(None, None)


def test_get_source_xiaoyuzhou_raises_on_list():
    """get_source returns the adapter; calling list_episodes raises clear error."""
    src = get_source("https://www.xiaoyuzhou.fm/podcast/abc123")
    with pytest.raises(ValueError, match="小宇宙"):
        src.list_episodes()
