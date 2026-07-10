# src/podtranscribe/transcribers/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Transcript:
    text: str
    segments: list


class Transcriber(ABC):
    name: str = "base"

    @abstractmethod
    def transcribe(self, audio_path: Path) -> Transcript:
        ...
