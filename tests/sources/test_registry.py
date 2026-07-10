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
