# src/podtranscribe/summary.py
from pathlib import Path
from importlib.resources import files
import yaml
from .transcribers.base import Transcript
from . import utils

_TEMPLATES = files("podtranscribe") / "templates"


def load_meta() -> dict:
    return yaml.safe_load((_TEMPLATES / "_meta.yaml").read_text(encoding="utf-8"))


def classify(transcript_text: str, meta: dict) -> str:
    text = transcript_text.lower()
    best, best_score = None, -1
    for cat in meta["categories"]:
        if cat["slug"] == "general":
            continue  # 通用是兜底，不参与关键词打分
        score = sum(1 for kw in cat.get("classifier_hint", []) if kw.lower() in text)
        if score > best_score:
            best, best_score = cat["slug"], score
    if best is None or best_score == 0:
        return "general"
    return best


def prepare_summary(episode_dir, transcript: Transcript, category: str | None = None):
    meta = load_meta()
    if category is None:
        category = classify(transcript.text, meta)
    cat = next((c for c in meta["categories"] if c["slug"] == category), None)
    if cat is None:
        available = [c["slug"] for c in meta["categories"]]
        raise ValueError(f"unknown category '{category}'; available: {available}")
    template = (_TEMPLATES / cat["template_file"]).read_text(encoding="utf-8")
    # 读 episode.json（可选），把单集元信息写进 prompt，提升总结质量
    meta_block = ""
    try:
        emeta = utils.read_episode_meta(episode_dir)
        pod = emeta.get("podcast", {})
        ep = emeta.get("episode", {})
        meta_block = (
            f"【播客】{pod.get('title', '')}\n"
            f"【单集】{ep.get('title', '')}\n"
            f"【发布日期】{ep.get('published_at', '')}\n\n"
        )
    except FileNotFoundError:
        pass  # 无 episode.json（如直接单测），跳过
    prompt = (
        f"{template}\n\n"
        f"{meta_block}"
        f"【字数要求】{cat['word_range']}\n"
        f"【类别】{cat['display_name']}\n\n"
        f"【逐字稿】\n{transcript.text}\n"
    )
    out = Path(episode_dir) / "summary_request.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(prompt, encoding="utf-8")
    return out, category


# 追加到 src/podtranscribe/summary.py
from dataclasses import dataclass


@dataclass
class SummarizeResult:
    status: str          # pending | succeeded | failed
    summary_path: str | None
    message: str


def summarize(episode_dir, runner_name: str | None) -> SummarizeResult:
    req = Path(episode_dir) / "summary_request.md"
    if not req.exists():
        raise FileNotFoundError(f"No summary_request at {req}; run prepare-summary first.")
    if runner_name in (None, "interactive-agent"):
        return SummarizeResult(
            status="pending",
            summary_path=None,
            message=f"summary pending at {req}; read it and write summary.md (interactive-agent runner).",
        )
    # 子进程/API runner 在 Plan 4 加。
    raise NotImplementedError(f"runner '{runner_name}' not implemented in MVP (Plan 1).")
