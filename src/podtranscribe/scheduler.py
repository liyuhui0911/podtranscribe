# src/podtranscribe/scheduler.py
import platform
import plistlib
import shlex
import subprocess
from pathlib import Path

LABEL = "com.podtranscribe.checker"


def _launchd_plist(python: str, cfg_path: str, interval_hours: int) -> bytes:
    """用 plistlib 生成，避免路径中特殊字符破坏 XML。"""
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [python, "-m", "podtranscribe.cli", "check", "--config", cfg_path],
        "StartInterval": interval_hours * 3600,
        "StandardOutPath": "/tmp/podtranscribe-check.log",
        "StandardErrorPath": "/tmp/podtranscribe-check.log",
    })


def _cron_line(python: str, cfg_path: str, interval_hours: int) -> str:
    # cron: minute hour day month weekday；interval_hours 放在小时位（第二列）
    if interval_hours <= 0:
        raise ValueError("interval_hours must be positive")
    if interval_hours == 1:
        hour_field = "*"
    elif interval_hours < 24:
        hour_field = f"*/{interval_hours}"
    else:
        hour_field = "0"  # >=24h 近似每天 0 点
    return (
        f"# podtranscribe-scheduler\n"
        f"0 {hour_field} * * * {shlex.quote(python)} -m podtranscribe.cli check "
        f"--config {shlex.quote(cfg_path)} >> /tmp/podtranscribe-check.log 2>&1"
    )


def _strip_marker_block(lines: list[str]) -> list[str]:
    """Remove the podtranscribe-scheduler marker block (marker + next line)."""
    result: list[str] = []
    skip_next = False
    for line in lines:
        if skip_next:
            skip_next = False
            continue
        if line.strip() == "# podtranscribe-scheduler":
            skip_next = True
            continue
        result.append(line)
    return result


def install(python: str, cfg_path: str, interval_hours: int = 1) -> int:
    system = platform.system()
    if system == "Darwin":
        plist_dir = Path.home() / "Library" / "LaunchAgents"
        plist_dir.mkdir(parents=True, exist_ok=True)
        plist_path = plist_dir / f"{LABEL}.plist"
        plist_path.write_bytes(_launchd_plist(python, cfg_path, interval_hours))
        subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
        r = subprocess.run(["launchctl", "load", str(plist_path)], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"launchctl load failed: {r.stderr.strip()}")
            return 1
        print(f"installed launchd: {plist_path} (every {interval_hours}h)")
        return 0
    if system == "Linux":
        line = _cron_line(python, cfg_path, interval_hours)
        # 读现有 crontab，按 marker block 替换，再写回
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = r.stdout if r.returncode == 0 else ""
        lines = _strip_marker_block(existing.splitlines())
        lines.append(line)
        new_crontab = "\n".join(lines) + "\n"
        r2 = subprocess.run(["crontab", "-"], input=new_crontab, text=True, capture_output=True)
        if r2.returncode != 0:
            print(f"crontab install failed: {r2.stderr.strip()}")
            return 1
        print(f"installed cron (every {interval_hours}h)")
        return 0
    print(f"unsupported platform: {system}")
    return 1


def uninstall() -> int:
    system = platform.system()
    if system == "Darwin":
        plist_path = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        if plist_path.exists():
            subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
            plist_path.unlink()
            print(f"removed {plist_path}")
        return 0
    if system == "Linux":
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = r.stdout if r.returncode == 0 else ""
        lines = _strip_marker_block(existing.splitlines())
        r2 = subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, capture_output=True)
        if r2.returncode != 0:
            print(f"crontab uninstall failed: {r2.stderr.strip()}")
            return 1
        print("removed cron entry")
        return 0
    return 1
