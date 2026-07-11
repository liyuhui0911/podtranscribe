# src/podtranscribe/transcribers/__init__.py
from .base import Transcript, Transcriber
from .faster_whisper import FasterWhisperTranscriber
from .mlx_whisper import MlxWhisperTranscriber
from .openai_api import OpenAITranscriber
from .aliyun_paraformer import AliyunTranscriber

#: Registry of all available transcriber backends (name -> class).
#: Every class lazily imports its optional dependency, so importing this
#: module never requires faster-whisper / mlx-whisper / openai / dashscope
#: to be installed.
# aliyun 实验性（需手动 HTTPS URL，CLI 暂不支持），不注册
TRANSCRIBERS: dict[str, type[Transcriber]] = {
    "faster-whisper": FasterWhisperTranscriber,
    "mlx-whisper": MlxWhisperTranscriber,
    "openai-api": OpenAITranscriber,
}


def get_transcriber(name: str) -> type[Transcriber]:
    """Return the transcriber class registered under *name*.

    Raises ``ValueError`` if *name* is not a known backend.
    """
    if name not in TRANSCRIBERS:
        raise ValueError(
            f"unknown backend '{name}'; available: {list(TRANSCRIBERS.keys())}"
        )
    return TRANSCRIBERS[name]
