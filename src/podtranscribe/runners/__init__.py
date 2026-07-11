# src/podtranscribe/runners/__init__.py
from .base import Runner
from .interactive_agent import InteractiveAgentRunner
from .openai_api import OpenAIAPIRunner
from .custom_command import CustomCommandRunner
from .claude_cli import ClaudeCLIRunner

#: Registry of all available summary runners (name -> class).
RUNNERS = {
    "interactive-agent": InteractiveAgentRunner,
    "openai-api": OpenAIAPIRunner,
    "custom-command": CustomCommandRunner,
    "claude-cli": ClaudeCLIRunner,
}


def get_runner(name: str, cfg) -> Runner:
    """Return an instantiated runner registered under *name*.

    Raises ``ValueError`` if *name* is not a known runner.
    """
    cls = RUNNERS.get(name)
    if cls is None:
        raise ValueError(
            f"unknown runner '{name}'; available: {list(RUNNERS.keys())}"
        )
    return cls(cfg)
