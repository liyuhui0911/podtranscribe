# src/podtranscribe/transcribers/aliyun_paraformer.py
import requests
from pathlib import Path
from .base import Transcript, Transcriber


class AliyunTranscriber(Transcriber):
    """Transcriber backed by Aliyun Paraformer via the ``dashscope`` SDK.

    Uses ``dashscope.audio.asr.Transcription.call`` (synchronous wrapper).
    The dashscope Transcription API requires **public HTTPS URLs** for
    ``file_urls``; local file paths are not supported.  If a local path is
    passed, a clear ``ValueError`` is raised directing the user to upload
    the file first (full upload flow is deferred to future work).
    """

    name = "aliyun"

    def __init__(self, model_size: str = "paraformer-v2", cfg=None, **kwargs):
        self.model_size = model_size
        self.cfg = cfg

    def transcribe(self, audio_path: Path) -> Transcript:
        key = self.cfg.api_keys.get("aliyun", "") if self.cfg else ""
        if not key:
            raise ValueError("aliyun 需 api_keys.aliyun")

        path_str = str(audio_path)
        if not (path_str.startswith("http://") or path_str.startswith("https://")):
            raise ValueError(
                "aliyun dashscope Transcription 需要公开 HTTPS URL（不支持本地文件路径）。"
                "请先将音频上传到可公开访问的 URL（如 OSS），完整的本地文件上传流程将在后续版本实现。"
            )

        import dashscope
        from dashscope.audio import asr
        dashscope.api_key = key

        resp = asr.Transcription.call(
            model="paraformer-v2",
            file_urls=[path_str],
        )
        if resp.status_code != 200:
            raise RuntimeError(f"aliyun transcription failed: {resp.message}")

        result = resp.output.get("results", [{}])[0]
        transcription_url = result.get("transcription_url", "")
        if not transcription_url:
            raise RuntimeError("aliyun transcription: no transcription_url in response")
        # Fetch the actual transcript text from the result URL
        text = requests.get(transcription_url, timeout=60).text
        return Transcript(text=text, segments=[])
