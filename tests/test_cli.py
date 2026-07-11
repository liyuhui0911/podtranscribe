# tests/test_cli.py
import json
from pathlib import Path
from unittest.mock import patch, MagicMock
from podtranscribe import cli, manifest
from podtranscribe.config import load_config

FEED = Path(__file__).parent / "fixtures" / "sample_feed.xml"


def _config_file(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: faster-whisper\nwhisper_model_size: small\nrunner: interactive-agent\n", encoding="utf-8")
    return cfg


def _episode_key():
    return manifest.episode_key("rss", str(FEED), "ep-001")


def test_download_command_default_latest(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["download", str(FEED), "--config", str(cfg)])
    assert rc == 0
    audios = list((tmp_path / "data").rglob("*.mp3"))
    assert len(audios) == 1 and audios[0].read_bytes() == b"audio"
    # episode.json 与 manifest download 阶段已写
    assert list((tmp_path / "data").rglob("episode.json"))
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["download"]["status"] == "succeeded"


def test_download_all_flag(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["download", str(FEED), "--all", "--config", str(cfg)])
    assert rc == 0
    # fixture 只有 1 集，--all 也是 1 集
    assert len(list((tmp_path / "data").rglob("*.mp3"))) == 1


def test_prepare_summary_command_after_transcript(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        cli.run(["download", str(FEED), "--config", str(cfg)])
    audio = next((tmp_path / "data").rglob("audio.*"))
    ep_dir = audio.parent
    (ep_dir / "transcript.md").write_text("聊投资基金和复利", encoding="utf-8")
    rc = cli.run(["prepare-summary", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert (ep_dir / "summary_request.md").exists()
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["summary"]["status"] == "pending"


def test_summarize_command_leaves_pending(tmp_path):
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "summary_request.md").write_text("prompt", encoding="utf-8")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    rc = cli.run(["summarize", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert not (ep_dir / "summary.md").exists()


def test_summarize_command_marks_succeeded(tmp_path):
    """When summarize returns succeeded, manifest should record summary=succeeded
    and summary.md should exist."""
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "summary_request.md").write_text("prompt", encoding="utf-8")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    manifest.upsert_episode(tmp_path / "data" / "manifest.json", "rss:p:e", {"title": "EP"})
    # Simulate the runner having written summary.md
    (ep_dir / "summary.md").write_text("总结内容", encoding="utf-8")
    from podtranscribe.summary import SummarizeResult
    with patch("podtranscribe.cli.summary.summarize", return_value=SummarizeResult(
        status="succeeded", summary_path=str(ep_dir / "summary.md"), message="summary done"
    )):
        rc = cli.run(["summarize", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert (ep_dir / "summary.md").exists()
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", "rss:p:e")
    assert ep["stages"]["summary"]["status"] == "succeeded"


def test_process_command_runs_pipeline_and_records_stages(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock()
    fake_transcript.text = "聊投资基金和复利"
    fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc == 0
    # 总结必须 pending，不能假装完成
    assert not list((tmp_path / "data").rglob("summary.md"))
    assert list((tmp_path / "data").rglob("summary_request.md"))
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["download"]["status"] == "succeeded"
    assert ep["stages"]["transcribe"]["status"] == "succeeded"
    assert ep["stages"]["summary"]["status"] == "pending"


def test_complete_summary_marks_succeeded(tmp_path):
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "summary.md").write_text("总结内容", encoding="utf-8")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    manifest.upsert_episode(tmp_path / "data" / "manifest.json", "rss:p:e", {"title": "EP"})
    manifest.set_stage(tmp_path / "data" / "manifest.json", "rss:p:e", "summary", "pending")
    rc = cli.run(["complete-summary", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", "rss:p:e")
    assert ep["stages"]["summary"]["status"] == "succeeded"


def test_complete_summary_without_summary_md_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    rc = cli.run(["complete-summary", str(ep_dir), "--config", str(cfg)])
    assert rc == 1


def test_process_stops_on_download_failure(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    monkeypatch.setattr(cli, "_do_download", lambda args, cfg: (1, []))
    transcribed = []
    monkeypatch.setattr(cli, "cmd_transcribe", lambda args, cfg: transcribed.append(1) or 0)
    rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc != 0
    assert transcribed == []  # 下载失败后不再转写


def test_positive_int_validates():
    import argparse, pytest
    from podtranscribe.cli import _positive_int
    assert _positive_int("3") == 3
    with pytest.raises(argparse.ArgumentTypeError):
        _positive_int("0")
    with pytest.raises(argparse.ArgumentTypeError):
        _positive_int("-2")


def test_process_skips_already_summarized(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        cli.run(["download", str(FEED), "--config", str(cfg)])
    audio = next((tmp_path / "data").rglob("audio.*"))
    ep_dir = audio.parent
    # 模拟 agent 已写 summary.md 并 complete-summary
    (ep_dir / "summary.md").write_text("已完成总结", encoding="utf-8")
    cli.run(["complete-summary", str(ep_dir), "--config", str(cfg)])
    # 跑 process：应跳过这集（summary.md 已存在）
    calls = []
    monkeypatch.setattr(cli, "cmd_transcribe", lambda args, cfg: calls.append("t") or 0)
    monkeypatch.setattr(cli, "cmd_prepare_summary", lambda args, cfg: calls.append("p") or 0)
    monkeypatch.setattr(cli, "cmd_summarize", lambda args, cfg: calls.append("s") or 0)
    rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc == 0
    assert calls == []  # 跳过，没调 transcribe/prepare_summary/summarize
    # manifest summary 仍是 succeeded（没被重置为 pending）
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["summary"]["status"] == "succeeded"


def test_download_failure_sets_failed(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    import requests as _requests
    def raise_404(*a, **k):
        raise _requests.exceptions.HTTPError("404 Not Found")
    with patch("podtranscribe.sources.rss.requests.get", side_effect=raise_404):
        rc = cli.run(["download", str(FEED), "--config", str(cfg)])
    assert rc == 1
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["download"]["status"] == "failed"
    assert "404" in ep["stages"]["download"]["error"]


def test_transcribe_failure_sets_failed(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", side_effect=RuntimeError("boom")):
        rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc == 1
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["transcribe"]["status"] == "failed"
    assert "boom" in ep["stages"]["transcribe"]["error"]


def test_invalid_category_returns_1(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        cli.run(["download", str(FEED), "--config", str(cfg)])
    audio = next((tmp_path / "data").rglob("audio.*"))
    ep_dir = audio.parent
    (ep_dir / "transcript.md").write_text("聊投资基金和复利", encoding="utf-8")
    rc = cli.run(["prepare-summary", str(ep_dir), "--category", "nonexistent", "--config", str(cfg)])
    assert rc == 1
    ep = manifest.get_episode(tmp_path / "data" / "manifest.json", _episode_key())
    assert ep["stages"]["summary"]["status"] == "failed"


def test_complete_summary_nonexistent_key_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    ep_dir = tmp_path / "data" / "p" / "e"; ep_dir.mkdir(parents=True)
    (ep_dir / "summary.md").write_text("x", encoding="utf-8")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    rc = cli.run(["complete-summary", str(ep_dir), "--config", str(cfg)])
    assert rc == 1
    assert manifest.get_episode(tmp_path / "data" / "manifest.json", "rss:p:e") is None  # 没建空壳


def test_process_no_refetch_uses_processed(tmp_path, monkeypatch):
    # 验证 cmd_process 不二次拉 feed：patch list_episodes 返回固定列表，确认只调一次
    cfg = _config_file(tmp_path)
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "聊投资基金和复利"; fake_transcript.segments = []
    calls = {"list_episodes": 0}
    import podtranscribe.sources.rss as rss_mod
    orig = rss_mod.RSSSource.list_episodes
    def counting_list(self):
        calls["list_episodes"] += 1
        return orig(self)
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript), \
         patch.object(rss_mod.RSSSource, "list_episodes", counting_list):
        rc = cli.run(["process", str(FEED), "--config", str(cfg)])
    assert rc == 0
    assert calls["list_episodes"] == 1  # 只拉一次 feed（_do_download 里），cmd_process 不再拉


def test_transcribe_rejects_unsupported_backend(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: mlx\nwhisper_model_size: small\nrunner: interactive-agent\n", encoding="utf-8")
    (tmp_path / "data" / "p" / "e").mkdir(parents=True)
    rc = cli.run(["transcribe", str(tmp_path / "data" / "p" / "e"), "--config", str(cfg)])
    assert rc == 1


def test_transcribe_uses_registry_default_backend(tmp_path, monkeypatch):
    """cmd_transcribe should use get_transcriber(cfg.default_backend) instead of
    hardcoding FasterWhisperTranscriber."""
    cfg = _config_file(tmp_path)
    # Set up episode dir with audio + episode.json
    ep_dir = tmp_path / "data" / "p" / "e"
    ep_dir.mkdir(parents=True)
    (ep_dir / "audio.mp3").write_bytes(b"audio")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    manifest.upsert_episode(tmp_path / "data" / "manifest.json", "rss:p:e", {"title": "EP"})

    # Patch get_transcriber to track which name was requested
    from podtranscribe import cli as cli_mod
    from podtranscribe.transcribers.faster_whisper import FasterWhisperTranscriber
    requested_names = []
    def fake_get_transcriber(name):
        requested_names.append(name)
        return FasterWhisperTranscriber
    monkeypatch.setattr(cli_mod, "get_transcriber", fake_get_transcriber)

    fake_transcript = MagicMock(); fake_transcript.text = "hello"; fake_transcript.segments = []
    with patch.object(FasterWhisperTranscriber, "transcribe", return_value=fake_transcript):
        rc = cli.run(["transcribe", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert requested_names == ["faster-whisper"]


def test_transcribe_mlx_backend_via_registry(tmp_path, monkeypatch):
    """cmd_transcribe with default_backend=mlx-whisper should use MlxWhisperTranscriber."""
    cfg = tmp_path / "config.yaml"
    cfg.write_text(f"data_dir: {tmp_path / 'data'}\ndefault_backend: mlx-whisper\nwhisper_model_size: small\nrunner: interactive-agent\n", encoding="utf-8")
    ep_dir = tmp_path / "data" / "p" / "e"
    ep_dir.mkdir(parents=True)
    (ep_dir / "audio.mp3").write_bytes(b"audio")
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    manifest.upsert_episode(tmp_path / "data" / "manifest.json", "rss:p:e", {"title": "EP"})

    fake_transcript = MagicMock(); fake_transcript.text = "mlx result"; fake_transcript.segments = []
    with patch("podtranscribe.transcribers.mlx_whisper.MlxWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["transcribe", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert (ep_dir / "transcript.md").read_text(encoding="utf-8") == "mlx result"


def test_transcribe_openai_api_backend_via_cli(tmp_path, monkeypatch):
    """CLI transcribe with default_backend=openai-api should use OpenAITranscriber (mocked)."""
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        f"data_dir: {tmp_path / 'data'}\ndefault_backend: openai-api\n"
        f"whisper_model_size: small\nrunner: interactive-agent\n"
        f"api_keys:\n  openai: sk-test\n",
        encoding="utf-8",
    )
    ep_dir = tmp_path / "data" / "p" / "e"
    ep_dir.mkdir(parents=True)
    (ep_dir / "audio.mp3").write_bytes(b"\x00" * 1024)
    (ep_dir / "episode.json").write_text(json.dumps({"manifest_key": "rss:p:e"}), encoding="utf-8")
    manifest.upsert_episode(tmp_path / "data" / "manifest.json", "rss:p:e", {"title": "EP"})

    fake_transcript = MagicMock()
    fake_transcript.text = "openai api transcript"
    fake_transcript.segments = []
    with patch("podtranscribe.transcribers.openai_api.OpenAITranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["transcribe", str(ep_dir), "--config", str(cfg)])
    assert rc == 0
    assert (ep_dir / "transcript.md").read_text(encoding="utf-8") == "openai api transcript"


def test_download_xiaoyuzhou_episode(tmp_path):
    """Xiaoyuzhoufm episode URL: parse __NEXT_DATA__ then download audio."""
    cfg = _config_file(tmp_path)
    next_data = {"props": {"pageProps": {"episode": {
        "eid": "xy-001", "pid": "p1", "title": "小宇宙单集",
        "enclosure": {"url": "https://media.xyzcdn.net/xy/ep.m4a"},
        "pubDate": "2026-07-10T10:00:00Z",
        "podcast": {"title": "小宇宙播客", "pid": "p1"},
    }}}}
    html = ('<html><head><script id="__NEXT_DATA__" type="application/json">'
            + json.dumps(next_data) + '</script></head><body></body></html>')
    resp = MagicMock()
    resp.text = html
    resp.iter_content.return_value = [b"audio"]
    resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.xiaoyuzhou.requests.get", return_value=resp):
        rc = cli.run(["download", "https://www.xiaoyuzhoufm.com/episode/xy-001", "--config", str(cfg)])
    assert rc == 0
    audios = list((tmp_path / "data").rglob("*.m4a"))
    assert len(audios) == 1 and audios[0].read_bytes() == b"audio"
    assert list((tmp_path / "data").rglob("episode.json"))


def test_install_cli_command_local(tmp_path, monkeypatch):
    """CLI install --local should call installer.install with choice='local'."""
    cfg = _config_file(tmp_path)
    calls = []
    from podtranscribe import installer as installer_mod
    def fake_install(cfg_obj, choice="local"):
        calls.append(choice)
        return 0
    monkeypatch.setattr(installer_mod, "install", fake_install)
    rc = cli.run(["install", "--local", "--config", str(cfg)])
    assert rc == 0
    assert calls == ["local"]


def test_install_cli_command_api(tmp_path, monkeypatch):
    """CLI install --api should call installer.install with choice='api'."""
    cfg = _config_file(tmp_path)
    calls = []
    from podtranscribe import installer as installer_mod
    def fake_install(cfg_obj, choice="local"):
        calls.append(choice)
        return 0
    monkeypatch.setattr(installer_mod, "install", fake_install)
    rc = cli.run(["install", "--api", "--config", str(cfg)])
    assert rc == 0
    assert calls == ["api"]


def test_install_cli_command_both(tmp_path, monkeypatch):
    """CLI install --both should call installer.install with choice='both'."""
    cfg = _config_file(tmp_path)
    calls = []
    from podtranscribe import installer as installer_mod
    def fake_install(cfg_obj, choice="local"):
        calls.append(choice)
        return 0
    monkeypatch.setattr(installer_mod, "install", fake_install)
    rc = cli.run(["install", "--both", "--config", str(cfg)])
    assert rc == 0
    assert calls == ["both"]


from podtranscribe import subscriptions as subs_mod

def test_subscribe_add_list_remove(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 用 MULTI fixture（2 集，最新 new-ep）作为订阅源
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--category", "investment-finance",
                  "--interval", "2d", "--config", str(cfg)])
    assert rc == 0
    # last_seen_guid 应是最新一集 new-ep
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    assert s.last_seen_guid == "new-ep"
    assert s.interval == "2d"
    assert s.platform == "rss"
    # list
    rc = cli.run(["subscribe", "list", "--config", str(cfg)])
    assert rc == 0
    # remove
    rc = cli.run(["subscribe", "remove", str(MULTI), "--config", str(cfg)])
    assert rc == 0
    assert subs_mod.load_subscriptions(load_config(cfg)) == []


def test_subscribe_add_bad_interval_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--interval", "0d", "--config", str(cfg)])
    assert rc == 1
    assert subs_mod.load_subscriptions(load_config(cfg)) == []


def test_subscribe_add_bad_category_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"
    rc = cli.run(["subscribe", "add", str(MULTI), "--category", "nonexistent", "--config", str(cfg)])
    assert rc == 1
    assert subs_mod.load_subscriptions(load_config(cfg)) == []


from datetime import datetime, timezone

MULTI = Path(__file__).parent / "fixtures" / "sample_feed_multi.xml"

def test_check_processes_new_episode(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 订阅 MULTI，但把 last_seen_guid 设成旧的 old-ep（模拟基线=旧），这样 new-ep 算"新"
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    subs_mod.update_last_seen_guid(load_config(cfg), s, "old-ep")
    # 把 next_check_at 设成过去，使其到期
    s2 = subs_mod.load_subscriptions(load_config(cfg))[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s2])
    # mock 下载（new-ep 的 enclosure url 是 example.com/new.mp3）
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "聊投资基金"; fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # new-ep 被处理：有 transcript.md + summary_request.md
    reqs = list((tmp_path / "data").rglob("summary_request.md"))
    assert len(reqs) == 1
    # last_seen_guid 更新为 new-ep
    assert subs_mod.load_subscriptions(load_config(cfg))[0].last_seen_guid == "new-ep"

def test_check_skips_not_due(tmp_path):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # next_check_at 设成未来
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    s.next_check_at = "2099-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s])
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # 没处理任何单集
    assert list((tmp_path / "data").rglob("summary_request.md")) == []

def test_check_no_new_does_nothing(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # last_seen 已是 new-ep（订阅时设的），无新单集
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    assert list((tmp_path / "data").rglob("summary_request.md")) == []


def test_check_last_seen_not_in_feed_no_backlog(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    # 把 last_seen_guid 设成 feed 里不存在的值
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    s.last_seen_guid = "ghost-guid"
    s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    # 不处理任何历史单集（无 backlog 爆量）
    assert list((tmp_path / "data").rglob("summary_request.md")) == []


def test_check_uses_subscription_category(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    # 订阅时指定 category=novel，last_seen 设成 old-ep（new-ep 算新）
    cli.run(["subscribe", "add", str(MULTI), "--category", "novel", "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    subs_mod.update_last_seen_guid(load_config(cfg), s, "old-ep")
    s2 = subs_mod.load_subscriptions(load_config(cfg))[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s2])
    resp = MagicMock(); resp.iter_content.return_value = [b"audio"]; resp.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "这小说的主角在故事里成长"; fake_transcript.segments = []
    with patch("podtranscribe.sources.rss.requests.get", return_value=resp), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 0
    req = next((tmp_path / "data").rglob("summary_request.md"))
    content = req.read_text(encoding="utf-8")
    # summary_request 用 novel 模板（无剧透）
    assert "无剧透" in content


def test_check_failed_subscription_short_retry(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    s = subs_mod.load_subscriptions(load_config(cfg))[0]
    subs_mod.update_last_seen_guid(load_config(cfg), s, "old-ep")
    s2 = subs_mod.load_subscriptions(load_config(cfg))[0]
    s2.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), [s2])
    import requests as _requests
    def fail(*a, **k):
        raise _requests.exceptions.HTTPError("404")
    with patch("podtranscribe.sources.rss.requests.get", side_effect=fail):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1  # 失败 -> 非零
    # next_check_at 应是 ~now+1h（短 retry），不是 now+1d
    s3 = subs_mod.load_subscriptions(load_config(cfg))[0]
    now = datetime.now(timezone.utc)
    next_at = subs_mod._parse_iso(s3.next_check_at)
    delta = next_at - now
    assert delta.total_seconds() <= 2 * 3600  # <=2h（短 retry），不是 ~1d


def test_check_failed_sub_continues_others(tmp_path, monkeypatch):
    cfg = _config_file(tmp_path)
    FEED1 = Path(__file__).parent / "fixtures" / "sample_feed.xml"
    # 两个不同 feed 的订阅：A(FEED1) + B(MULTI)
    cli.run(["subscribe", "add", str(FEED1), "--interval", "1d", "--config", str(cfg)])
    cli.run(["subscribe", "add", str(MULTI), "--interval", "1d", "--config", str(cfg)])
    subs = subs_mod.load_subscriptions(load_config(cfg))
    assert len(subs) == 2
    # A 空基线（处理 ep-001）；B last_seen=old-ep（处理 new-ep）
    subs[0].last_seen_guid = None
    subs[1].last_seen_guid = "old-ep"
    for s in subs:
        s.next_check_at = "2020-01-01T00:00:00Z"
    subs_mod.save_subscriptions(load_config(cfg), subs)
    import requests as _requests
    err = _requests.exceptions.HTTPError("simulated")
    ok = MagicMock(); ok.iter_content.return_value = [b"audio"]; ok.raise_for_status = MagicMock()
    fake_transcript = MagicMock(); fake_transcript.text = "聊基金"; fake_transcript.segments = []
    # 第 1 次 get（A 的 ep-001 下载）失败，第 2 次（B 的 new-ep 下载）成功
    with patch("podtranscribe.sources.rss.requests.get", side_effect=[err, ok]), \
         patch("podtranscribe.transcribers.faster_whisper.FasterWhisperTranscriber.transcribe", return_value=fake_transcript):
        rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1  # A 失败 -> 非零
    # B 成功：有 summary_request
    assert len(list((tmp_path / "data").rglob("summary_request.md"))) >= 1


def test_check_corrupt_yaml_returns_1(tmp_path):
    cfg = _config_file(tmp_path)
    subs_path = tmp_path / "data" / "subscriptions.yaml"
    subs_path.parent.mkdir(parents=True, exist_ok=True)
    subs_path.write_text("not-a-list: true\n", encoding="utf-8")  # dict 不是 list -> 损坏
    rc = cli.run(["check", "--config", str(cfg)])
    assert rc == 1
