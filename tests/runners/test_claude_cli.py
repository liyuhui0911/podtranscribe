# tests/runners/test_claude_cli.py
"""Tests for the claude-cli runner (Task 3).

subprocess.run is mocked so no real claude process is spawned.
"""
import subprocess
from unittest.mock import MagicMock

import pytest

from podtranscribe.config import Config
from podtranscribe.runners import RUNNERS, get_runner
from podtranscribe.runners.claude_cli import ClaudeCLIRunner


# ---- registry ----

def test_registry_has_claude_cli():
    assert "claude-cli" in RUNNERS
    assert RUNNERS["claude-cli"] is ClaudeCLIRunner


def test_get_runner_returns_claude_cli():
    cfg = Config()
    r = get_runner("claude-cli", cfg)
    assert isinstance(r, ClaudeCLIRunner)


# ---- config ----

def test_defaults():
    cfg = Config()
    r = ClaudeCLIRunner(cfg)
    assert r.command == "claude"
    assert r.timeout == 300


def test_reads_runners_config():
    cfg = Config()
    cfg.runners_config = {
        "claude-cli": {"command": "/usr/local/bin/claude", "timeout_seconds": 60}
    }
    r = ClaudeCLIRunner(cfg)
    assert r.command == "/usr/local/bin/claude"
    assert r.timeout == 60


# ---- run() ----

class _FakeResult:
    def __init__(self, returncode=0, stdout="OK", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_run_invokes_claude_with_p_flag(monkeypatch):
    cfg = Config()
    r = ClaudeCLIRunner(cfg)
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return _FakeResult(stdout="SUMMARY TEXT")

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = r.run("summarize this episode")
    assert out == "SUMMARY TEXT"
    # args should be [command, "-p", prompt]
    assert captured["args"] == ["claude", "-p", "summarize this episode"]
    assert captured["kwargs"]["capture_output"] is True
    assert captured["kwargs"]["text"] is True


def test_run_uses_custom_command(monkeypatch):
    cfg = Config()
    cfg.runners_config = {"claude-cli": {"command": "/opt/claude"}}
    r = ClaudeCLIRunner(cfg)
    captured = {}
    monkeypatch.setattr(
        subprocess, "run",
        lambda args, **kw: captured.__setitem__("args", args) or _FakeResult(),
    )
    r.run("hi")
    assert captured["args"][0] == "/opt/claude"


def test_run_nonzero_returncode_raises(monkeypatch):
    cfg = Config()
    r = ClaudeCLIRunner(cfg)
    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: _FakeResult(returncode=2, stderr="error msg"),
    )
    with pytest.raises(RuntimeError, match="claude-cli failed"):
        r.run("prompt")
