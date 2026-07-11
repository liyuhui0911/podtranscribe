# src/podtranscribe/transcribers/openai_api.py
from pathlib import Path
from .base import Transcript, Transcriber


class OpenAITranscriber(Transcriber):
    """Transcriber backed by the OpenAI Audio API (whisper-1).

    This is a **stub**: the interface is defined but the full API call is
    deferred to Plan 4.  Without an API key it raises ``NotImplementedError``
    with a clear message pointing to the config.
    """

    name = "openai-api"

    def __init__(self, model_size: str = "small", cfg=None, **kwargs):
        self.model_size = model_size
        self.cfg = cfg

    def transcribe(self, audio_path: Path) -> Transcript:
        if not self.cfg or not self.cfg.api_keys.get("openai"):
            raise NotImplementedError(
                "openai-api backend 需配置 api_keys.openai"
            )
        try:
            import openai  # noqa: F401
        except ImportError:
            raise NotImplementedError(
                "openai-api backend 需安装 openai 包"
                "（pip install 'podtranscribe[api]'）"
            )
        # Full API call not implemented yet (Plan 4).
        raise NotImplementedError(
            "openai-api backend 完整 API 调用在 Plan 4 实现"
        )
