# tests/transcribers/test_faster_whisper.py
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock
from podtranscribe.transcribers.faster_whisper import FasterWhisperTranscriber

def _install_fake_whisper(monkeypatch, segs):
    fake_mod = types.ModuleType("faster_whisper")

    class FakeSeg:
        def __init__(s, start, end, text):
            s.start, s.end, s.text = start, end, text

    class FakeModel:
        def __init__(self, *a, **k):
            self._segs = segs
        def transcribe(self, audio):
            return iter(self._segs), MagicMock()

    fake_mod.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod)

def test_transcribe_returns_text_and_segments(tmp_path, monkeypatch):
    _install_fake_whisper(monkeypatch, [type("S", (), {"start": 0.0, "end": 1.0, "text": "hello "})()])
    t = FasterWhisperTranscriber(model_size="tiny")
    out = t.transcribe(Path("ignored.wav"))
    assert out.text == "hello"
    assert out.segments[0]["text"] == "hello"

def test_lazy_import_only_when_transcribing(monkeypatch):
    # 构造 transcriber 时不应 import faster_whisper
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
    sys.modules.pop("faster_whisper", None)
    FasterWhisperTranscriber()
    assert "faster_whisper" not in sys.modules
