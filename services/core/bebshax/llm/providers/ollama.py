"""Ollama adapter (LOCAL mode: dev, CI evals, venue fallback laptop). Runs are labelled degraded.

Uses the HTTP API directly (httpx): /api/chat with `format` = JSON schema for structured
output, /api/embed for embeddings. Base URL from OLLAMA_HOST (default http://localhost:11434).
Not yet exercised against a running Ollama.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from ..types import EmbedResult, ModelRequest, ProviderError, ProviderResult
from .base import classify_common, kind_from_http


def classify(exc: BaseException) -> ProviderError:
    common = classify_common(exc)
    if common:
        return common
    name = type(exc).__name__
    if "Timeout" in name:
        return classify_common(TimeoutError(str(exc)))
    if name in ("ConnectError", "RemoteProtocolError", "ReadError"):
        return classify_common(ConnectionError(str(exc)))
    resp = getattr(exc, "response", None)
    status = getattr(resp, "status_code", None)
    body = ""
    try:
        body = resp.text if resp is not None else ""
    except Exception:  # noqa: BLE001
        pass
    return ProviderError(kind_from_http(status, f"{exc} {body}"), f"{exc} {body}"[:300])


@dataclass
class OllamaProvider:
    name: str = "ollama"
    base_url: str | None = None

    def _url(self, path: str) -> str:
        return (self.base_url or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/") + path

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult:
        import httpx  # lazy
        messages = ([{"role": "system", "content": req.system}] if req.system else []) + list(req.messages)
        body = {"model": model, "messages": messages, "stream": False,
                "options": {"temperature": req.temperature, "num_predict": req.max_output_tokens}}
        if req.seed is not None:
            body["options"]["seed"] = req.seed
        if req.schema:
            body["format"] = req.schema
        try:
            async with httpx.AsyncClient(timeout=req.timeout_s) as c:
                r = await c.post(self._url("/api/chat"), json=body)
                r.raise_for_status()
                data = r.json()
        except BaseException as exc:  # noqa: BLE001
            raise classify(exc) from exc
        return ProviderResult(text=data.get("message", {}).get("content", ""),
                              tokens_in=data.get("prompt_eval_count", 0) or 0,
                              tokens_out=data.get("eval_count", 0) or 0)

    async def embed(self, model: str, texts: list[str]) -> EmbedResult:
        import httpx  # lazy
        try:
            async with httpx.AsyncClient(timeout=60) as c:
                r = await c.post(self._url("/api/embed"), json={"model": model, "input": texts})
                r.raise_for_status()
                data = r.json()
        except BaseException as exc:  # noqa: BLE001
            raise classify(exc) from exc
        return EmbedResult(vectors=data["embeddings"], tokens_in=data.get("prompt_eval_count", 0) or 0)
