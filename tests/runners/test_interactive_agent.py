# tests/runners/test_interactive_agent.py
import pytest
from podtranscribe.runners.base import Runner
from podtranscribe.runners.interactive_agent import InteractiveAgentRunner

def test_runner_is_abstract():
    with pytest.raises(TypeError):
        Runner()

def test_interactive_agent_name():
    r = InteractiveAgentRunner()
    assert r.name == "interactive-agent"

def test_interactive_agent_run_returns_none(tmp_path):
    # interactive-agent 自己不产出总结
    r = InteractiveAgentRunner()
    assert r.run("prompt") is None
