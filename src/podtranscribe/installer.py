# src/podtranscribe/installer.py
"""Guided installer for PodTranscribe backends.

Installs backends into a venv at ``cfg.cache_dir / "venv"`` from the local
repo (not PyPI).  Three installation modes:

- **local** — macOS -> mlx-whisper, Linux -> faster-whisper
- **api** — openai + dashscope (API transcription + summary runners)
- **both** — local + api

When no ``--local``/``--api``/``--both`` flag is given on the CLI, an
interactive prompt asks the user to choose.
"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

from .config import Config

# Map extra name -> tuple of importable module names for smoke tests
_SMOKE_MODULES = {
    "faster": ("faster_whisper",),
    "mlx": ("mlx_whisper",),
    "api": ("openai", "dashscope"),
}


def _determine_local_backend() -> str:
    """Return the recommended local backend extra name based on platform."""
    if platform.system() == "Darwin":
        return "mlx"
    return "faster"


def _venv_python_path(venv_path: Path) -> Path:
    """Return the python executable inside *venv_path*."""
    if sys.platform == "win32":
        return venv_path / "Scripts" / "python.exe"
    return venv_path / "bin" / "python"


def _create_venv(venv_path: Path) -> Path:
    """Create a venv at *venv_path* if it does not exist.

    Returns the path to the venv's python executable.
    """
    if not venv_path.exists():
        venv_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [sys.executable, "-m", "venv", str(venv_path)],
            check=True,
        )
    return _venv_python_path(venv_path)


def _pip_install(venv_python: Path, extras: list[str]) -> None:
    """pip install podtranscribe from the local repo (not PyPI) with *extras*."""
    repo_root = Path(__file__).resolve().parents[2]
    for extra in extras:
        subprocess.run(
            [str(venv_python), "-m", "pip", "install", f"{repo_root}[{extra}]"],
            check=True,
        )


def _smoke_test(backend: str, venv_python: Path) -> bool:
    """Try importing all smoke-test modules for *backend*.  Returns True if all pass."""
    modules = _SMOKE_MODULES.get(backend, (backend,))
    for module in modules:
        result = subprocess.run(
            [str(venv_python), "-c", f"import {module}"],
            capture_output=True,
        )
        if result.returncode != 0:
            return False
    return True


def _prompt_choice() -> str:
    """Interactive prompt for installation mode.  Returns 'local' | 'api' | 'both'."""
    print("选择安装模式：")
    print("  1. 本地引擎 (local)  - faster-whisper / mlx-whisper")
    print("  2. API 后端 (api)    - openai + dashscope")
    print("  3. 全部 (both)       - 本地 + API")
    choice_input = input("请选择 (1/2/3) [默认 1]: ").strip()
    return {"1": "local", "2": "api", "3": "both"}.get(choice_input, "local")


def install(cfg: Config, choice: str | None = None) -> int:
    """Guided installer for PodTranscribe backends.

    Args:
        cfg: Config object (uses ``cache_dir`` for venv location).
        choice: ``"local"``, ``"api"``, ``"both"``, or ``None`` (interactive prompt).

    Returns 0 on success, 1 on failure.
    """
    if choice is None:
        choice = _prompt_choice()

    venv_path = cfg.cache_dir / "venv"
    venv_python = _create_venv(venv_path)

    extras: list[str] = []
    smoke_backends: list[str] = []

    if choice in ("local", "both"):
        local_backend = _determine_local_backend()
        extras.append(local_backend)
        smoke_backends.append(local_backend)
        print(f"本地引擎: {local_backend} "
              f"({'macOS' if platform.system() == 'Darwin' else 'Linux'})")

    if choice in ("api", "both"):
        extras.append("api")
        smoke_backends.append("api")
        print("API 后端: openai + dashscope")

    print(f"安装 extras: {extras}")
    _pip_install(venv_python, extras)

    # Smoke tests
    all_ok = True
    for backend in smoke_backends:
        ok = _smoke_test(backend, venv_python)
        if ok:
            print(f"  smoke test passed: {backend}")
        else:
            print(f"  smoke test FAILED: {backend}")
            all_ok = False

    if all_ok:
        print("安装完成！")
        if "api" in extras or choice == "api":
            print("下一步：")
            print("  1. 编辑 ~/Podcasts/config.yaml")
            print("  2. OpenAI 转写：default_backend: openai-api，并填写 api_keys.openai")
            print("  3. 阿里云转写：default_backend: aliyun，并填写 api_keys.aliyun")
            print("     (aliyun 需要播客音频有公网 enclosure URL，无时请用本地 backend)")
        if any(e in extras for e in ["mlx", "faster"]):
            print("  首次转写时模型会自动下载（~500MB），请确保网络畅通。")
        return 0
    print("安装完成，但部分 smoke test 失败。")
    return 1
