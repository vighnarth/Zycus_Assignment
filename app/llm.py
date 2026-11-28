"""Thin OpenAI-compatible client. Any failure -> LLMUnavailable so callers fall back safely."""
import httpx

class LLMUnavailable(Exception): ...

class LLMClient:
    def __init__(self, base_url, api_key, model, timeout=8, enabled=False):
        self.base_url, self.api_key, self.model = base_url.rstrip("/"), api_key, model
        self.timeout, self.enabled = timeout, enabled

    @property
    def available(self) -> bool:
        return bool(self.enabled and self.base_url and self.model)

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        if not self.available:
            raise LLMUnavailable("LLM disabled or not configured")
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout,
                           headers={"Authorization": f"Bearer {self.api_key}"})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:                      # timeout, 5xx, bad JSON, no network...
            raise LLMUnavailable(str(e)) from e
