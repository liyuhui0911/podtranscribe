# src/podtranscribe/cli.py
import argparse
import sys
from pathlib import Path

from .config import load_config, Config
from .paths import slugify, episode_dir, episode_slug
from . import manifest
from . import utils
from .sources import get_source
from .transcribers.faster_whisper import FasterWhisperTranscriber
from .transcribers.base import Transcript
from . import summary


def _audio_ext(url: str) -> str:
    for ext in (".mp3", ".m4a", ".wav", ".aac", ".ogg"):
        if ext in url.lower():
            return ext
    return ".mp3"


def _episode_dir_for(cfg: Config, episode) -> Path:
    return episode_dir(cfg.data_dir, slugify(episode.podcast_title), episode_slug(episode))


def _manifest_path(cfg: Config) -> Path:
    return cfg.data_dir / "manifest.json"


def _select_episodes(episodes, args) -> list:
    if getattr(args, "all", False):
        return episodes
    if getattr(args, "limit", None):
        return episodes[: args.limit]
    return episodes[:1]


def _positive_int(v) -> int:
    iv = int(v)
    if iv < 1:
        raise argparse.ArgumentTypeError(f"{v} must be >= 1")
    return iv


def _add_selection_flags(sub):
    grp = sub.add_mutually_exclusive_group()
    grp.add_argument("--latest", action="store_true", help="只处理最新一集（默认）")
    grp.add_argument("--limit", type=_positive_int, help="处理最近 N 集（N>=1）")
    grp.add_argument("--all", action="store_true", help="处理全部单集")


def _download_one(args, cfg: Config, src, meta, ep):
    """下载一个单集，写 manifest + episode.json。返回 (rc, episode_dir, key)。"""
    mp = _manifest_path(cfg)
    d = _episode_dir_for(cfg, ep)
    d.mkdir(parents=True, exist_ok=True)
    audio = d / ("audio" + _audio_ext(ep.enclosure_url))
    key = manifest.episode_key(src.platform, meta.get("feed_url", ep.podcast_id), ep.guid)
    manifest.upsert_episode(mp, key, {
        "podcast": {"platform": src.platform, "title": ep.podcast_title},
        "episode": {"guid": ep.guid, "title": ep.title, "enclosure_url": ep.enclosure_url,
                    "published_at": ep.published_at},
    })
    if not audio.exists():
        try:
            src.download_episode(ep, audio)
        except Exception as e:
            manifest.set_stage(mp, key, "download", "failed", error=str(e))
            print(f"download failed for {ep.title}: {e}")
            return 1, d, key
    manifest.set_stage(mp, key, "download", "succeeded")
    utils.write_episode_meta(d, {
        "manifest_key": key,
        "podcast": {"platform": src.platform, "title": ep.podcast_title},
        "episode": {"guid": ep.guid, "title": ep.title, "enclosure_url": ep.enclosure_url},
        "audio": audio.name,
    })
    print(f"downloaded: {audio}")
    return 0, d, key


def _do_download(args, cfg: Config):
    """下载选中的单集，写 manifest + episode.json。
    返回 (rc, processed)，processed 是本次实际处理的 (episode, episode_dir, key) 列表。"""
    src = get_source(args.url)
    meta = src.fetch_podcast_meta()
    episodes = _select_episodes(src.list_episodes(), args)
    if not episodes:
        print("No episodes found."); return 1, []
    processed = []
    for ep in episodes:
        rc, d, key = _download_one(args, cfg, src, meta, ep)
        if rc != 0:
            return rc, processed
        processed.append((ep, d, key))
    return 0, processed


def cmd_download(args, cfg: Config) -> int:
    rc, _ = _do_download(args, cfg)
    return rc


