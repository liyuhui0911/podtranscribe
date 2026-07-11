# src/podtranscribe/transcribers/aliyun_paraformer.py
from pathlib import Path
from .base import Transcript, Transcriber


class AliyunTranscriber(Transcriber):
    """Transcriber backed by Aliyun Paraformer via the `dashscope` SDK.

    This is a **stub**: the interface is defined but the full API call is
    deferred to Plan 4.  Without an API key it raises ``NotImplementedError``
    with a clear message pointing to the config.
    """

    name = "aliyun"

    def __init__(self, model_size: str = "small", cfg=None, **kwargs):
        self.model_size = model_size
        self.cfg = cfg

    def transcribe(self, audio_path: Path) -> Transcript:
        if not self.cfg or not self.cfg.api_keys.get("aliyun"):
            raise NotImplementedError(
                "aliyun backend 需配置 api_keys.aliyun"
            )
        try:
            import dashscope  # noqa: F401
        except ImportError:
            raise NotImplementedError(
                "aliyun backend 需安装 dashscope 包"
            )
        # Full API call not implemented yet (Plan 4).
        raise NotImplementedError(
            "aliyun backend 完整 API 调用在 Plan 4 实现"
        )
