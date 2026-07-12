# src/podtranscribe/sources/rss.py
import calendar
import feedparser
import requests
from pathlib import Path
from .base import Episode, SourceAdapter


def _entry_sort_key(e) -> float:
    """按发布时间降序排的 key；无日期返回 0（排末尾）。"""
    pt = e.get("published_parsed") or e.get("updated_parsed")
    try:
        return calendar.timegm(pt) if pt else 0
    except Exception:
        return 0


class RSSSource(SourceAdapter):
    platform = "rss"

    def __init__(self, feed_url: str):
        self.feed_url = feed_url

    @classmethod
    def detect(cls, url: str) -> bool:
        return True  # 兜底源

    def _parse(self):
        return feedparser.parse(self.feed_url)

    def fetch_podcast_meta(self) -> dict:
        feed = self._parse()
        return {"title": feed.feed.get("title", "Untitled"), "feed_url": self.feed_url}

    def list_episodes(self) -> list[Episode]:
        feed = self._parse()
        title = feed.feed.get("title", "Untitled")
        eps = []
        for e in sorted(feed.entries, key=_entry_sort_key, reverse=True):
            enc = next((l for l in e.get("enclosures", []) if l.get("href")), None)
            if not enc:
                continue
            eps.append(Episode(
                guid=e.get("id") or e.get("link") or "",
                title=e.get("title", "Untitled"),
                enclosure_url=enc["href"],
                published_at=e.get("published", ""),
                podcast_id=self.feed_url,
                podcast_title=title,
                shownotes=e.get("summary", "") or (e.get("content", [{}])[0].get("value", "") if e.get("content") else ""),
            ))
        return eps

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
