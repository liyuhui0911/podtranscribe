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
