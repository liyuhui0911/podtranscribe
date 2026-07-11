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
    line1 = scheduler._cron_line("/py", "/cfg", 1)
    assert "# podtranscribe-scheduler" in line1
    assert "0 * * * * " in line1
    line2 = scheduler._cron_line("/py", "/cfg", 2)
    assert "0 */2 * * * " in line2
    line24 = scheduler._cron_line("/py", "/cfg", 24)
    assert "0 0 * * * " in line24


def test_cron_line_has_marker():
    """_cron_line output starts with the marker comment."""
    line = scheduler._cron_line("/py", "/cfg", 1)
    assert line.startswith("# podtranscribe-scheduler\n")


def test_strip_marker_block_removes_marker_and_following_line():
    """_strip_marker_block removes marker + its cron entry, keeps other lines."""
    lines = [
        "0 0 * * * /bin/other-job",
        "# podtranscribe-scheduler",
        "0 * * * * /py -m podtranscribe.cli check --config /cfg",
        "30 6 * * * /bin/morning",
    ]
    result = scheduler._strip_marker_block(lines)
    assert result == ["0 0 * * * /bin/other-job", "30 6 * * * /bin/morning"]


def test_strip_marker_block_no_marker_keeps_all():
    lines = ["0 0 * * * /bin/job1", "30 6 * * * /bin/job2"]
    result = scheduler._strip_marker_block(lines)
    assert result == lines


def test_install_cron_replaces_existing_marker_block(tmp_path, monkeypatch):
    """Re-installing cron should replace the old marker block, not duplicate."""
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    existing_crontab = (
        "# podtranscribe-scheduler\n"
        "0 */3 * * * /old/py -m podtranscribe.cli check --config /old/cfg\n"
    )
    written_inputs = []

    def fake_run(cmd, **kw):
        r = MagicMock()
        if cmd == ["crontab", "-l"]:
            r.returncode = 0
            r.stdout = existing_crontab
            r.stderr = ""
        else:  # crontab -
            r.returncode = 0
            r.stderr = ""
            r.stdout = ""
            written_inputs.append(kw.get("input", ""))
        return r

    monkeypatch.setattr(scheduler.subprocess, "run", fake_run)
    rc = scheduler.install("/new/py", str(tmp_path / "config.yaml"), interval_hours=2)
    assert rc == 0
    assert len(written_inputs) == 1
    written = written_inputs[0]
    # Exactly one marker block (no duplication of old entry)
    assert written.count("# podtranscribe-scheduler") == 1
    assert "/old/py" not in written
    assert "/new/py" in written


def test_uninstall_cron_success(tmp_path, monkeypatch):
    """Uninstall cron should remove marker block and return 0."""
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    existing_crontab = (
        "# podtranscribe-scheduler\n"
        "0 * * * * /py -m podtranscribe.cli check --config /cfg\n"
        "0 0 * * * /bin/other\n"
    )

    def fake_run(cmd, **kw):
        r = MagicMock()
        if cmd == ["crontab", "-l"]:
            r.returncode = 0
            r.stdout = existing_crontab
            r.stderr = ""
        else:  # crontab -
            r.returncode = 0
            r.stderr = ""
            r.stdout = ""
            # Verify marker block removed from written crontab
            written = kw.get("input", "")
            assert "# podtranscribe-scheduler" not in written
            assert "/bin/other" in written
        return r

    monkeypatch.setattr(scheduler.subprocess, "run", fake_run)
    rc = scheduler.uninstall()
    assert rc == 0


def test_uninstall_cron_fails(tmp_path, monkeypatch):
    """Uninstall cron should return 1 if crontab - fails."""
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")

    def fake_run(cmd, **kw):
        r = MagicMock()
        if cmd == ["crontab", "-l"]:
            r.returncode = 0
            r.stdout = ""
            r.stderr = ""
        else:  # crontab -
            r.returncode = 1
            r.stderr = "crontab: permission denied"
            r.stdout = ""
        return r

    monkeypatch.setattr(scheduler.subprocess, "run", fake_run)
    rc = scheduler.uninstall()
    assert rc == 1
