# src/podtranscribe/manifest.py
import json
import os
import fcntl
from pathlib import Path
from contextlib import contextmanager

SCHEMA_VERSION = 1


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
