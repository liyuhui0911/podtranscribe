# src/podtranscribe/transcribers/aliyun_paraformer.py
"""Aliyun (DashScope) Paraformer transcription backend."""
from pathlib import Path
from .base import Transcript, Transcriber


class AliyunTranscriber(Transcriber):
    """Transcriber using DashScope Paraformer (阿里云语音识别).

    Uses ``dashscope.audio.asr.Transcription`` with HTTP/HTTPS URLs
    (not local file paths).  The CLI passes the original enclosure URL
    from the podcast feed when available.  Without a public URL this
    transcriber raises ``ValueError`` (use a local backend instead).
    """

    name = "aliyun"

    def __init__(self, model_size: str = "paraformer-v2", cfg=None, **kwargs):
        self.cfg = cfg
        self.model = model_size

    def transcribe(self, audio_path: Path, url: str = "") -> Transcript:
        key = self.cfg.api_keys.get("aliyun", "") if self.cfg else ""
        if not key:
            raise ValueError("aliyun 需 api_keys.aliyun（DashScope API key）")
        import dashscope
        from dashscope.audio.asr import Transcription
        dashscope.api_key = key
        file_urls = [url]
        if not (url and (url.startswith("http://") or url.startswith("https://"))):
            raise ValueError(
                "aliyun 需要公网 HTTPS 音频 URL。当前 CLI 使用 enclosure URL（播客原始音频下载链接），"
                "若播客无公开 enclosure URL 请用本地 backend（faster-whisper/mlx-whisper）"
            )
        # Submit async task
        result = Transcription.async_call(model=self.model, file_urls=file_urls)
        if result.status_code != 200:
            raise RuntimeError(
                f"aliyun transcription request failed: {result.message} "
                f"(code={result.status_code})"
            )
        task_id = result.output.get("task_id") if result.output else None
        if not task_id:
            raise RuntimeError("aliyun transcription: no task_id in response")
        # Wait for completion (blocking)
        resp = Transcription.wait(task_id)
        if resp.status_code != 200:
            raise RuntimeError(
                f"aliyun transcription failed: {resp.message} (code={resp.status_code})"
            )
        text = ""
        segments = []
        results = resp.output.get("results", []) if resp.output else []
        if results:
            transcription_url = results[0].get("transcription_url", "")
            if transcription_url:
                import requests
                import json
                content = requests.get(transcription_url, timeout=30).text
                try:
                    data = json.loads(content)
                    sentences = data.get("transcripts", [{}])[0].get("sentences", [])
                    if sentences:
                        text = "".join(s.get("text", "") for s in sentences)
                        segments = [
                            {
                                "start": s.get("begin_time", 0) / 1000,
                                "end": s.get("end_time", 0) / 1000,
                                "text": s.get("text", ""),
                            }
                            for s in sentences
                        ]
                    else:
                        text = data.get("transcripts", [{}])[0].get("text", content)
                except (json.JSONDecodeError, KeyError, IndexError):
                    text = content
            else:
                text = results[0].get("text", "")
        return Transcript(text=text, segments=segments)
