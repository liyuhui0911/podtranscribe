# src/podtranscribe/transcribers/aliyun_paraformer.py
"""Aliyun (DashScope) Paraformer transcription backend."""
from pathlib import Path
from .base import Transcript, Transcriber


class AliyunTranscriber(Transcriber):
    """Transcriber using DashScope Paraformer (阿里云语音识别).

    Uses ``dashscope.audio.asr.Transcription.call()`` which accepts both
    local file paths and HTTPS URLs.  The API is asynchronous but
    ``call()`` blocks until completion.
    """

    name = "aliyun"

    def __init__(self, model_size: str = "paraformer-v2", cfg=None, **kwargs):
        self.cfg = cfg
        self.model = model_size

    def transcribe(self, audio_path: Path) -> Transcript:
        key = self.cfg.api_keys.get("aliyun", "") if self.cfg else ""
        if not key:
            raise ValueError("aliyun 需 api_keys.aliyun（DashScope API key）")
        import dashscope
        from dashscope.audio.asr import Transcription
        dashscope.api_key = key
        resp = Transcription.call(
            model=self.model,
            file_urls=[str(audio_path)],
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"aliyun transcription failed: {resp.message} (code={resp.status_code})"
            )
        text = ""
        results = resp.output.get("results", []) if resp.output else []
        if results:
            # 取 transcription_url 获取完整文本
            url = results[0].get("transcription_url", "")
            if url:
                import requests
                text = requests.get(url, timeout=30).text
            else:
                text = results[0].get("text", "")
        return Transcript(text=text, segments=[])