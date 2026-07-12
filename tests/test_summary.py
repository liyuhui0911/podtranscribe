# tests/test_summary.py
from pathlib import Path
from unittest.mock import patch
from podtranscribe.summary import load_meta, classify, prepare_summary, chunk_transcript
from podtranscribe.transcribers.base import Transcript

def test_load_meta_has_three_categories():
    meta = load_meta()
    slugs = [c["slug"] for c in meta["categories"]]
    assert "investment-finance" in slugs
    assert "novel" in slugs
    assert "general" in slugs


def test_load_meta_has_eleven_categories():
    """Plan 4: 10 categories + general = 11 total."""
    meta = load_meta()
    slugs = [c["slug"] for c in meta["categories"]]
    assert len(slugs) == 11
    expected = {
        "investment-finance", "novel", "general",
        "business-management", "philosophy", "psychology-growth",
        "history-biography", "social-science", "science-tech",
        "education-learning", "health-lifestyle",
    }
    assert set(slugs) == expected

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


def test_summarize_unknown_runner_raises_value_error(tmp_path):
    """Unknown runner now raises ValueError (not NotImplementedError) via get_runner."""
    import pytest
    _make_request(tmp_path)
    from podtranscribe.config import Config
    with pytest.raises(ValueError, match="unknown runner"):
        summarize(tmp_path, runner_name="nope", cfg=Config())


def test_summarize_single_file_with_mock_runner(tmp_path):
    """Single-file request + mock runner -> writes summary.md."""
    from unittest.mock import MagicMock
    from podtranscribe.config import Config
    _make_request(tmp_path)
    cfg = Config()
    # mock get_runner to return a runner whose run() returns a fixed string
    fake_runner = MagicMock()
    fake_runner.run.return_value = "GENERATED SUMMARY"
    with patch("podtranscribe.runners.get_runner", return_value=fake_runner):
        result = summarize(tmp_path, runner_name="openai-api", cfg=cfg)
    assert result.status == "succeeded"
    summary_md = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert summary_md == "GENERATED SUMMARY"
    # runner.run was called with the request content
    fake_runner.run.assert_called_once_with("prompt")


def test_summarize_chunked_with_mock_runner(tmp_path):
    """Chunked request + mock runner -> chunk_N.summary.md + summary.md."""
    from unittest.mock import MagicMock, call
    from podtranscribe.config import Config
    req_dir = tmp_path / "summary_request"
    req_dir.mkdir()
    (req_dir / "00_aggregate_prompt.md").write_text("AGG PROMPT", encoding="utf-8")
    (req_dir / "chunk_01.md").write_text("chunk1 content", encoding="utf-8")
    (req_dir / "chunk_02.md").write_text("chunk2 content", encoding="utf-8")

    cfg = Config()
    fake_runner = MagicMock()
    # map: 2 calls (chunk1, chunk2); reduce: 1 call (aggregate)
    fake_runner.run.side_effect = ["sum1", "sum2", "FINAL SUMMARY"]
    with patch("podtranscribe.runners.get_runner", return_value=fake_runner):
        result = summarize(tmp_path, runner_name="openai-api", cfg=cfg)
    assert result.status == "succeeded"
    # chunk summaries written
    assert (req_dir / "chunk_01.summary.md").read_text(encoding="utf-8") == "sum1"
    assert (req_dir / "chunk_02.summary.md").read_text(encoding="utf-8") == "sum2"
    # final summary written
    assert (tmp_path / "summary.md").read_text(encoding="utf-8") == "FINAL SUMMARY"
    # 3 calls: 2 chunks + 1 reduce
    assert fake_runner.run.call_count == 3
    # reduce call should contain aggregate prompt + chunk summaries
    reduce_arg = fake_runner.run.call_args_list[2].args[0]
    assert "AGG PROMPT" in reduce_arg
    assert "sum1" in reduce_arg
    assert "sum2" in reduce_arg


def test_summarize_chunked_skips_existing_summary(tmp_path):
    """Resumable: existing chunk_N.summary.md is skipped."""
    from unittest.mock import MagicMock
    from podtranscribe.config import Config
    req_dir = tmp_path / "summary_request"
    req_dir.mkdir()
    (req_dir / "00_aggregate_prompt.md").write_text("AGG", encoding="utf-8")
    (req_dir / "chunk_01.md").write_text("chunk1", encoding="utf-8")
    (req_dir / "chunk_02.md").write_text("chunk2", encoding="utf-8")
    # chunk_01 already summarized
    (req_dir / "chunk_01.summary.md").write_text("existing sum1", encoding="utf-8")

    cfg = Config()
    fake_runner = MagicMock()
    fake_runner.run.side_effect = ["sum2", "FINAL"]  # only chunk_02 + reduce
    with patch("podtranscribe.runners.get_runner", return_value=fake_runner):
        result = summarize(tmp_path, runner_name="openai-api", cfg=cfg)
    assert result.status == "succeeded"
    # only 2 calls: 1 chunk (chunk_02) + 1 reduce (chunk_01 skipped)
    assert fake_runner.run.call_count == 2
    # existing summary preserved
    assert (req_dir / "chunk_01.summary.md").read_text(encoding="utf-8") == "existing sum1"
    assert (req_dir / "chunk_02.summary.md").read_text(encoding="utf-8") == "sum2"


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


