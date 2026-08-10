"""SiliconFlow embedding adapter for the approved Qwen knowledge model."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Iterable

from .ids import canonical_json
from .runtime_env import ensure_knowledge_env

SILICONFLOW_EMBEDDINGS_URL = "https://api.siliconflow.cn/v1/embeddings"
DEFAULT_EMBEDDING_MODEL = "Qwen/Qwen3-Embedding-8B"


class EmbeddingError(RuntimeError):
    """Raised when the optional remote embedding provider cannot serve a request."""


@dataclass(frozen=True)
class EmbeddingResult:
    model: str
    dimensions: int
    vectors: tuple[tuple[float, ...], ...]
    total_tokens: int


class SiliconFlowEmbeddingClient:
    """Small OpenAI-compatible embeddings client with no third-party dependency."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        endpoint: str | None = None,
        timeout_seconds: int = 60,
    ) -> None:
        # Pull local deploy/knowledge.env (or KNOWLEDGE_ENV_FILE) before reading
        # process env, so MCP/CLI work without requiring operators to export the
        # SiliconFlow key into every shell. Existing process env still wins.
        ensure_knowledge_env()
        self.api_key = api_key or os.environ.get("KNOWLEDGE_EMBEDDING_API_KEY", "")
        self.model = model or os.environ.get("KNOWLEDGE_EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
        self.endpoint = endpoint or os.environ.get("KNOWLEDGE_EMBEDDING_ENDPOINT", SILICONFLOW_EMBEDDINGS_URL)
        self.timeout_seconds = timeout_seconds
        if self.model != DEFAULT_EMBEDDING_MODEL:
            raise ValueError(f"embedding model is not approved: {self.model}")
        if not self.api_key:
            raise EmbeddingError(
                "KNOWLEDGE_EMBEDDING_API_KEY is required "
                "(set it, or put it in deploy/knowledge.env — see deploy/knowledge.env.example)"
            )

    def embed(self, texts: Iterable[str]) -> EmbeddingResult:
        inputs = [text for text in texts if text]
        if not inputs:
            raise ValueError("at least one non-empty text is required")
        body = canonical_json({"model": self.model, "input": inputs}).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise EmbeddingError(f"embedding provider returned HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise EmbeddingError("embedding provider is unreachable") from exc
        except (TimeoutError, json.JSONDecodeError) as exc:
            raise EmbeddingError("embedding provider returned an invalid response") from exc
        data = payload.get("data", []) if isinstance(payload, dict) else []
        if not isinstance(data, list) or len(data) != len(inputs):
            raise EmbeddingError("embedding response count does not match request")
        ordered = sorted(data, key=lambda item: int(item.get("index", -1)))
        vectors = tuple(tuple(float(value) for value in item.get("embedding", [])) for item in ordered)
        dimensions = len(vectors[0]) if vectors else 0
        if not dimensions or any(len(vector) != dimensions for vector in vectors):
            raise EmbeddingError("embedding response has inconsistent dimensions")
        usage = payload.get("usage", {}) if isinstance(payload, dict) else {}
        return EmbeddingResult(
            model=str(payload.get("model", self.model)),
            dimensions=dimensions,
            vectors=vectors,
            total_tokens=int(usage.get("total_tokens", 0) or 0),
        )
