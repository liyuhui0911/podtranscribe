# tests/test_utils.py
import json
import pytest
from podtranscribe import utils

def test_write_then_read_roundtrip(tmp_path):
    utils.write_episode_meta(tmp_path, {"manifest_key": "rss:f:g", "audio": "audio.mp3"})
    m = utils.read_episode_meta(tmp_path)
    assert m["manifest_key"] == "rss:f:g"
    assert m["audio"] == "audio.mp3"

def test_read_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        utils.read_episode_meta(tmp_path)