def test_prepare_summary_includes_shownotes(tmp_path):
    """prepare_summary injects shownotes as auxiliary context, not source text."""
    from podtranscribe import utils
    utils.write_episode_meta(tmp_path, {
        "manifest_key": "rss:f:g",
        "podcast": {"platform": "rss", "title": "大方谈钱"},
        "episode": {"guid": "g", "title": "第1期", "enclosure_url": "http://x", "published_at": "Mon, 01 Jan 2026 00:00:00 GMT"},
        "audio": "audio.mp3",
        "shownotes": "<p>本期聊复利和资产配置。</p><p>嘉宾分享了投资经验。</p>",
    })
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t)
    content = out.read_text(encoding="utf-8")
    assert "【节目 Shownotes（辅助参考，不可照抄）】" in content
    assert "总结必须以逐字稿为主" in content
    assert "交叉验证总结是否偏离原表达" in content
    assert "本期聊复利和资产配置。" in content
    assert "嘉宾分享了投资经验。" in content
    # HTML tags should be stripped
    assert "<p>" not in content


def test_prepare_summary_no_shownotes_still_works(tmp_path):
    """No shownotes in episode.json -> no Shownotes block, no error."""
    from podtranscribe import utils
    utils.write_episode_meta(tmp_path, {
        "manifest_key": "rss:f:g",
        "podcast": {"platform": "rss", "title": "大方谈钱"},
        "episode": {"guid": "g", "title": "第1期", "enclosure_url": "http://x"},
        "audio": "audio.mp3",
    })
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t)
    content = out.read_text(encoding="utf-8")
    assert "【节目 Shownotes（辅助参考，不可照抄）】" not in content


# ---- Part A: chunk_transcript ----

def test_chunk_short_transcript_returns_single_chunk():
    text = "这是一段很短的逐字稿。"
    chunks = chunk_transcript(text, max_chars=12000)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_long_transcript_splits_into_multiple():
    # Build a transcript longer than max_chars
    para = "这是第一段话，聊投资和基金。" * 50  # ~500 chars
    text = "\n\n".join([para] * 40)  # ~20000 chars
    chunks = chunk_transcript(text, max_chars=5000)
    assert len(chunks) > 1
    for c in chunks:
        assert len(c) <= 5000


def test_chunk_respects_paragraph_boundaries():
    p1 = "段落一" * 100
    p2 = "段落二" * 100
    text = p1 + "\n\n" + p2
    chunks = chunk_transcript(text, max_chars=300)
    # each paragraph is 300 chars, so they go into separate chunks
    assert len(chunks) == 2
    assert "段落一" in chunks[0]
    assert "段落二" in chunks[1]


def test_chunk_splits_long_paragraph_at_sentence_boundary():
    # A single paragraph with many sentences, exceeding max_chars
    sentences = ["这是第{}句话。".format(i) for i in range(200)]
    text = "".join(sentences)  # ~2000 chars, single paragraph
    chunks = chunk_transcript(text, max_chars=500)
    assert len(chunks) > 1
    for c in chunks:
        assert len(c) <= 500


def test_chunk_hard_splits_oversize_sentence():
    # A single very long sentence with no punctuation
    text = "字" * 3000
    chunks = chunk_transcript(text, max_chars=1000)
    assert len(chunks) == 3
    for c in chunks:
        assert len(c) <= 1000


# ---- Part A: prepare_summary chunked output ----

def test_prepare_summary_long_transcript_writes_directory(tmp_path):
    """Long transcript -> summary_request/ directory with chunks."""
    long_text = "聊投资基金和复利收益。" * 2000  # ~20000 chars
    t = Transcript(text=long_text, segments=[])
    out, category = prepare_summary(tmp_path, t, max_chars=5000)
    assert category == "investment-finance"
    # out should be the directory path
    assert out.is_dir()
    assert out.name == "summary_request"
    # aggregate prompt present
    assert (out / "00_aggregate_prompt.md").exists()
    # chunk files present
    chunk_files = sorted(out.glob("chunk_*.md"))
    assert len(chunk_files) > 1
    # no single-file summary_request.md when directory is used
    assert not (tmp_path / "summary_request.md").exists()


def test_prepare_summary_long_transcript_chunks_have_template(tmp_path):
    """Each chunk file should contain template instructions + transcript chunk."""
    long_text = "聊投资基金和复利收益。" * 2000
    t = Transcript(text=long_text, segments=[])
    out, _ = prepare_summary(tmp_path, t, max_chars=5000)
    chunk_files = sorted(out.glob("chunk_*.md"))
    first = chunk_files[0].read_text(encoding="utf-8")
    # template content (investment-finance template has 投资)
    assert "投资" in first
    # the chunk is part of the transcript
    assert "聊投资基金" in first


