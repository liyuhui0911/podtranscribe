# src/podtranscribe/sources/xiaoyuzhou.py
"""Xiaoyuzhou (小宇宙) source adapter.

Spike (2026-07-10) concluded that xiaoyuzhou.fm does not expose a public RSS
feed.  The domain has no resolvable A/AAAA records and no public documentation
of an RSS endpoint exists.  This adapter therefore raises a clear
``ValueError`` directing users to RSS or Apple Podcasts links instead.

See ``docs/superpowers/spikes/xiaoyuzhou-rss-spike.md`` for the full spike record.
"""
from pathlib import Path
from .base import Episode, SourceAdapter

_UNSUPPORTED_MSG = (
    "小宇宙 (xiaoyuzhou.fm) 暂不支持：无公开 RSS feed。"
    "请使用播客的原始 RSS 链接或 Apple Podcasts 链接。"
    "详见 docs/superpowers/spikes/xiaoyuzhou-rss-spike.md"
)


class XiaoyuzhouSource(SourceAdapter):
    """Adapter for xiaoyuzhou.fm URLs.

    Always raises ``ValueError`` because xiaoyuzhou does not provide a public
    RSS feed (see spike doc).  This exists so the error message is clear and
    discoverable rather than a generic "no source matched" fallback.
    """

    platform = "xiaoyuzhou"

    def __init__(self, url: str = ""):
        self.url = url

    @classmethod
    def detect(cls, url: str) -> bool:
        return "xiaoyuzhou.fm" in url or "xiaoyuzhou" in url

    def fetch_podcast_meta(self) -> dict:
        raise ValueError(_UNSUPPORTED_MSG)

    def list_episodes(self) -> list[Episode]:
        raise ValueError(_UNSUPPORTED_MSG)

    def download_episode(self, episode: Episode, dest: Path) -> Path:
        raise ValueError(_UNSUPPORTED_MSG)
