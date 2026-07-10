# tests/integration/test_rss_real.py
import os
import pytest
from podtranscribe.sources.rss import RSSSource

# 用于集成测试的稳定公开播客 RSS。
REAL_FEED = "https://feeds.npr.org/500005/podcast.xml"


@pytest.mark.skipif(not os.environ.get("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1 to run")
def test_real_rss_lists_episodes():
    src = RSSSource(REAL_FEED)
    eps = src.list_episodes()
    assert len(eps) > 0
    assert all(e.enclosure_url.startswith("http") for e in eps)
