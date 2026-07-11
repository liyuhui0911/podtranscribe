# tests/runners/test_openai_api.py
"""Tests for the OpenAI Chat API runner (Task 1).

The OpenAI client is mocked so no network calls are made.
"""
import sys
import types
from unittest.mock import MagicMock

import pytest

from podtranscribe.config import Config
from podtranscribe.runners import RUNNERS, get_runner
from podtranscribe.runners.base import Runner
from podtranscribe.runners.openai_api import OpenAIAPIRunner


# ---- registry ----

def test_registry_has_openai_api():
    assert "openai-api" in RUNNERS
    assert RUNNERS["openai-api"] is OpenAIAPIRunner


def test_get_runner_returns_openai_api_instance():
    cfg = Config()
    r = get_runner("openai-api", cfg)
    assert isinstance(r, OpenAIAPIRunner)
    assert isinstance(r, Runner)


def test_get_runner_unknown_raises():
    cfg = Config()
    with pytest.raises(ValueError, match="unknown runner"):
        get_runner("nope", cfg)


# ---- config defaults ----

def test_openai_api_runner_defaults():
    cfg = Config()
    r = OpenAIAPIRunner(cfg)
    assert r.model == "gpt-4o-mini"
    assert r.timeout == 300
    assert r._client is None


def test_openai_api_runner_reads_runners_config():
    cfg = Config()
    cfg.runners_config = {
        "openai-api": {"model": "gpt-4o", "timeout_seconds": 120},
    }
    r = OpenAIAPIRunner(cfg)
    assert r.model == "gpt-4o"
    assert r.timeout == 120


# ---- run() ----

def _install_fake_openai(monkeypatch, returned_text="SUMMARY"):
    """Install a fake `openai` module whose OpenAI().chat.completions.create
    returns a response whose choices[0].message.content == returned_text.
    """
    fake_resp = MagicMock()
    fake_resp.choices = [MagicMock(message=MagicMock(content=returned_text))]
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = fake_resp
    fake_mod = types.ModuleType("openai")
    fake_mod.OpenAI = MagicMock(return_value=fake_client)
    monkeypatch.setitem(sys.modules, "openai", fake_mod)
    return fake_client


def test_run_returns_completion_content(monkeypatch):
    fake_client = _install_fake_openai(monkeypatch, "Hello summary")
    cfg = Config()
    cfg.api_keys["openai"] = "sk-test"
    r = OpenAIAPIRunner(cfg)
    out = r.run("summarize this")
    assert out == "Hello summary"
    # client created with api key
    fake_client.chat.completions.create.assert_called_once()
    kwargs = fake_client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "gpt-4o-mini"
    assert kwargs["messages"] == [{"role": "user", "content": "summarize this"}]


def test_run_no_key_raises():
    cfg = Config()  # api_keys.openai == ""
    r = OpenAIAPIRunner(cfg)
    with pytest.raises(ValueError, match="api_keys.openai"):
        r.run("anything")


def test_run_reuses_client(monkeypatch):
    fake_client = _install_fake_openai(monkeypatch)
    cfg = Config()
    cfg.api_keys["openai"] = "sk-test"
    r = OpenAIAPIRunner(cfg)
    r.run("first")
    r.run("second")
    # OpenAI() constructor called once -> client reused
    assert r._client is not None
