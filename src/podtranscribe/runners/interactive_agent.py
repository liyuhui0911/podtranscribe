# src/podtranscribe/runners/interactive_agent.py
from .base import Runner


class InteractiveAgentRunner(Runner):
    """空操作 runner：宿主 agent 自己读 summary_request.md 并写 summary.md。
    对此 runner，CLI 绝不调子进程，而是把 summary_status 留为 pending。"""

    name = "interactive-agent"

    def run(self, prompt: str):
        return None
