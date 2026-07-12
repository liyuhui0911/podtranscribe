# src/podtranscribe/summary.py
from pathlib import Path
from importlib.resources import files
import html
import re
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


def chunk_transcript(text: str, max_chars: int = 12000) -> list[str]:
    """Split transcript into chunks of at most *max_chars* characters.

    Splits at paragraph boundaries (``\\n\\n``) first, then sentence boundaries
    (``。！？.!?``).  A single sentence with no punctuation and exceeding
    *max_chars* is hard-split at the character limit so no chunk ever exceeds it.
    """
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    current = ""
    for para in text.split("\n\n"):
        if current and len(current) + len(para) + 2 > max_chars:
            chunks.append(current)
            current = ""
        if not current:
            if len(para) <= max_chars:
                current = para
            else:
                # Paragraph itself too long: split by sentences.
                chunks.extend(_split_by_sentences(para, max_chars))
                current = ""
        else:
            current += "\n\n" + para
    if current:
        chunks.append(current)
    return chunks


_SENTENCE_END = re.compile(r"(?<=[。！？.!?])\s*")


def _split_by_sentences(text: str, max_chars: int) -> list[str]:
    """Split *text* at sentence boundaries; hard-split oversize sentences."""
    sentences = [s for s in _SENTENCE_END.split(text) if s]
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if current and len(current) + len(sent) > max_chars:
            chunks.append(current)
            current = ""
        if len(sent) <= max_chars:
            current += sent
        else:
            # Sentence with no punctuation and longer than max_chars: hard split.
            for i in range(0, len(sent), max_chars):
                chunks.append(sent[i : i + max_chars])
            current = ""
    if current:
        chunks.append(current)
    return chunks


