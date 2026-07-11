# tests/integration/test_subscribe_check.py
import os
import pytest
from podtranscribe import cli

REAL_FEED = "https://feeds.npr.org/500005/podcast.xml"


@pytest.mark.skipif(not os.environ.get("RUN_INTEGRATION"), reason="set RUN_INTEGRATION=1 to run")
def test_subscribe_then_check_does_not_crash(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: faster-whisper\nwhisper_model_size: small\nrunner: interactive-agent\n", encoding="utf-8")
    rc = cli.run(["subscribe", "add", REAL_FEED, "--interval", "1d", "--config", str(cfg)])
    assert rc == 0
    # check 不会处理新单集（基线已设为最新），仅验证 subscribe+check 不崩
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
