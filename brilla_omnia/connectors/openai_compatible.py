from __future__ import annotations

import os
import requests


class OpenAICompatibleConnector:
    """Connector for providers exposing the OpenAI chat-completions contract."""

    def __init__(self, timeout: int = 45):
        self.timeout = max(5, min(timeout, 120))

    def complete(self, *, endpoint: str, model: str, api_key_env: str, prompt: str) -> dict:
        api_key = os.getenv(api_key_env)
        if not api_key:
            raise RuntimeError(f"Missing credential environment variable: {api_key_env}")
        url = endpoint.rstrip("/") + "/chat/completions"
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}]},
            timeout=self.timeout,
            allow_redirects=False,
        )
        response.raise_for_status()
        data = response.json()
        try:
            answer = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Provider response did not match the chat-completions schema") from exc
        return {"provider_model": data.get("model", model), "answer": answer, "usage": data.get("usage")}

    def embed(self, *, endpoint: str, model: str, api_key_env: str, text: str) -> dict:
        """Create an embedding using an authorized OpenAI-compatible embeddings endpoint."""
        api_key = os.getenv(api_key_env)
        if not api_key:
            raise RuntimeError(f"Missing credential environment variable: {api_key_env}")
        response = requests.post(
            endpoint.rstrip("/") + "/embeddings",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "input": text},
            timeout=self.timeout,
            allow_redirects=False,
        )
        response.raise_for_status()
        data = response.json()
        try:
            vector = data["data"][0]["embedding"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Provider response did not contain an embedding vector") from exc
        if not isinstance(vector, list) or not vector:
            raise RuntimeError("Provider returned an empty embedding vector")
        return {"model": data.get("model", model), "embedding": vector, "usage": data.get("usage")}
