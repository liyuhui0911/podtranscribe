# src/podtranscribe/sources/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Episode:
    guid: str
    title: str
    enclosure_url: str
    published_at: str
    podcast_id: str
    podcast_title: str
    shownotes: str = ""


class SourceAdapter(ABC):
    platform: str = "unknown"

    @classmethod
    @abstractmethod
    def detect(cls, url: str) -> bool:
        ...

    @abstractmethod
    def fetch_podcast_meta(self) -> dict:
        ...

    @abstractmethod
    def list_episodes(self) -> list[Episode]:
        ...

    @abstractmethod
    def download_episode(self, episode: Episode, dest: Path) -> Path:
        ...
