# tests/test_summary.py
from pathlib import Path
from podtranscribe.summary import load_meta, classify, prepare_summary
from podtranscribe.transcribers.base import Transcript

def test_load_meta_has_three_categories():
    meta = load_meta()
    slugs = [c["slug"] for c in meta["categories"]]
    assert "investment-finance" in slugs
    assert "novel" in slugs
    assert "general" in slugs

def test_classify_by_keyword():
    meta = load_meta()
    assert classify("今天聊聊投资基金和复利收益", meta) == "investment-finance"
    assert classify("这小说的主角在故事里成长", meta) == "novel"

def test_classify_no_match_returns_general():
    meta = load_meta()
    assert classify("今天天气真好出去散步", meta) == "general"

def test_prepare_summary_writes_request(tmp_path):
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t)
    assert category == "investment-finance"
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "投资" in content
    assert "聊投资基金和复利" in content

# 追加到 tests/test_summary.py
from podtranscribe.summary import summarize, SummarizeResult
from pathlib import Path

def _make_request(tmp_path):
    (tmp_path / "summary_request.md").write_text("prompt", encoding="utf-8")

def test_summarize_interactive_agent_leaves_pending(tmp_path):
    _make_request(tmp_path)
    result = summarize(tmp_path, runner_name="interactive-agent")
    assert result.status == "pending"
    assert not (tmp_path / "summary.md").exists()

def test_summarize_no_runner_leaves_pending(tmp_path):
    _make_request(tmp_path)
    result = summarize(tmp_path, runner_name=None)
    assert result.status == "pending"

def test_summarize_missing_request_raises(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        summarize(tmp_path, runner_name="interactive-agent")

def test_summarize_unknown_runner_not_implemented(tmp_path):
    import pytest
    _make_request(tmp_path)
    with pytest.raises(NotImplementedError):
        summarize(tmp_path, runner_name="claude-cli")


def test_prepare_summary_includes_episode_metadata(tmp_path):
    from podtranscribe import utils
    utils.write_episode_meta(tmp_path, {
        "manifest_key": "rss:f:g",
        "podcast": {"platform": "rss", "title": "大方谈钱"},
        "episode": {"guid": "g", "title": "第1期", "enclosure_url": "http://x", "published_at": "Mon, 01 Jan 2026 00:00:00 GMT"},
        "audio": "audio.mp3",
    })
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t)
    content = out.read_text(encoding="utf-8")
    assert "大方谈钱" in content  # 播客名
    assert "第1期" in content  # 单集标题
