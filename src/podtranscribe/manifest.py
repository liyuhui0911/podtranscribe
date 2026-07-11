# src/podtranscribe/manifest.py
import json
import os
import time
import fcntl
from pathlib import Path
from contextlib import contextmanager

SCHEMA_VERSION = 1


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def episode_key(platform: str, podcast_id: str, guid: str) -> str:
    return f"{platform}:{podcast_id}:{guid}"


def load(manifest_path) -> dict:
    manifest_path = Path(manifest_path)
    if not manifest_path.exists():
        return {"schema_version": SCHEMA_VERSION, "episodes": {}}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data.setdefault("schema_version", SCHEMA_VERSION)
    data.setdefault("episodes", {})
    return data


def save(manifest_path, data: dict) -> None:
    manifest_path = Path(manifest_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = manifest_path.with_name(manifest_path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, manifest_path)  # POSIX 上原子


@contextmanager
def file_lock(lock_path):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "w")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()


def upsert_episode(manifest_path, key: str, episode_meta: dict) -> None:
    lock = Path(manifest_path).with_name("manifest.lock")
    with file_lock(lock):
        data = load(manifest_path)
        ep = data["episodes"].setdefault(key, {})
        ep.update(episode_meta)
        ep.setdefault("stages", {})
        save(manifest_path, data)


def set_stage(manifest_path, key: str, stage: str, status: str, error: str | None = None) -> None:
    lock = Path(manifest_path).with_name("manifest.lock")
    with file_lock(lock):
        data = load(manifest_path)
        ep = data["episodes"].setdefault(key, {"stages": {}})
        stages = ep.setdefault("stages", {})
        prev = stages.get(stage, {}) or {}
        retries = prev.get("retries", 0)
        if status == "failed":
            retries = prev.get("retries", 0) + 1
        started_at = prev.get("started_at") or _now_iso()
        finished_at = _now_iso() if status in ("succeeded", "failed") else None
        stages[stage] = {
            "status": status,
            "error": error,
            "started_at": started_at,
            "finished_at": finished_at,
            "retries": retries,
        }
        save(manifest_path, data)


def get_episode(manifest_path, key: str):
    data = load(manifest_path)
    return data["episodes"].get(key)
