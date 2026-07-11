# src/podtranscribe/runners/claude_cli.py
import subprocess

from .base import Runner


class ClaudeCLIRunner(Runner):
    """Runner that invokes the ``claude`` CLI with ``-p <prompt>``.

    Note: prompt is passed as a command-line argument.  Very long prompts
    (e.g. reduce aggregation of a long podcast) may exceed OS argv limits.
    For long transcripts, prefer ``openai-api`` or ``custom-command`` runners.
    """

    name = "claude-cli"

    def __init__(self, cfg):
        rc = cfg.runners_config.get("claude-cli", {})
        self.command = rc.get("command", "claude")
        self.timeout = rc.get("timeout_seconds", 300)

    def run(self, prompt: str) -> str:
        result = subprocess.run(
            [self.command, "-p", prompt],
            capture_output=True, text=True, timeout=self.timeout,
        )
        if result.returncode != 0:
            raise RuntimeError(f"claude-cli failed: {result.stderr}")
        return result.stdout
