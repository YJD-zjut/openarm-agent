from __future__ import annotations

import json
from urllib import request


class VLMClient:
    def __init__(self, config: dict):
        self.config = config

    def complete_json(self, prompt: str, fallback_payload: dict) -> dict:
        if not self._should_attempt_remote():
            return {
                "backend": "rule_fallback",
                "model": self.config.get("model"),
                "content": fallback_payload,
            }

        body = {
            "model": self.config.get("model"),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.config.get("temperature", 0.0),
        }
        url = self.config.get("base_url", "").rstrip("/") + "/chat/completions"
        try:
            req = request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with request.urlopen(req, timeout=self.config.get("timeout_sec", 30)) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            content = payload["choices"][0]["message"]["content"]
            if isinstance(content, str):
                content = json.loads(content)
            return {
                "backend": "remote_openai_compatible",
                "model": self.config.get("model"),
                "content": content,
                "raw_response": payload,
            }
        except Exception as exc:
            if not self.config.get("allow_rule_fallback", True):
                raise
            return {
                "backend": "rule_fallback_after_error",
                "model": self.config.get("fallback_model", self.config.get("model")),
                "error": str(exc),
                "content": fallback_payload,
            }

    def _should_attempt_remote(self) -> bool:
        base_url = self.config.get("base_url", "")
        if not base_url or "<REMOTE_5060TI_IP>" in base_url:
            return False
        return self.config.get("provider") == "remote_openai_compatible"

