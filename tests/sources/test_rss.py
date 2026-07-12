# tests/sources/test_rss.py
from pathlib import Path
from unittest.mock import patch, MagicMock
from podtranscribe.sources.rss import RSSSource

FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_feed.xml"
MULTI_FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_feed_multi.xml"

def test_list_episodes_parses_feed():
    src = RSSSource(str(FIXTURE))
    eps = src.list_episodes()
    assert len(eps) == 1
    assert eps[0].guid == "ep-001"
    assert eps[0].title == "第1期：钱"
    assert eps[0].enclosure_url == "https://example.com/ep1.mp3"
    assert eps[0].podcast_title == "大方谈钱"


def test_list_episodes_extracts_shownotes():
    """Episode.shownotes is populated from the feed entry's summary/description."""
    src = RSSSource(str(FIXTURE))
    eps = src.list_episodes()
    assert eps[0].shownotes == "本期聊钱的本质和复利的力量。"

def test_list_episodes_sorted_newest_first():
    src = RSSSource(str(MULTI_FIXTURE))
    eps = src.list_episodes()
    assert [e.guid for e in eps] == ["new-ep", "old-ep"]  # 新的在前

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
