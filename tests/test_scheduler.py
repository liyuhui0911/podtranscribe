# tests/test_scheduler.py
from unittest.mock import patch, MagicMock
from pathlib import Path
from podtranscribe import scheduler

def _ok_run(**kw):
    r = MagicMock(); r.returncode = 0; r.stderr = ""; r.stdout = ""
    for k, v in kw.items():
        setattr(r, k, v)
    return r

def test_install_launchd(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=_ok_run()))
    monkeypatch.setattr(scheduler.Path, "home", lambda: Path(tmp_path))
    cfg_path = str(tmp_path / "config.yaml")
    rc = scheduler.install("/venv/bin/python", cfg_path, interval_hours=1)
    assert rc == 0
    plist = tmp_path / "Library/LaunchAgents/com.podtranscribe.checker.plist"
    assert plist.exists()
    content = plist.read_text()
    assert "podtranscribe.cli" in content
    assert "check" in content
    assert "3600" in content  # StartInterval

def test_install_cron(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    mock_run = MagicMock(return_value=_ok_run())
    monkeypatch.setattr(scheduler.subprocess, "run", mock_run)
    cfg_path = str(tmp_path / "config.yaml")
    rc = scheduler.install("/venv/bin/python", cfg_path, interval_hours=2)
    assert rc == 0
    assert mock_run.called  # crontab 被调用

def test_install_launchd_load_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Darwin")
    fail = MagicMock(); fail.returncode = 1; fail.stderr = "permission denied"
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=fail))
    monkeypatch.setattr(scheduler.Path, "home", lambda: Path(tmp_path))
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=1)
    assert rc == 1  # load 失败 -> 返回 1

def test_install_cron_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    fail = MagicMock(); fail.returncode = 1; fail.stderr = "crontab: not found"; fail.stdout = ""
    monkeypatch.setattr(scheduler.subprocess, "run", MagicMock(return_value=fail))
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=2)
    assert rc == 1

def test_unsupported_platform(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Windows")
    rc = scheduler.install("/venv/bin/python", str(tmp_path / "c"), interval_hours=1)
    assert rc == 1


def test_cron_line_formats():
    assert scheduler._cron_line("/py", "/cfg", 1).startswith("0 * * * * ")
    assert scheduler._cron_line("/py", "/cfg", 2).startswith("0 */2 * * * ")
    assert scheduler._cron_line("/py", "/cfg", 24).startswith("0 0 * * * ")
