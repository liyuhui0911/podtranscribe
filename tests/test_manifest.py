# tests/test_manifest.py
import json
from podtranscribe import manifest

def test_episode_key_format():
    assert manifest.episode_key("rss", "feed-url", "guid-1") == "rss:feed-url:guid-1"

def test_load_missing_returns_empty_manifest(tmp_path):
    m = manifest.load(tmp_path / "manifest.json")
    assert m == {"schema_version": 1, "episodes": {}}

def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "manifest.json"
    manifest.save(path, {"schema_version": 1, "episodes": {"k": {"title": "x"}}})
    m = manifest.load(path)
    assert m["episodes"]["k"]["title"] == "x"

def test_save_is_atomic_no_tmp_left(tmp_path):
    path = tmp_path / "manifest.json"
    manifest.save(path, {"schema_version": 1, "episodes": {}})
    assert not (tmp_path / "manifest.json.tmp").exists()

def test_file_lock_creates_lock_file_and_releases(tmp_path):
    lock = tmp_path / "manifest.lock"
    with manifest.file_lock(lock):
        assert lock.exists()
    # 退出后锁文件仍在磁盘上；fd 已关闭、锁已释放
    assert lock.exists()
