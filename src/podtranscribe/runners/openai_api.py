# src/podtranscribe/runners/openai_api.py
from .base import Runner


class OpenAIAPIRunner(Runner):
    """Runner backed by the OpenAI Chat Completions API."""

    name = "openai-api"

    def __init__(self, cfg):
        self.cfg = cfg
        rc = cfg.runners_config.get("openai-api", {})
        self.model = rc.get("model", "gpt-4o-mini")
        self.timeout = rc.get("timeout_seconds", 300)
        self._client = None

    def run(self, prompt: str) -> str:
        key = self.cfg.api_keys.get("openai", "")
        if not key:
            raise ValueError("openai-api runner 需要 config api_keys.openai")
        from openai import OpenAI
        if self._client is None:
            self._client = OpenAI(api_key=key)
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            timeout=self.timeout,
        )
        return resp.choices[0].message.content
