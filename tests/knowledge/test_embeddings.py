from __future__ import annotations

import io
import json

import pytest

from opentgtylab_knowledge.embeddings import (
    DEFAULT_EMBEDDING_MODEL,
    EmbeddingError,
    SiliconFlowEmbeddingClient,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_embedding_client_requires_runtime_key(monkeypatch, tmp_path):
    # Isolate from any real deploy/knowledge.env on the developer machine.
    monkeypatch.delenv("KNOWLEDGE_EMBEDDING_API_KEY", raising=False)
    monkeypatch.setenv("KNOWLEDGE_ENV_FILE", str(tmp_path / "missing.env"))
    monkeypatch.setenv("OPEN_TGTYLAB_ROOT", str(tmp_path))
    with pytest.raises(EmbeddingError, match="API_KEY"):
        SiliconFlowEmbeddingClient()


def test_embedding_client_rejects_models_outside_approved_allowlist():
    with pytest.raises(ValueError, match="not approved"):
        SiliconFlowEmbeddingClient(api_key="ephemeral", model="other/model")


def test_embedding_client_uses_approved_model_and_validates_response(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["auth"] = request.get_header("Authorization")
        captured["timeout"] = timeout
        return FakeResponse({
            "model": DEFAULT_EMBEDDING_MODEL,
            "data": [
                {"index": 1, "embedding": [3.0, 4.0]},
                {"index": 0, "embedding": [1.0, 2.0]},
            ],
            "usage": {"total_tokens": 5},
        })

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = SiliconFlowEmbeddingClient(api_key="ephemeral-key")
    result = client.embed(["first", "second"])
    assert result.model == DEFAULT_EMBEDDING_MODEL
    assert result.dimensions == 2
    assert result.vectors == ((1.0, 2.0), (3.0, 4.0))
    assert result.total_tokens == 5
    assert captured["body"] == {"input": ["first", "second"], "model": DEFAULT_EMBEDDING_MODEL}
    assert captured["auth"] == "Bearer ephemeral-key"
    assert captured["timeout"] == 60
