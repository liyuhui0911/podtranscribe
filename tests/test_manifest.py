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

from podtranscribe.manifest import upsert_episode, set_stage, get_episode

def test_upsert_episode_adds_episode_and_stages(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1", "guid": "g1"})
    ep = get_episode(path, "rss:feed:g1")
    assert ep["title"] == "EP1"
    assert ep["stages"] == {}

def test_set_stage_records_status(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "download", "succeeded")
    ep = get_episode(path, "rss:feed:g1")
    assert ep["stages"]["download"]["status"] == "succeeded"

def test_set_stage_records_error(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "failed", error="boom")
    ep = get_episode(path, "rss:feed:g1")
    assert ep["stages"]["summary"]["status"] == "failed"
    assert ep["stages"]["summary"]["error"] == "boom"

def test_get_episode_missing_returns_none(tmp_path):
    assert get_episode(tmp_path / "manifest.json", "nope") is None

def test_set_stage_acquires_lock_file(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "download", "succeeded")
    assert (tmp_path / "manifest.lock").exists()


def test_set_stage_records_timestamps(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "download", "succeeded")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["download"]
    assert st["status"] == "succeeded"
    assert st["started_at"] is not None
    assert st["finished_at"] is not None
    assert st["retries"] == 0

def test_set_stage_increments_retries_on_failed(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "failed", error="e1")
    set_stage(path, "rss:feed:g1", "summary", "failed", error="e2")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["summary"]
    assert st["retries"] == 2
    assert st["error"] == "e2"
    assert st["finished_at"] is not None

def test_set_stage_pending_has_no_finished_at(tmp_path):
    path = tmp_path / "manifest.json"
    upsert_episode(path, "rss:feed:g1", {"title": "EP1"})
    set_stage(path, "rss:feed:g1", "summary", "pending")
    ep = get_episode(path, "rss:feed:g1")
    st = ep["stages"]["summary"]
    assert st["finished_at"] is None
    assert st["started_at"] is not None
