# tests/runners/test_custom_command.py
"""Tests for the custom-command runner (Task 2).

subprocess.run is mocked so no real process is spawned.  Tests verify that
``shlex.split`` is used (not ``shell=True``) by default, that ``shell=True``
mode works, and that missing command raises.
"""
import shlex
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from podtranscribe.config import Config
from podtranscribe.runners import RUNNERS, get_runner
from podtranscribe.runners.custom_command import CustomCommandRunner


# ---- registry ----

def test_registry_has_custom_command():
    assert "custom-command" in RUNNERS
    assert RUNNERS["custom-command"] is CustomCommandRunner


def test_get_runner_returns_custom_command():
    cfg = Config()
    cfg.runners_config = {"custom-command": {"command": "cat"}}
    r = get_runner("custom-command", cfg)
    assert isinstance(r, CustomCommandRunner)


# ---- config ----

def test_defaults():
    cfg = Config()
    r = CustomCommandRunner(cfg)
    assert r.command == ""
    assert r.timeout == 300
    assert r.shell is False


def test_reads_runners_config():
    cfg = Config()
    cfg.runners_config = {
        "custom-command": {
            "command": "echo hi",
            "timeout_seconds": 10,
            "shell": True,
        }
    }
    r = CustomCommandRunner(cfg)
    assert r.command == "echo hi"
    assert r.timeout == 10
    assert r.shell is True


# ---- run() ----

def test_run_no_command_raises():
    cfg = Config()
    r = CustomCommandRunner(cfg)
    with pytest.raises(ValueError, match="command"):
        r.run("prompt")


def test_run_default_uses_shlex_split_not_shell(monkeypatch):
    """Default (shell=False): args = shlex.split(command); subprocess.run(args)."""
    cfg = Config()
    cfg.runners_config = {"custom-command": {"command": "cat -n"}}
    r = CustomCommandRunner(cfg)

    captured = {}

    class FakeResult:
        returncode = 0
        stdout = "OUTPUT"
        stderr = ""

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return FakeResult()

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = r.run("the prompt text")
    assert out == "OUTPUT"
    # args should be shlex.split result (a list), not the raw string
    assert captured["args"] == ["cat", "-n"]
    # shell defaults to False (not passed) in the non-shell branch
    assert captured["kwargs"].get("shell", False) is False
    assert captured["kwargs"]["input"] == "the prompt text"


def test_run_shell_true_passes_raw_command(monkeypatch):
    cfg = Config()
    cfg.runners_config = {
        "custom-command": {"command": "cat -n | head", "shell": True}
    }
    r = CustomCommandRunner(cfg)

    captured = {}

    class FakeResult:
        returncode = 0
        stdout = "SHELL_OUT"
        stderr = ""

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return FakeResult()

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = r.run("prompt")
    assert out == "SHELL_OUT"
    # When shell=True, args is the raw command string
    assert captured["args"] == "cat -n | head"
    assert captured["kwargs"]["shell"] is True


def test_run_nonzero_returncode_raises(monkeypatch):
    cfg = Config()
    cfg.runners_config = {"custom-command": {"command": "false"}}
    r = CustomCommandRunner(cfg)

    class FakeResult:
        returncode = 1
        stdout = ""
        stderr = "boom"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeResult())
    with pytest.raises(RuntimeError, match="rc=1"):
        r.run("prompt")