def _clean_auxiliary_text(text: str, max_chars: int = 3000) -> str:
    """Clean auxiliary HTML text while preserving paragraph boundaries."""
    text = html.unescape(text or "")
    text = re.sub(r"(?i)<\s*(br|/p|/div|/li|/h[1-6])\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:max_chars]


def _build_header(template: str, cat: dict, meta_block: str, shownotes_block: str = "") -> str:
    """Common prompt header used by both single-file and per-chunk outputs."""
    return (
        f"{template}\n\n"
        f"{meta_block}"
        f"{shownotes_block}"
        f"【字数要求】{cat['word_range']}\n"
        f"【类别】{cat['display_name']}\n\n"
    )


def prepare_summary(
    episode_dir,
    transcript: Transcript,
    category: str | None = None,
    max_chars: int = 12000,
):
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
    shownotes_block = ""
    try:
        emeta = utils.read_episode_meta(episode_dir)
        pod = emeta.get("podcast", {})
        ep = emeta.get("episode", {})
        meta_block = (
            f"【播客】{pod.get('title', '')}\n"
            f"【单集】{ep.get('title', '')}\n"
            f"【发布日期】{ep.get('published_at', '')}\n\n"
        )
        sn = emeta.get("shownotes", "")
        if sn:
            sn_text = _clean_auxiliary_text(sn)
            if sn_text:
                shownotes_block = (
                    "【节目 Shownotes（辅助参考，不可照抄）】\n"
                    "用途：仅用于理解作者/博主意图、节目结构和重点顺序，并交叉验证总结是否偏离原表达。\n"
                    "约束：总结必须以逐字稿为主；不要把 Shownotes 当作正文来源直接复述；"
                    "若 Shownotes 与逐字稿不一致，以逐字稿为准，并可在总结中标注差异。\n"
                    f"{sn_text}\n\n"
                )
    except FileNotFoundError:
        pass  # 无 episode.json（如直接单测），跳过

    # 清理旧的 summary_request（可能上次是另一种格式）
    old_md = Path(episode_dir) / "summary_request.md"
    old_dir = Path(episode_dir) / "summary_request"
    if old_md.exists():
        old_md.unlink()
    if old_dir.exists():
        import shutil
        shutil.rmtree(old_dir)

    # ---- Long transcript: write summary_request/ directory (map-reduce) ----
    if len(transcript.text) > max_chars:
        out_dir = Path(episode_dir) / "summary_request"
        out_dir.mkdir(parents=True, exist_ok=True)
        header = _build_header(template, cat, meta_block, shownotes_block)
        # Aggregate (reduce) prompt
        aggregate_prompt = (
            f"{header}"
            f"【分块总结指引】\n"
            f"本逐字稿因长度已分块存放于 chunk_01.md … chunk_N.md。\n"
            f"请先逐块总结（map），再将各块摘要汇总成完整总结（reduce），写入 summary.md。\n"
        )
        (out_dir / "00_aggregate_prompt.md").write_text(aggregate_prompt, encoding="utf-8")
        # Per-chunk files
        for i, chunk in enumerate(chunk_transcript(transcript.text, max_chars), 1):
            chunk_prompt = (
                f"{header}"
                f"【分块 {i:02d}】\n"
                f"请总结以下逐字稿片段：\n\n{chunk}\n"
            )
            (out_dir / f"chunk_{i:02d}.md").write_text(chunk_prompt, encoding="utf-8")
        return out_dir, category

    # ---- Short transcript: single summary_request.md (unchanged behaviour) ----
    prompt = (
        f"{_build_header(template, cat, meta_block, shownotes_block)}"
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


def summarize(episode_dir, runner_name: str | None, cfg=None) -> SummarizeResult:
    """Run the summary runner on the prepared ``summary_request``.

    - Single-file request (``summary_request.md``): ``runner.run(prompt)`` -> write
      ``summary.md``.
    - Chunked request (``summary_request/`` dir): map each ``chunk_N.md`` ->
      ``chunk_N.summary.md`` (skipped if already exists, so the run is resumable);
      then reduce: aggregate prompt + all chunk summaries -> ``summary.md``.
    - ``interactive-agent`` / ``None`` runner: leave ``pending`` (the host agent
      does the summarization itself).

    Args:
        episode_dir: Path to the episode directory.
        runner_name: Name of the runner to use (or ``None`` for interactive).
        cfg: Config object (required for non-interactive runners).
    """
    req_dir = Path(episode_dir) / "summary_request"
    req = Path(episode_dir) / "summary_request.md"
    if not req.exists() and not req_dir.is_dir():
        raise FileNotFoundError(
            f"No summary_request at {req} or {req_dir}; run prepare-summary first."
        )

    # ---- interactive-agent: leave pending ----
    if runner_name in (None, "interactive-agent"):
        if req_dir.is_dir():
            chunks = [f for f in req_dir.glob("chunk_*.md") if not f.name.endswith(".summary.md")]
            return SummarizeResult(
                status="pending",
                summary_path=None,
                message=(
                    f"summary pending at {req_dir}; "
                    f"read 00_aggregate_prompt.md, summarize each {len(chunks)} chunk "
                    f"(map), then aggregate into summary.md (reduce)."
                ),
            )
        return SummarizeResult(
            status="pending",
            summary_path=None,
            message=f"summary pending at {req}; read it and write summary.md (interactive-agent runner).",
        )

    # ---- auto-runner: delegate to the configured runner ----
    from .runners import get_runner
    runner = get_runner(runner_name, cfg)

    if req_dir.is_dir():
        # ---- map: summarize each chunk (skip existing -> resumable) ----
        # NOTE: glob("chunk_*.md") also matches "chunk_01.summary.md", so filter.
        chunks = sorted(
            f for f in req_dir.glob("chunk_*.md") if not f.name.endswith(".summary.md")
        )
        for chunk in chunks:
            summary_file = chunk.with_suffix(".summary.md")  # chunk_01.summary.md
            if summary_file.exists():
                continue  # already done, skip (resumable)
            chunk_prompt = chunk.read_text(encoding="utf-8")
            result = runner.run(chunk_prompt)
            summary_file.write_text(result, encoding="utf-8")
        # ---- reduce: aggregate prompt + all chunk summaries ----
        chunk_summaries = [
            f.read_text(encoding="utf-8")
            for f in sorted(req_dir.glob("chunk_*.summary.md"))
        ]
        agg_prompt = (req_dir / "00_aggregate_prompt.md").read_text(encoding="utf-8")
        agg_prompt += "\n\n---\n\n" + "\n\n---\n\n".join(chunk_summaries)
        summary_text = runner.run(agg_prompt)
    else:
        summary_text = runner.run(req.read_text(encoding="utf-8"))

    out = Path(episode_dir) / "summary.md"
    out.write_text(summary_text, encoding="utf-8")
    return SummarizeResult(
        status="succeeded",
        summary_path=str(out),
        message="summary done",
    )
