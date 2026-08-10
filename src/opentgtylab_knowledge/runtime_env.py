"""Load local knowledge runtime credentials without committing them.

Order (first existing file wins for each key; never overwrites an already-set
process environment variable):

1. ``KNOWLEDGE_ENV_FILE`` if set
2. ``<repo>/deploy/knowledge.env``
3. ``<repo>/.env`` (only ``KNOWLEDGE_*`` keys)

Keys outside the ``KNOWLEDGE_`` prefix are ignored so a shared ``.env`` cannot
accidentally inject unrelated secrets into the knowledge process.
"""
from __future__ import annotations

import os
from pathlib import Path


_LOADED_FILES: list[str] = []


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key.startswith("KNOWLEDGE_"):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def candidate_env_files(repo_root: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    configured = os.environ.get("KNOWLEDGE_ENV_FILE", "").strip()
    if configured:
        roots.append(Path(configured).expanduser())
    if repo_root is None:
        marker = Path(__file__).resolve().parents[2]
        env_root = os.environ.get("OPEN_TGTYLAB_ROOT", "").strip()
        repo_root = Path(env_root).expanduser() if env_root else marker
    root = Path(repo_root).resolve()
    roots.extend(
        [
            root / "deploy" / "knowledge.env",
            root / ".env",
        ]
    )
    # De-dupe while preserving order.
    seen: set[str] = set()
    ordered: list[Path] = []
    for path in roots:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(path)
    return ordered


def ensure_knowledge_env(repo_root: Path | None = None) -> list[str]:
    """Populate missing ``KNOWLEDGE_*`` process env vars from local files.

    Returns the list of files that contributed at least one value.
    """
    global _LOADED_FILES
    contributed: list[str] = []
    for path in candidate_env_files(repo_root):
        if not path.is_file():
            continue
        values = _parse_env_file(path)
        used = False
        for key, value in values.items():
            if key in os.environ and os.environ.get(key, "") != "":
                continue
            os.environ[key] = value
            used = True
        if used:
            contributed.append(str(path.resolve()))
    # Keep a stable record for health reporting without re-reading every time.
    for item in contributed:
        if item not in _LOADED_FILES:
            _LOADED_FILES.append(item)
    return contributed


def knowledge_env_status() -> dict[str, object]:
    """Safe status for operators — never returns secret values."""
    ensure_knowledge_env()
    key = os.environ.get("KNOWLEDGE_EMBEDDING_API_KEY", "")
    return {
        "embedding_key_configured": bool(key.strip()),
        "embedding_key_length": len(key.strip()),
        "embedding_model": os.environ.get("KNOWLEDGE_EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-8B"),
        "embedding_endpoint": os.environ.get(
            "KNOWLEDGE_EMBEDDING_ENDPOINT",
            "https://api.siliconflow.cn/v1/embeddings",
        ),
        "qdrant_url": os.environ.get("KNOWLEDGE_QDRANT_URL", "http://127.0.0.1:6333"),
        "env_files_loaded": list(_LOADED_FILES),
        "env_file_candidates": [str(path) for path in candidate_env_files()],
    }
