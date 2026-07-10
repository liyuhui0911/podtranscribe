# tests/transcribers/test_base.py
import pytest
from podtranscribe.transcribers.base import Transcript, Transcriber

def test_transcript_dataclass():
    t = Transcript(text="hello", segments=[{"start": 0.0, "end": 1.0, "text": "hello"}])
    assert t.text == "hello"

def test_transcriber_abstract():
    with pytest.raises(TypeError):
        Transcriber()
