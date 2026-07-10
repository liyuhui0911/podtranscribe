# src/podtranscribe/sources/__init__.py
from .base import SourceAdapter
from .rss import RSSSource
from .apple import AppleSource

# 先匹配 Apple（更具体）；RSS 作为兜底。
SOURCES = [AppleSource, RSSSource]


def get_source(url: str) -> SourceAdapter:
    if "xiaoyuzhou.fm" in url or "xiaoyuzhou" in url:
        raise ValueError("小宇宙暂不支持（v1），请用公开 RSS/Apple 链接；完整支持在 Plan 4")
    for cls in SOURCES:
        if cls.detect(url):
            return cls(url)
    # RSSSource.detect 恒为 True，所以这里实际到不了
    raise ValueError(f"No source adapter matched URL: {url}")
