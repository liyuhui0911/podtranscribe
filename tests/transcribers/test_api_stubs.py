# tests/transcribers/test_api_stubs.py
"""Tests for OpenAI and Aliyun API backend stubs.

These backends are stubs: they raise NotImplementedError with clear messages
when key is missing or package is not installed. Full API calls are Plan 4.
"""
import pytest
from pathlib import Path
from podtranscribe.transcribers.openai_api import OpenAITranscriber
from podtranscribe.transcribers.aliyun_paraformer import AliyunTranscriber
from podtranscribe.config import Config


# ---- OpenAI stub ----

def test_openai_name():
    assert OpenAITranscriber.name == "openai-api"


def test_openai_no_key_raises_not_implemented():
    cfg = Config()  # api_keys.openai defaults to ""
    t = OpenAITranscriber(model_size="small", cfg=cfg)
    with pytest.raises(NotImplementedError, match="api_keys.openai"):
        t.transcribe(Path("dummy.wav"))


def test_openai_key_but_no_package_raises():
    import sys
    cfg = Config()
    cfg.api_keys["openai"] = "sk-test-key"
    t = OpenAITranscriber(model_size="small", cfg=cfg)
    # Ensure openai not in sys.modules
    sys.modules.pop("openai", None)
    with pytest.raises((ImportError, NotImplementedError), match="openai"):
        t.transcribe(Path("dummy.wav"))


def test_openai_key_and_package_still_stub():
    """Even with key + package installed, full API call not implemented yet."""
    import sys
    import types
    from unittest.mock import MagicMock
    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = MagicMock()
    sys.modules["openai"] = fake_mod
    try:
        cfg = Config()
        cfg.api_keys["openai"] = "sk-test-key"
        t = OpenAITranscriber(model_size="small", cfg=cfg)
        with pytest.raises(NotImplementedError, match="Plan 4"):
            t.transcribe(Path("dummy.wav"))
    finally:
        sys.modules.pop("openai", None)


# ---- Aliyun stub ----

def test_aliyun_name():
    assert AliyunTranscriber.name == "aliyun"


def test_aliyun_no_key_raises_not_implemented():
    cfg = Config()  # api_keys.aliyun defaults to ""
    t = AliyunTranscriber(model_size="small", cfg=cfg)
    with pytest.raises(NotImplementedError, match="api_keys.aliyun"):
        t.transcribe(Path("dummy.wav"))


def test_aliyun_key_but_no_package_raises():
    import sys
    cfg = Config()
    cfg.api_keys["aliyun"] = "test-key"
    t = AliyunTranscriber(model_size="small", cfg=cfg)
    sys.modules.pop("dashscope", None)
    with pytest.raises((ImportError, NotImplementedError), match="dashscope"):
        t.transcribe(Path("dummy.wav"))
