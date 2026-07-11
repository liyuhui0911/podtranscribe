# src/podtranscribe/transcribers/faster_whisper.py
from pathlib import Path
from .base import Transcript, Transcriber


class FasterWhisperTranscriber(Transcriber):
    name = "faster-whisper"

    def __init__(self, model_size: str = "small", device: str = "auto",
                 compute_type: str = "default", cfg=None, **kwargs):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.cfg = cfg
        self._model = None

    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
        return self._model

    def transcribe(self, audio_path: Path) -> Transcript:
        model = self._load()
        segments, _info = model.transcribe(str(audio_path))
        segs, parts = [], []
        for s in segments:
            seg = {"start": s.start, "end": s.end, "text": s.text.strip()}
            segs.append(seg)
            parts.append(s.text)
        return Transcript(text=" ".join(parts).strip(), segments=segs)
