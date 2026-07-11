# src/podtranscribe/paths.py
import re
import hashlib
from email.utils import parsedate_to_datetime
from pathlib import Path


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return text or "untitled"


def episode_dir(data_dir, podcast_slug: str, episode_slug: str) -> Path:
    return Path(data_dir) / podcast_slug / episode_slug


def _date_prefix(published_at: str) -> str:
    if not published_at:
        return "nodate"
    # 先试 ISO 8601（小宇宙等现代 API 返回的格式）
    try:
        from datetime import datetime
        return datetime.fromisoformat(published_at.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        pass
    # 再试 RFC 2822（RSS feed 传统格式）
    try:
        return parsedate_to_datetime(published_at).strftime("%Y-%m-%d")
    except Exception:
        return "nodate"


def _guid_hash(guid: str) -> str:
    return hashlib.md5(guid.encode("utf-8")).hexdigest()[:6]


def episode_slug(episode) -> str:
    """单集目录 slug：日期-标题-guid短hash，避免同名单集撞名覆盖。"""
    date = _date_prefix(getattr(episode, "published_at", ""))
    title = slugify(getattr(episode, "title", "untitled"))
    gh = _guid_hash(getattr(episode, "guid", ""))
    return f"{date}-{title}-{gh}"
