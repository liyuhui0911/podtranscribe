# src/podtranscribe/transcribers/mlx_whisper.py
from pathlib import Path
from .base import Transcript, Transcriber


class MlxWhisperTranscriber(Transcriber):
    """Transcriber backed by `mlx-whisper` (Apple Silicon optimised)."""

    name = "mlx-whisper"

    def __init__(self, model_size: str = "small", cfg=None, **kwargs):
        self.model_size = model_size
        self.cfg = cfg
        self._model = None

    def _load(self):
        if self._model is None:
            import mlx_whisper
            self._model = mlx_whisper
        return self._model

    def transcribe(self, audio_path: Path) -> Transcript:
        mlx = self._load()
        result = mlx.transcribe(
            str(audio_path),
            path_or_hf_repo=f"mlx-community/whisper-{self.model_size}-mlx",
        )
        text = result.get("text", "").strip()
        segs = []
        for s in result.get("segments", []):
            segs.append({
                "start": s.get("start", 0.0),
                "end": s.get("end", 0.0),
                "text": s.get("text", "").strip(),
            })
        return Transcript(text=text, segments=segs)