def test_prepare_summary_long_transcript_aggregate_has_map_reduce_instructions(tmp_path):
    long_text = "聊投资基金和复利收益。" * 2000
    t = Transcript(text=long_text, segments=[])
    out, _ = prepare_summary(tmp_path, t, max_chars=5000)
    agg = (out / "00_aggregate_prompt.md").read_text(encoding="utf-8")
    assert "汇总" in agg or "map-reduce" in agg.lower() or "逐块总结" in agg


def test_prepare_summary_short_transcript_still_single_file(tmp_path):
    """Regression: short transcript still writes single summary_request.md."""
    t = Transcript(text="聊投资基金和复利", segments=[])
    out, category = prepare_summary(tmp_path, t, max_chars=12000)
    assert out.is_file()
    assert out.name == "summary_request.md"
    assert not (tmp_path / "summary_request").is_dir()


# ---- Part A: summarize directory case ----

from podtranscribe.summary import summarize

def test_summarize_directory_returns_pending_with_mapreduce_hint(tmp_path):
    """When summary_request/ directory exists, summarize returns pending with map-reduce hint."""
    req_dir = tmp_path / "summary_request"
    req_dir.mkdir()
    (req_dir / "00_aggregate_prompt.md").write_text("aggregate prompt", encoding="utf-8")
    (req_dir / "chunk_01.md").write_text("chunk1", encoding="utf-8")
    (req_dir / "chunk_02.md").write_text("chunk2", encoding="utf-8")
    result = summarize(tmp_path, runner_name="interactive-agent")
    assert result.status == "pending"
    assert "map" in result.message.lower() or "逐块" in result.message or "分块" in result.message


def test_summarize_single_file_still_works(tmp_path):
    """Regression: single-file request still works."""
    (tmp_path / "summary_request.md").write_text("prompt", encoding="utf-8")
    result = summarize(tmp_path, runner_name="interactive-agent")
    assert result.status == "pending"


def test_prepare_summary_cleans_old_md_when_writing_directory(tmp_path):
    """Short then long: old summary_request.md must be removed."""
    short_t = Transcript(text="聊投资基金和复利", segments=[])
    prepare_summary(tmp_path, short_t, max_chars=12000)
    assert (tmp_path / "summary_request.md").exists()

    long_text = "聊投资基金和复利收益。" * 2000  # ~20000 chars
    long_t = Transcript(text=long_text, segments=[])
    prepare_summary(tmp_path, long_t, max_chars=5000)

    # old .md gone, new directory exists
    assert not (tmp_path / "summary_request.md").exists()
    assert (tmp_path / "summary_request").is_dir()


def test_prepare_summary_cleans_old_directory_when_writing_md(tmp_path):
    """Long then short: old summary_request/ must be removed."""
    long_text = "聊投资基金和复利收益。" * 2000
    long_t = Transcript(text=long_text, segments=[])
    prepare_summary(tmp_path, long_t, max_chars=5000)
    assert (tmp_path / "summary_request").is_dir()

    short_t = Transcript(text="聊投资基金和复利", segments=[])
    prepare_summary(tmp_path, short_t, max_chars=12000)

    # old directory gone, new .md exists
    assert not (tmp_path / "summary_request").is_dir()
    assert (tmp_path / "summary_request.md").is_file()


# ---- Task 5: 10-category template coverage ----

def test_classify_new_categories():
    meta = load_meta()
    assert classify("聊企业管理团队战略和组织变革", meta) == "business-management"
    assert classify("哲学思想存在意义伦理道德", meta) == "philosophy"
    assert classify("心理成长情绪焦虑自我认知", meta) == "psychology-growth"
    assert classify("历史传记人物时代战争", meta) == "history-biography"
    assert classify("社会文化政治经济制度", meta) == "social-science"
    assert classify("科技技术科学人工智能算法", meta) == "science-tech"
    assert classify("教育学习知识课程教学", meta) == "education-learning"
    assert classify("健康运动饮食生活方式睡眠", meta) == "health-lifestyle"


def test_prepare_summary_all_categories_have_templates(tmp_path):
    """Every category in _meta.yaml must have a loadable template file."""
    meta = load_meta()
    for cat in meta["categories"]:
        t = Transcript(text="占位内容", segments=[])
        out, slug = prepare_summary(tmp_path, t, category=cat["slug"])
        assert out.exists(), f"template for {cat['slug']} not written"
        # clean up for next iteration
        if out.is_dir():
            import shutil
            shutil.rmtree(out)
        else:
            out.unlink()
        if (tmp_path / "summary_request").is_dir():
            import shutil
            shutil.rmtree(tmp_path / "summary_request")
