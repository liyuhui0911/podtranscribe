# tests/test_installer.py
"""Tests for the guided installer (local only).

All subprocess/pip calls are mocked.  Tests verify that the local
backend installs the correct extras based on platform.
"""
import platform
from pathlib import Path

import pytest
from podtranscribe import installer
from podtranscribe.config import Config


# ---------- helpers ----------

def _mock_installer_internals(monkeypatch, tmp_path):
    """Mock venv creation, pip install, and smoke test.

    Returns a list that records (venv_python, extras) for each pip call
    and a list recording smoke-test backend names.
    """
    pip_calls = []
    smoke_calls = []

    venv_path = tmp_path / "venv"
    fake_python = venv_path / "bin" / "python"

    monkeypatch.setattr(installer, "_create_venv", lambda vp: fake_python)
    monkeypatch.setattr(
        installer,
        "_pip_install",
        lambda vp, extras: pip_calls.append((vp, extras)),
    )
    monkeypatch.setattr(
        installer,
        "_smoke_test",
        lambda backend, vp: smoke_calls.append(backend) or True,
    )
    return pip_calls, smoke_calls, fake_python


# ---------- local choice ----------

def test_install_local_macos_installs_mlx(tmp_path, monkeypatch):
    cfg = Config(cache_dir=tmp_path)
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    pip_calls, smoke_calls, _ = _mock_installer_internals(monkeypatch, tmp_path)

    rc = installer.install(cfg, choice="local")
    assert rc == 0
    assert any("mlx" in extras for _, extras in pip_calls)
    assert "mlx" in smoke_calls


def test_install_local_linux_installs_faster(tmp_path, monkeypatch):
    cfg = Config(cache_dir=tmp_path)
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    pip_calls, smoke_calls, _ = _mock_installer_internals(monkeypatch, tmp_path)

    rc = installer.install(cfg, choice="local")
    assert rc == 0
    assert any("faster" in extras for _, extras in pip_calls)
    assert "faster" in smoke_calls


# ---------- smoke test failure ----------

def test_install_smoke_test_failure_returns_1(tmp_path, monkeypatch):
    cfg = Config(cache_dir=tmp_path)
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(installer, "_create_venv", lambda vp: tmp_path / "venv" / "bin" / "python")
    monkeypatch.setattr(installer, "_pip_install", lambda vp, extras: None)
    monkeypatch.setattr(installer, "_smoke_test", lambda backend, vp: False)

    rc = installer.install(cfg, choice="local")
    assert rc == 1


# ---------- venv path uses cfg.cache_dir ----------

def test_install_uses_cfg_cache_dir_for_venv(tmp_path, monkeypatch):
    cfg = Config(cache_dir=tmp_path / "custom_cache")
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    venv_paths_seen = []
    monkeypatch.setattr(
        installer,
        "_create_venv",
        lambda vp: venv_paths_seen.append(vp) or vp / "bin" / "python",
    )
    monkeypatch.setattr(installer, "_pip_install", lambda vp, extras: None)
    monkeypatch.setattr(installer, "_smoke_test", lambda backend, vp: True)

    rc = installer.install(cfg, choice="local")
    assert rc == 0
    assert venv_paths_seen[0] == tmp_path / "custom_cache" / "venv"
