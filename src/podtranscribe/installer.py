# src/podtranscribe/installer.py
"""Guided installer for PodTranscribe backends.

Interactive flow lets the user choose API / local / both.  Local installs
exactly one engine based on platform (macOS -> mlx-whisper, Linux ->
faster-whisper).  API guides key configuration.  A venv is created in
``cfg.cache_dir / "venv"`` and extras are pip-installed into it.
"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

from .config import Config

# Map extra name -> importable module name for smoke tests
_SMOKE_MODULES = {
    "faster": "faster_whisper",
    "mlx": "mlx_whisper",
    "api": "openai",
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
    """pip install podtranscribe with the given *extras* into *venv_python*."""
    for extra in extras:
        subprocess.run(
            [str(venv_python), "-m", "pip", "install", f"podtranscribe[{extra}]"],
            check=True,
        )


def _smoke_test(backend: str, venv_python: Path) -> bool:
    """Try importing the backend module in the venv.  Returns True on success."""
    module = _SMOKE_MODULES.get(backend, backend)
    result = subprocess.run(
        [str(venv_python), "-c", f"import {module}"],
        capture_output=True,
    )
    return result.returncode == 0


def _prompt_choice() -> str:
    """Interactive prompt: ask user to choose API / local / both."""
    print("选择安装方案：")
    print("  1) API 方案（OpenAI / 阿里云）")
    print("  2) 本地方案（macOS: mlx-whisper, Linux: faster-whisper）")
    print("  3) 两者都要")
    raw = input("请选择 (1/2/3): ").strip()
    return {"1": "api", "2": "local", "3": "both"}.get(raw, "local")


def install(cfg: Config, choice: str = "interactive") -> int:
    """Guided installer for PodTranscribe backends.

    Args:
        cfg: Config object (uses ``cache_dir`` for venv location).
        choice: ``"api"``, ``"local"``, ``"both"``, or ``"interactive"``
            (prompts the user).

    Returns 0 on success, 1 on failure.
    """
    if choice == "interactive":
        choice = _prompt_choice()

    venv_path = cfg.cache_dir / "venv"
    venv_python = _create_venv(venv_path)

    extras: list[str] = []
    if choice in ("local", "both"):
        local_backend = _determine_local_backend()
        extras.append(local_backend)
        print(f"本地引擎: {local_backend} "
              f"({'macOS' if platform.system() == 'Darwin' else 'Linux'})")
    if choice in ("api", "both"):
        extras.append("api")
        print("API 方案需要配置 API key：")
        print("  OpenAI: 在 config.yaml 中设置 api_keys.openai")
        print("  阿里云: 在 config.yaml 中设置 api_keys.aliyun")

    if extras:
        print(f"安装 extras: {extras}")
        _pip_install(venv_python, extras)

    # Smoke tests
    all_ok = True
    for extra in extras:
        ok = _smoke_test(extra, venv_python)
        if ok:
            print(f"  smoke test passed: {extra}")
        else:
            print(f"  smoke test FAILED: {extra}")
            all_ok = False

    if all_ok:
        print("安装完成！")
        return 0
    print("安装完成，但部分 smoke test 失败。")
    return 1
