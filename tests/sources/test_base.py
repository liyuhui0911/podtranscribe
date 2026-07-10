# tests/sources/test_base.py
import pytest
from podtranscribe.sources.base import Episode, SourceAdapter

def test_episode_is_dataclass():
    ep = Episode(guid="g", title="t", enclosure_url="http://x/a.mp3",
                 published_at="2026-01-01", podcast_id="pid", podcast_title="pt")
    assert ep.guid == "g"

def test_source_adapter_cannot_instantiate_directly():
    with pytest.raises(TypeError):
        SourceAdapter()