def cmd_transcribe(args, cfg: Config) -> int:
    if cfg.default_backend != "faster-whisper":
        print(f"backend '{cfg.default_backend}' 暂不支持（v1 只支持 faster-whisper；完整 backend registry 在 Plan 3）")
        return 1
    ep_dir = Path(args.episode_dir)
    emeta = utils.read_episode_meta(ep_dir)
    audio = next((f for f in ep_dir.iterdir() if f.name.startswith("audio")), None)
    if not audio:
        print("No audio file in episode dir."); return 1
    try:
        transcriber = FasterWhisperTranscriber(model_size=cfg.whisper_model_size)
        t = transcriber.transcribe(audio)
    except Exception as e:
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "transcribe", "failed", error=str(e))
        print(f"transcribe failed: {e}")
        return 1
    (ep_dir / "transcript.md").write_text(t.text, encoding="utf-8")
    manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "transcribe", "succeeded")
    print(f"transcribed: {ep_dir / 'transcript.md'}")
    return 0


def cmd_prepare_summary(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    emeta = utils.read_episode_meta(ep_dir)
    text = (ep_dir / "transcript.md").read_text(encoding="utf-8")
    try:
        out, category = summary.prepare_summary(ep_dir, Transcript(text=text, segments=[]), getattr(args, "category", None))
    except Exception as e:
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "failed", error=str(e))
        print(f"prepare-summary failed: {e}")
        return 1
    manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "pending")
    print(f"summary_request: {out} (category={category})")
    return 0


def cmd_summarize(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    emeta = utils.read_episode_meta(ep_dir)
    try:
        result = summary.summarize(ep_dir, cfg.runner)
    except Exception as e:
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "failed", error=str(e))
        print(f"summarize failed: {e}")
        return 1
    if result.status == "pending":
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "pending")
    print(result.message)
    return 0


def cmd_complete_summary(args, cfg: Config) -> int:
    ep_dir = Path(args.episode_dir)
    summary_md = ep_dir / "summary.md"
    if not summary_md.exists():
        print(f"No summary.md at {summary_md}; write it first."); return 1
    emeta = utils.read_episode_meta(ep_dir)
    key = emeta["manifest_key"]
    if manifest.get_episode(_manifest_path(cfg), key) is None:
        print(f"Episode {key} not in manifest; run download first."); return 1
    manifest.set_stage(_manifest_path(cfg), key, "summary", "succeeded")
    print(f"summary marked succeeded: {summary_md}")
    return 0


def _process_one(args, cfg: Config) -> int:
    """对一个 episode_dir 跑 transcribe + prepare-summary + summarize。"""
    rc = cmd_transcribe(args, cfg)
    if rc != 0:
        return rc
    rc = cmd_prepare_summary(args, cfg)
    if rc != 0:
        return rc
    rc = cmd_summarize(args, cfg)
    return rc


def cmd_process(args, cfg: Config) -> int:
    rc, processed = _do_download(args, cfg)
    if rc != 0:
        return rc
    for ep, d, key in processed:
        args.episode_dir = str(d)
        if (d / "summary.md").exists():
            print(f"skip (already summarized): {d}")
            continue
        rc = _process_one(args, cfg)
        if rc != 0:
            return rc
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="podtranscribe")
    sub = p.add_subparsers(dest="command", required=True)

    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument("--config", default=None)

    d = sub.add_parser("download", parents=[parent]); d.add_argument("url"); _add_selection_flags(d); d.set_defaults(func=cmd_download)
    t = sub.add_parser("transcribe", parents=[parent]); t.add_argument("episode_dir"); t.set_defaults(func=cmd_transcribe)
    ps = sub.add_parser("prepare-summary", parents=[parent]); ps.add_argument("episode_dir"); ps.add_argument("--category", default=None); ps.set_defaults(func=cmd_prepare_summary)
    s = sub.add_parser("summarize", parents=[parent]); s.add_argument("episode_dir"); s.set_defaults(func=cmd_summarize)
    cs = sub.add_parser("complete-summary", parents=[parent]); cs.add_argument("episode_dir"); cs.set_defaults(func=cmd_complete_summary)
    pr = sub.add_parser("process", parents=[parent]); pr.add_argument("url"); _add_selection_flags(pr); pr.set_defaults(func=cmd_process)
    return p


def run(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg_path = Path(args.config) if args.config else Path("~/Podcasts/config.yaml").expanduser()
    cfg = load_config(cfg_path)
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        return args.func(args, cfg)
    except ValueError as e:
        print(f"error: {e}")
        return 1


def main():
    sys.exit(run())
