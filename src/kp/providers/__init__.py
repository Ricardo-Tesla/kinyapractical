"""Model providers. Every supported provider speaks the OpenAI chat-completions format."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import yaml

BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "google": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
    "github": "https://models.github.ai/inference",
    "ollama": None,  # from OLLAMA_HOST
}


CATALOG_URLS = {"github": "https://models.github.ai/catalog/models"}


@dataclass(frozen=True)
class ModelConfig:
    id: str
    provider: str
    model: str
    key_env: str | None = None
    rpm: int = 10
    trains_on_inputs: bool = True

    def base_url(self) -> str:
        if self.provider == "ollama":
            return os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/v1"
        if self.provider not in BASE_URLS:
            raise ValueError(f"unknown provider '{self.provider}'")
        return BASE_URLS[self.provider]

    def api_key(self) -> str | None:
        return os.environ.get(self.key_env) if self.key_env else None


def _headers(cfg: "ModelConfig") -> dict:
    headers = {"Content-Type": "application/json"}
    if cfg.api_key():
        headers["Authorization"] = f"Bearer {cfg.api_key()}"
    if cfg.provider == "github":
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    return headers


def available_models(cfg: "ModelConfig", client: httpx.Client | None = None) -> list[str]:
    """Ask the provider for the model names it currently offers to this key."""
    if cfg.key_env and not cfg.api_key():
        raise ProviderError(f"{cfg.key_env} is empty in .env")
    url = CATALOG_URLS.get(cfg.provider, f"{cfg.base_url()}/models")
    own = client is None
    client = client or httpx.Client(timeout=60)
    try:
        r = client.get(url, headers=_headers(cfg))
    except httpx.HTTPError as e:
        raise ProviderError(f"could not reach {cfg.provider}: {e}") from e
    finally:
        if own:
            client.close()
    if r.status_code >= 400:
        raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}")
    try:
        data = r.json()
    except ValueError as e:
        raise ProviderError(f"unexpected response: {r.text[:300]}") from e
    rows = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
    names = []
    for row in rows or []:
        name = row.get("id") or row.get("name") if isinstance(row, dict) else row
        if isinstance(name, str):
            names.append(name.removeprefix("models/"))
    if cfg.provider == "openrouter":
        names = [n for n in names if n.endswith(":free")]
    return sorted(set(names))


def load_models(path: Path) -> list[ModelConfig]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    models = [ModelConfig(**m) for m in data.get("models", [])]
    ids = [m.id for m in models]
    if len(ids) != len(set(ids)):
        raise ValueError("model ids in config must be unique")
    return models


class RateLimited(Exception):
    """The provider said 429 (limit reached) or 503 (too busy right now): try again later."""


class ProviderError(Exception):
    """Any other failure: wrong key, unknown model, server error, no connection."""


@dataclass
class Answer:
    text: str
    latency_ms: int
    tokens_in: int | None = None
    tokens_out: int | None = None
    model_version: str | None = None


@dataclass
class Provider:
    """Sends one chat request. Swapped for a fake in tests."""

    config: ModelConfig
    timeout: float | None = None  # default: 180 s for cloud models, 900 s for models on this laptop
    client: httpx.Client | None = field(default=None, repr=False)

    def ask(self, system: str, prompt: str, params: dict) -> Answer:
        cfg = self.config
        if cfg.key_env and not cfg.api_key():
            raise ProviderError(f"{cfg.key_env} is empty in .env")
        headers = _headers(cfg)
        body = {
            "model": cfg.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            **params,
        }
        timeout = self.timeout or (900.0 if cfg.provider == "ollama" else 180.0)
        client = self.client or httpx.Client(timeout=timeout)
        start = time.perf_counter()
        try:
            r = client.post(f"{cfg.base_url()}/chat/completions", headers=headers, json=body)
        except httpx.HTTPError as e:
            raise ProviderError(f"could not reach {cfg.provider}: {e}") from e
        finally:
            if self.client is None:
                client.close()
        ms = round((time.perf_counter() - start) * 1000)
        if r.status_code in (429, 503):
            raise RateLimited(f"HTTP {r.status_code}: {r.text[:300]}")
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}")
        try:
            data = r.json()
            text = data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"unexpected response: {r.text[:300]}") from e
        usage = data.get("usage") or {}
        return Answer(text=text, latency_ms=ms, tokens_in=usage.get("prompt_tokens"),
                      tokens_out=usage.get("completion_tokens"), model_version=data.get("model"))
