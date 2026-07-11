# tests/test_config.py
from pathlib import Path
from podtranscribe.config import Config, load_config

def test_load_config_reads_values(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("data_dir: /tmp/pods\ndefault_backend: faster-whisper\nrunner: interactive-agent\nwhisper_model_size: base\n", encoding="utf-8")
    cfg = load_config(cfg_path)
    assert cfg.data_dir == Path("/tmp/pods")
    assert cfg.default_backend == "faster-whisper"
    assert cfg.runner == "interactive-agent"
    assert cfg.whisper_model_size == "base"

def test_load_config_missing_file_returns_defaults(tmp_path):
    cfg = load_config(tmp_path / "nope.yaml")
    assert cfg.default_backend == "faster-whisper"
    assert cfg.runner == "interactive-agent"
    assert cfg.whisper_model_size == "small"
    assert cfg.delete_audio_after is False
    assert cfg.runners_config == {}


def test_load_config_reads_runners_section(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        "runner: openai-api\n"
        "runners:\n"
        "  openai-api:\n"
        "    model: gpt-4o-mini\n"
        "    timeout_seconds: 300\n"
        "  custom-command:\n"
        "    command: cat\n"
        "    shell: false\n",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.runner == "openai-api"
    assert cfg.runners_config["openai-api"]["model"] == "gpt-4o-mini"
    assert cfg.runners_config["custom-command"]["command"] == "cat"

def test_data_dir_expands_home(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("data_dir: ~/Podcasts\n", encoding="utf-8")
    cfg = load_config(cfg_path)
    assert "~" not in str(cfg.data_dir)
