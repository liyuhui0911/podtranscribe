# tests/transcribers/test_registry.py
"""Tests for the backend registry (TRANSCRIBERS + get_transcriber)."""
import pytest
from podtranscribe.transcribers import get_transcriber, TRANSCRIBERS
from podtranscribe.transcribers.base import Transcriber


def test_registry_has_four_backends():
    names = list(TRANSCRIBERS.keys())
    assert "faster-whisper" in names
    assert "mlx-whisper" in names
    assert "openai-api" in names
    assert "aliyun" in names
    assert len(names) == 4


def test_get_transcriber_returns_transcriber_subclass():
    for name in ("faster-whisper", "mlx-whisper", "openai-api", "aliyun"):
        cls = get_transcriber(name)
        assert issubclass(cls, Transcriber)


def test_get_transcriber_unknown_raises_value_error():
    with pytest.raises(ValueError, match="unknown backend"):
        get_transcriber("nonexistent")


def test_get_transcriber_returns_correct_classes():
    from podtranscribe.transcribers.faster_whisper import FasterWhisperTranscriber
    from podtranscribe.transcribers.mlx_whisper import MlxWhisperTranscriber
    from podtranscribe.transcribers.openai_api import OpenAITranscriber
    from podtranscribe.transcribers.aliyun_paraformer import AliyunTranscriber

    assert get_transcriber("faster-whisper") is FasterWhisperTranscriber
    assert get_transcriber("mlx-whisper") is MlxWhisperTranscriber
    assert get_transcriber("openai-api") is OpenAITranscriber
    assert get_transcriber("aliyun") is AliyunTranscriber
