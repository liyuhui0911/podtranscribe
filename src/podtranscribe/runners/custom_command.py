# src/podtranscribe/runners/custom_command.py
import shlex
import subprocess

from .base import Runner


class CustomCommandRunner(Runner):
    """Runner that shells out to a user-configured command.

    By default the command is split with :func:`shlex.split` and executed with
    ``shell=False`` (safer).  When ``shell`` is ``True`` the raw command string
    is passed to ``shell=True``.  In both cases the prompt is fed on stdin.
    """

    name = "custom-command"

    def __init__(self, cfg):
        rc = cfg.runners_config.get("custom-command", {})
        self.command = rc.get("command", "")
        self.timeout = rc.get("timeout_seconds", 300)
        self.shell = rc.get("shell", False)

    def run(self, prompt: str) -> str:
        if not self.command:
            raise ValueError("custom-command runner 需要 runners.custom-command.command")
        if self.shell:
            result = subprocess.run(
                self.command, shell=True, input=prompt,
                capture_output=True, text=True, timeout=self.timeout,
            )
        else:
            args = shlex.split(self.command)
            result = subprocess.run(
                args, input=prompt, capture_output=True,
                text=True, timeout=self.timeout,
            )
        if result.returncode != 0:
            raise RuntimeError(
                f"custom-command failed (rc={result.returncode}): {result.stderr}"
            )
        return result.stdout
