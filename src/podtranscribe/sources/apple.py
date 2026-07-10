# src/podtranscribe/sources/apple.py
import re
import requests
from .rss import RSSSource

ITUNES_LOOKUP = "https://itunes.apple.com/lookup"


class AppleSource(RSSSource):
    """Apple Podcasts：经 iTunes Lookup API 解析节目的 RSS，然后作为 RSS 源使用。"""

    platform = "apple"

    def __init__(self, url: str):
        m = re.search(r"id(\d+)", url)
        if not m:
            raise ValueError(f"Not an Apple Podcast URL (no id): {url}")
        resp = requests.get(ITUNES_LOOKUP, params={"id": m.group(1)}, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results", [])
        if not results:
            raise ValueError(f"iTunes Lookup returned no result for {url}")
        feed_url = results[0]["feedUrl"]
        super().__init__(feed_url)

    @classmethod
    def detect(cls, url: str) -> bool:
        return "podcasts.apple.com" in url
