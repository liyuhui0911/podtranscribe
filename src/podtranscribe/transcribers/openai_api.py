# src/podtranscribe/transcribers/openai_api.py
from pathlib import Path
from .base import Transcript, Transcriber

#: OpenAI Audio API hard limit for a single file (25 MB).
_OPENAI_MAX_BYTES = 25 * 1024 * 1024


class OpenAITranscriber(Transcriber):
    """Transcriber backed by the OpenAI Audio Transcription API (whisper-1).

    Requires ``cfg.api_keys["openai"]``.  The audio file must be <= 25 MB
    (OpenAI API hard limit); larger files should use a local backend
    (``faster-whisper`` / ``mlx-whisper``).
    """

    name = "openai-api"

    def __init__(self, model_size: str = "whisper-1", cfg=None, **kwargs):
        self.model_size = model_size
        self.cfg = cfg
        self._client = None

    def transcribe(self, audio_path: Path) -> Transcript:
        key = self.cfg.api_keys.get("openai", "") if self.cfg else ""
        if not key:
            raise ValueError("openai-api 需 api_keys.openai")
        size = audio_path.stat().st_size
        if size > _OPENAI_MAX_BYTES:
            raise ValueError(
                f"音频 {size / 1024 / 1024:.1f}MB 超过 OpenAI API 25MB 限制，"
                f"请用本地 backend（faster-whisper / mlx-whisper）"
            )
        from openai import OpenAI
        if self._client is None:
            self._client = OpenAI(api_key=key)
        with open(audio_path, "rb") as f:
            resp = self._client.audio.transcriptions.create(
                model="whisper-1", file=f
            )
        return Transcript(text=resp.text, segments=[])
