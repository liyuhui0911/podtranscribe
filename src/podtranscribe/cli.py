# src/podtranscribe/cli.py
import argparse
import sys
from pathlib import Path

from .config import load_config, Config
from .paths import slugify, episode_dir, episode_slug
from . import manifest
from . import utils
from .sources import get_source
from .transcribers import get_transcriber
from .transcribers.base import Transcript
from . import summary
from . import subscriptions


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
        "shownotes": ep.shownotes[:5000],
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
    ep_dir = Path(args.episode_dir)
    TranscriberCls = get_transcriber(cfg.default_backend)
    emeta = utils.read_episode_meta(ep_dir)
    audio = next((f for f in ep_dir.iterdir() if f.name.startswith("audio")), None)
    if not audio:
        print("No audio file in episode dir."); return 1
    try:
        model_size = cfg.transcriber_model or cfg.whisper_model_size
        transcriber = TranscriberCls(model_size=model_size, cfg=cfg)
        if cfg.default_backend == "aliyun":
            url = emeta.get("episode", {}).get("enclosure_url", "")
            t = transcriber.transcribe(audio, url=url)
        else:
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
        result = summary.summarize(ep_dir, cfg.runner, cfg=cfg)
    except Exception as e:
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "failed", error=str(e))
        print(f"summarize failed: {e}")
        return 1
    if result.status == "succeeded":
        manifest.set_stage(_manifest_path(cfg), emeta["manifest_key"], "summary", "succeeded")
    elif result.status == "pending":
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
        if not (d / "transcript.md").exists():
            rc = cmd_transcribe(args, cfg)
            if rc != 0:
                return rc
        rc = cmd_prepare_summary(args, cfg)
        if rc != 0:
            return rc
        rc = cmd_summarize(args, cfg)
        if rc != 0:
            return rc
    return 0


def cmd_subscribe(args, cfg: Config) -> int:
    if args.sub_action == "add":
        if args.category is not None:
            try:
                cat_meta = summary.load_meta()
            except Exception as e:
                print(f"failed to load category templates: {e}")
                return 1
            slugs = [c["slug"] for c in cat_meta["categories"]]
            if args.category not in slugs:
                print(f"unknown category '{args.category}'; available: {slugs}")
                return 1
        src = get_source(args.url)
        meta = src.fetch_podcast_meta()
        eps = src.list_episodes()
        last_guid = eps[0].guid if eps else None
        try:
            sub = subscriptions.add_subscription(
                cfg, args.url, src.platform, meta.get("feed_url", src.feed_url),
                args.category, args.interval, last_guid)
        except ValueError as e:
            print(f"subscribe add failed: {e}")
            return 1
        print(f"subscribed: {sub.url} (platform={sub.platform}, interval={sub.interval}, last_seen={last_guid})")
        return 0
    if args.sub_action == "list":
        for s in subscriptions.load_subscriptions(cfg):
            print(f"{s.url}  platform={s.platform}  interval={s.interval}  next={s.next_check_at}  last_seen={s.last_seen_guid}")
        return 0
    if args.sub_action == "remove":
        ok = subscriptions.remove_subscription(cfg, args.url)
        print("removed" if ok else "not found")
        return 0 if ok else 1
    return 1


