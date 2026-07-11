# tests/transcribers/test_mlx_whisper.py
"""Tests for MlxWhisperTranscriber (mocked mlx_whisper package)."""
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock
from podtranscribe.transcribers.mlx_whisper import MlxWhisperTranscriber


def _install_fake_mlx(monkeypatch, text_result="hello world"):
    fake_mod = types.ModuleType("mlx_whisper")

    def fake_transcribe(audio, *, path_or_hf_repo=None, **kwargs):
        return {"text": text_result, "segments": [{"start": 0.0, "end": 1.0, "text": text_result}]}

    fake_mod.transcribe = fake_transcribe
    monkeypatch.setitem(sys.modules, "mlx_whisper", fake_mod)


def test_mlx_transcribe_returns_text_and_segments(tmp_path, monkeypatch):
    _install_fake_mlx(monkeypatch, "hello from mlx")
    t = MlxWhisperTranscriber(model_size="small")
    out = t.transcribe(Path("ignored.wav"))
    assert out.text == "hello from mlx"
    assert len(out.segments) == 1
    assert out.segments[0]["text"] == "hello from mlx"


def test_mlx_lazy_import_only_when_transcribing(monkeypatch):
    monkeypatch.delitem(sys.modules, "mlx_whisper", raising=False)
    sys.modules.pop("mlx_whisper", None)
    # Constructing the transcriber should NOT import mlx_whisper
    MlxWhisperTranscriber(model_size="small")
    assert "mlx_whisper" not in sys.modules


def test_mlx_name_attribute():
    assert MlxWhisperTranscriber.name == "mlx-whisper"
