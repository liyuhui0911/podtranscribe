# src/podtranscribe/config.py
from dataclasses import dataclass, field
from pathlib import Path
import yaml


@dataclass
class Config:
    data_dir: Path = Path("~/Podcasts").expanduser()
    cache_dir: Path = Path("~/.cache/podtranscribe").expanduser()
    model_cache_dir: Path = Path("~/.cache/podtranscribe/models").expanduser()
    default_backend: str = "faster-whisper"
    whisper_model_size: str = "small"
    transcriber_model: str = ""  # 空=用 backend 默认，如 paraformer-v2；非空覆盖 whisper_model_size
    runner: str = "interactive-agent"
    delete_audio_after: bool = False
    notify: bool = True
    api_keys: dict = field(default_factory=lambda: {"openai": "", "aliyun": ""})
    runners_config: dict = field(default_factory=dict)


def load_config(path) -> Config:
    path = Path(path)
    cfg = Config()
    if not path.exists():
        return cfg
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if raw.get("data_dir"):
        cfg.data_dir = Path(raw["data_dir"]).expanduser()
    if raw.get("cache_dir"):
        cfg.cache_dir = Path(raw["cache_dir"]).expanduser()
    if raw.get("model_cache_dir"):
        cfg.model_cache_dir = Path(raw["model_cache_dir"]).expanduser()
    cfg.default_backend = raw.get("default_backend", cfg.default_backend)
    cfg.whisper_model_size = raw.get("whisper_model_size", cfg.whisper_model_size)
    cfg.transcriber_model = raw.get("transcriber_model", cfg.transcriber_model)
    cfg.runner = raw.get("runner", cfg.runner)
    cfg.delete_audio_after = bool(raw.get("delete_audio_after", False))
    cfg.notify = bool(raw.get("notify", True))
    if raw.get("api_keys"):
        cfg.api_keys.update(raw["api_keys"])
    if raw.get("runners"):
        cfg.runners_config.update(raw["runners"])
    return cfg
