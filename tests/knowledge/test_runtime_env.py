from __future__ import annotations

from pathlib import Path

from opentgtylab_knowledge import runtime_env


def test_ensure_knowledge_env_loads_only_knowledge_keys(tmp_path: Path, monkeypatch):
    env_file = tmp_path / "knowledge.env"
    env_file.write_text(
        "\n".join(
            [
                "# comment",
                "KNOWLEDGE_EMBEDDING_API_KEY=from-file",
                "KNOWLEDGE_EMBEDDING_MODEL=Qwen/Qwen3-Embedding-8B",
                "UNRELATED_SECRET=should-not-load",
                'KNOWLEDGE_QDRANT_URL="http://127.0.0.1:6333"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("KNOWLEDGE_EMBEDDING_API_KEY", raising=False)
    monkeypatch.delenv("KNOWLEDGE_QDRANT_URL", raising=False)
    monkeypatch.setenv("KNOWLEDGE_ENV_FILE", str(env_file))
    # Pre-set model must win over file.
    monkeypatch.setenv("KNOWLEDGE_EMBEDDING_MODEL", "already-set")

    loaded = runtime_env.ensure_knowledge_env(tmp_path)
    assert str(env_file.resolve()) in loaded
    assert runtime_env.os.environ["KNOWLEDGE_EMBEDDING_API_KEY"] == "from-file"
    assert runtime_env.os.environ["KNOWLEDGE_QDRANT_URL"] == "http://127.0.0.1:6333"
    assert runtime_env.os.environ["KNOWLEDGE_EMBEDDING_MODEL"] == "already-set"
    assert "UNRELATED_SECRET" not in runtime_env.os.environ

    status = runtime_env.knowledge_env_status()
    assert status["embedding_key_configured"] is True
    assert status["embedding_key_length"] == len("from-file")
    # Never leak the secret value itself.
    assert "from-file" not in str(status)


def test_ensure_knowledge_env_skips_missing_files(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("KNOWLEDGE_ENV_FILE", raising=False)
    monkeypatch.delenv("KNOWLEDGE_EMBEDDING_API_KEY", raising=False)
    loaded = runtime_env.ensure_knowledge_env(tmp_path)
    assert loaded == []
