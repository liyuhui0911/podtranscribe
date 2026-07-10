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
