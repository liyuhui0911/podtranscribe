# src/podtranscribe/sources/__init__.py
from .base import SourceAdapter
from .rss import RSSSource
from .apple import AppleSource
from .xiaoyuzhou import XiaoyuzhouSource

# Xiaoyuzhou first (most specific, parses xiaoyuzhoufm.com pages);
# Apple next (specific); RSS as catch-all fallback.
SOURCES = [XiaoyuzhouSource, AppleSource, RSSSource]


def get_source(url: str) -> SourceAdapter:
    """Return the first source adapter whose ``detect`` matches *url*."""
    for cls in SOURCES:
        if cls.detect(url):
            return cls(url)
    # RSSSource.detect always returns True, so this is unreachable
    raise ValueError(f"No source adapter matched URL: {url}")
