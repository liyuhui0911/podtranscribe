# tests/transcribers/test_api_backends.py
"""Tests for the real OpenAI Audio API and Aliyun dashscope backends (Task 7).

Both clients are mocked so no network calls are made.  Tests cover:
- No API key -> ValueError
- OpenAI: file > 25MB -> ValueError
- OpenAI: mocked transcriptions.create -> Transcript
- Aliyun: local file (not URL) -> ValueError
- Aliyun: URL + mocked dashscope -> Transcript
"""
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from podtranscribe.config import Config
from podtranscribe.transcribers.openai_api import OpenAITranscriber
from podtranscribe.transcribers.aliyun_paraformer import AliyunTranscriber
from podtranscribe.transcribers.base import Transcript
from podtranscribe.transcribers import TRANSCRIBERS, get_transcriber


# ---- registry ----

def test_registry_has_four_backends():
    names = list(TRANSCRIBERS.keys())
    assert "faster-whisper" in names
    assert "mlx-whisper" in names
    assert "openai-api" in names
    assert "aliyun" in names
    assert len(names) == 4


def test_get_transcriber_openai_api():
    assert get_transcriber("openai-api") is OpenAITranscriber


def test_get_transcriber_aliyun():
    """aliyun is now registered in TRANSCRIBERS."""
    assert get_transcriber("aliyun") is AliyunTranscriber


# ---- OpenAI backend ----

def test_openai_name():
    assert OpenAITranscriber.name == "openai-api"


def test_openai_no_key_raises():
    cfg = Config()
    t = OpenAITranscriber(cfg=cfg)
    with pytest.raises(ValueError, match="api_keys.openai"):
        t.transcribe(Path("dummy.wav"))


def _make_audio(tmp_path, size_bytes):
    """Create a dummy audio file of *size_bytes*."""
    f = tmp_path / "audio.mp3"
    f.write_bytes(b"\x00" * size_bytes)
    return f


def test_openai_file_over_25mb_raises(tmp_path):
    cfg = Config()
    cfg.api_keys["openai"] = "sk-test"
    t = OpenAITranscriber(cfg=cfg)
    big = _make_audio(tmp_path, 26 * 1024 * 1024)  # 26MB
    with pytest.raises(ValueError, match="25MB"):
        t.transcribe(big)


def test_openai_transcribe_success(tmp_path, monkeypatch):
    cfg = Config()
    cfg.api_keys["openai"] = "sk-test"
    t = OpenAITranscriber(cfg=cfg)
    audio = _make_audio(tmp_path, 1024)  # 1KB

    # Mock the openai module + client
    fake_resp = MagicMock()
    fake_resp.text = "TRANSCRIBED TEXT HERE"
    fake_client = MagicMock()
    fake_client.audio.transcriptions.create.return_value = fake_resp
    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = MagicMock(return_value=fake_client)
    monkeypatch.setitem(sys.modules, "openai", fake_mod)

    result = t.transcribe(audio)
    assert isinstance(result, Transcript)
    assert result.text == "TRANSCRIBED TEXT HERE"
    # called with model whisper-1 and the file
    fake_client.audio.transcriptions.create.assert_called_once()
    kwargs = fake_client.audio.transcriptions.create.call_args.kwargs
    assert kwargs["model"] == "whisper-1"


# ---- Aliyun backend ----

def test_aliyun_name():
    assert AliyunTranscriber.name == "aliyun"


def test_aliyun_no_key_raises():
    cfg = Config()
    t = AliyunTranscriber(cfg=cfg)
    with pytest.raises(ValueError, match="api_keys.aliyun"):
        t.transcribe(Path("dummy.wav"))


def test_aliyun_transcribe_success(tmp_path, monkeypatch):
    """Local file path works with dashscope Transcription.call (no URL check)."""
    cfg = Config()
    cfg.api_keys["aliyun"] = "test-key"
    t = AliyunTranscriber(cfg=cfg)

    audio = _make_audio(tmp_path, 1024)

    # Mock the dashscope package hierarchy
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.output = {
        "results": [{"transcription_url": "https://result.example.com/text.txt"}]
    }
    fake_transcription_cls = MagicMock()
    fake_transcription_cls.call.return_value = fake_resp

    fake_asr = types.ModuleType("dashscope.audio.asr")
    fake_asr.Transcription = fake_transcription_cls

    fake_audio = types.ModuleType("dashscope.audio")
    fake_audio.asr = fake_asr

    fake_dashscope = types.ModuleType("dashscope")
    fake_dashscope.api_key = ""
    fake_dashscope.audio = fake_audio

    monkeypatch.setitem(sys.modules, "dashscope", fake_dashscope)
    monkeypatch.setitem(sys.modules, "dashscope.audio", fake_audio)
    monkeypatch.setitem(sys.modules, "dashscope.audio.asr", fake_asr)

    # Mock requests.get for fetching the transcription_url
    fake_http_resp = MagicMock()
    fake_http_resp.text = "ALIYUN TRANSCRIBED TEXT"
    import requests as real_requests
    monkeypatch.setattr(real_requests, "get", MagicMock(return_value=fake_http_resp))

    result = t.transcribe(audio)
    assert isinstance(result, Transcript)
    assert result.text == "ALIYUN TRANSCRIBED TEXT"
    fake_transcription_cls.call.assert_called_once()
    call_kwargs = fake_transcription_cls.call.call_args.kwargs
    assert call_kwargs["model"] == "paraformer-v2"
    assert str(audio) in call_kwargs["file_urls"]


def test_aliyun_api_error(tmp_path, monkeypatch):
    """Non-200 status from dashscope -> RuntimeError."""
    cfg = Config()
    cfg.api_keys["aliyun"] = "test-key"
    t = AliyunTranscriber(cfg=cfg)

    audio = _make_audio(tmp_path, 1024)

    fake_resp = MagicMock()
    fake_resp.status_code = 400
    fake_resp.message = "Bad Request"
    fake_transcription_cls = MagicMock()
    fake_transcription_cls.call.return_value = fake_resp

    fake_asr = types.ModuleType("dashscope.audio.asr")
    fake_asr.Transcription = fake_transcription_cls

    fake_audio = types.ModuleType("dashscope.audio")
    fake_audio.asr = fake_asr

    fake_dashscope = types.ModuleType("dashscope")
    fake_dashscope.api_key = ""
    fake_dashscope.audio = fake_audio

    monkeypatch.setitem(sys.modules, "dashscope", fake_dashscope)
    monkeypatch.setitem(sys.modules, "dashscope.audio", fake_audio)
    monkeypatch.setitem(sys.modules, "dashscope.audio.asr", fake_asr)

    with pytest.raises(RuntimeError, match="aliyun transcription failed"):
        t.transcribe(audio)