def _check_one_subscription(args, cfg: Config, sub) -> int:
    src = get_source(sub.url)
    meta = src.fetch_podcast_meta()
    episodes = src.list_episodes()  # 已按发布时间降序
    # 新单集 = 比 last_seen_guid 更新的（在降序列表中位于它之前）
    new = []
    found = False
    if sub.last_seen_guid:
        for ep in episodes:
            if ep.guid == sub.last_seen_guid:
                found = True
                break
            new.append(ep)
        if not found:
            # last_seen_guid 不在 feed（被删/换 feed）：不处理历史 backlog，只更新基线
            print(f"  last_seen_guid {sub.last_seen_guid} not in feed; re-baselining, skip backlog")
            new = []
    else:
        # 空基线（订阅时 feed 为空）：处理最新 1 集，避免第一批新内容被跳过
        new = episodes[:1] if episodes else []
    for ep in new:
        rc, d, key = _download_one(args, cfg, src, meta, ep)
        if rc != 0:
            return rc
        args.episode_dir = str(d)
        args.category = sub.category  # 用订阅时指定的类别
        rc = _process_one(args, cfg)
        if rc != 0:
            return rc
    # 更新 last_seen_guid 为当前最新
    if episodes and episodes[0].guid != sub.last_seen_guid:
        subscriptions.update_last_seen_guid(cfg, sub, episodes[0].guid)
    return 0


def cmd_check(args, cfg: Config) -> int:
    from datetime import datetime, timezone, timedelta
    try:
        subs = subscriptions.load_subscriptions(cfg)
    except Exception as e:
        print(f"failed to load subscriptions ({subscriptions.subscriptions_path(cfg)}): {e}")
        return 1
    if not subs:
        print("No subscriptions."); return 0
    now = datetime.now(timezone.utc)
    had_error = False
    for sub in subs:
        if not subscriptions.is_due(sub, now):
            continue
        print(f"checking {sub.url} ...")
        rc = _check_one_subscription(args, cfg, sub)
        if rc != 0:
            had_error = True
            # 失败：短 retry（1h），不推到下一个完整 interval
            subscriptions.update_next_check_at(cfg, sub, now + timedelta(hours=1))
            print(f"  {sub.url} had errors (rc={rc}), will retry in ~1h")
        else:
            subscriptions.update_next_check_at(
                cfg, sub, now + subscriptions.parse_interval(sub.interval))
    return 1 if had_error else 0


def cmd_install_scheduler(args, cfg: Config) -> int:
    from . import scheduler
    cfg_path = args.config if args.config else str(Path("~/Podcasts/config.yaml").expanduser())
    return scheduler.install(sys.executable, cfg_path, args.interval_hours)

def cmd_uninstall_scheduler(args, cfg: Config) -> int:
    from . import scheduler
    return scheduler.uninstall()


def cmd_install(args, cfg: Config) -> int:
    from . import installer
    choice = getattr(args, "install_choice", None)
    return installer.install(cfg, choice=choice)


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
    sub_cmd = sub.add_parser("subscribe", parents=[parent])
    sub_sub = sub_cmd.add_subparsers(dest="sub_action", required=True)
    a = sub_sub.add_parser("add", parents=[parent]); a.add_argument("url"); a.add_argument("--category", default=None); a.add_argument("--interval", default="1d")
    sub_sub.add_parser("list", parents=[parent])
    r = sub_sub.add_parser("remove", parents=[parent]); r.add_argument("url")
    sub_cmd.set_defaults(func=cmd_subscribe)
    ck = sub.add_parser("check", parents=[parent]); ck.set_defaults(func=cmd_check)
    isch = sub.add_parser("install-scheduler", parents=[parent]); isch.add_argument("--interval-hours", type=_positive_int, default=1); isch.set_defaults(func=cmd_install_scheduler)
    uisch = sub.add_parser("uninstall-scheduler", parents=[parent]); uisch.set_defaults(func=cmd_uninstall_scheduler)
    inst = sub.add_parser("install", parents=[parent])
    inst_grp = inst.add_mutually_exclusive_group()
    inst_grp.add_argument("--local", action="store_const", dest="install_choice", const="local",
                         help="本地引擎（macOS->mlx-whisper, Linux->faster-whisper）")
    inst_grp.add_argument("--api", action="store_const", dest="install_choice", const="api",
                         help="API 后端（openai + dashscope，需配 api_keys）")
    inst_grp.add_argument("--both", action="store_const", dest="install_choice", const="both",
                         help="本地 + API 全部安装")
    inst.set_defaults(func=cmd_install)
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
