# src/podtranscribe/utils.py
import json
from pathlib import Path


def episode_meta_path(episode_dir) -> Path:
    return Path(episode_dir) / "episode.json"


def write_episode_meta(episode_dir, meta: dict) -> None:
    p = episode_meta_path(episode_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def read_episode_meta(episode_dir) -> dict:
    p = episode_meta_path(episode_dir)
    if not p.exists():
        raise FileNotFoundError(f"No episode.json at {p}; run download first.")
    return json.loads(p.read_text(encoding="utf-8"))
