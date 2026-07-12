# src/podtranscribe/sources/xiaoyuzhou.py
"""Xiaoyuzhou (小宇宙, xiaoyuzhoufm.com) source adapter.

Parses Next.js __NEXT_DATA__ JSON from episode/podcast pages to extract
audio URLs and metadata.  No RSS feed needed.
"""
import json
import re
import requests
from pathlib import Path
from .base import Episode, SourceAdapter

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def _fetch_next_data(url: str) -> dict:
    """Fetch a xiaoyuzhoufm.com page and parse __NEXT_DATA__ JSON."""
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    m = _NEXT_DATA_RE.search(resp.text)
    if not m:
        raise ValueError(f"Cannot find __NEXT_DATA__ on {url}")
    return json.loads(m.group(1))


def _parse_episode(raw: dict, podcast_title: str, podcast_id: str) -> Episode:
    """Convert a raw episode dict from __NEXT_DATA__ to an Episode."""
    return Episode(
        guid=raw.get("eid", ""),
        title=raw.get("title", "Untitled"),
        enclosure_url=raw.get("enclosure", {}).get("url", ""),
        published_at=raw.get("pubDate", ""),
        podcast_id=podcast_id,
        podcast_title=podcast_title,
        shownotes=raw.get("shownotes", "") or raw.get("description", ""),
    )


class XiaoyuzhouSource(SourceAdapter):
    """Source adapter for xiaoyuzhoufm.com episode/podcast URLs.

    Supports two URL formats:
    - Episode: https://www.xiaoyuzhoufm.com/episode/<eid>
    - Podcast: https://www.xiaoyuzhoufm.com/podcast/<pid>
    """

    platform = "xiaoyuzhou"

    def __init__(self, url: str = ""):
        self.url = url
        self._is_episode = "/episode/" in url
        self._is_podcast = "/podcast/" in url
        self._data = None
        self._podcast_meta = None

    @classmethod
    def detect(cls, url: str) -> bool:
        return "xiaoyuzhoufm.com" in url or "xiaoyuzhou" in url

    def _ensure_data(self):
        if self._data is not None:
            return
        self._data = _fetch_next_data(self.url)

    def fetch_podcast_meta(self) -> dict:
        self._ensure_data()
        props = self._data.get("props", {}).get("pageProps", {})
        if self._is_episode:
            ep = props.get("episode", {})
            pod = ep.get("podcast", {})
            self._podcast_meta = {
                "title": pod.get("title", "Untitled"),
                "feed_url": self.url,
                "pid": pod.get("pid", ep.get("pid", "")),
            }
        else:
            pod = props.get("podcast", {})
            self._podcast_meta = {
                "title": pod.get("title", "Untitled"),
                "feed_url": self.url,
                "pid": pod.get("pid", ""),
            }
        return self._podcast_meta

    def list_episodes(self) -> list[Episode]:
        self._ensure_data()
        if self._podcast_meta is None:
            self.fetch_podcast_meta()
        props = self._data.get("props", {}).get("pageProps", {})
        if self._is_episode:
            # Single episode URL: return just that one episode
            ep = props.get("episode", {})
            return [_parse_episode(ep, self._podcast_meta["title"], self._podcast_meta.get("pid", ""))]
        else:
            # Podcast URL: return all episodes from the page
            pod = props.get("podcast", {})
            eps_raw = pod.get("episodes", [])
            return [
                _parse_episode(ep, self._podcast_meta["title"], self._podcast_meta.get("pid", ""))
                for ep in eps_raw
            ]

    def download_episode(self, episode: Episode, dest: Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        resp = requests.get(episode.enclosure_url, stream=True, timeout=60)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(8192):
                if chunk:
                    f.write(chunk)
        return dest
